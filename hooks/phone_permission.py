#!/usr/bin/env python3
"""Ask for CLI permissions by phone. Python 3.10+, macOS/Linux."""
from __future__ import annotations

import argparse
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import signal
import socket
import stat
import sys
import time
from urllib.parse import urlencode

CLIENTS = {"claude": "Claude Code", "codex": "Codex"}
STATE = Path.home() / ".phone-skills"
LIMIT = 16384
CALL_WINDOW = 85


class SetupError(ValueError):
    """Only messages written here are safe to show to an operator."""


def require(condition, reason):
    if not condition:
        raise SetupError(reason)


def private(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    require(kind(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            "Use an owner-only directory (700) or file (600), without symlinks.")


def read_config(path):
    private(path)
    config = json.loads(path.read_text())
    fields = {"organization_id", "project_id", "agent_id", "from_phone_number_id"}
    require(config.keys() == fields | {"to_phone_number"} and
            all(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", config[k]) for k in fields) and
            re.fullmatch(r"\+[1-9][0-9]{6,14}", config["to_phone_number"]),
            "Check the five workspace and phone fields in your private configuration.")
    return config


class Skysay:
    """Fixed HTTPS origin. Do not replay, follow redirects, or print server bodies."""
    def __init__(self, key_file):
        private(key_file)
        self.key = key_file.read_text().strip()
        require(self.key and self.key.isascii() and not re.search(r"\s", self.key),
                "Expected a private file containing only a workspace key.")

    def __call__(self, path, body=None, *, request_id=None, deadline=None):
        headers = {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"}
        if request_id:
            headers["Idempotency-Key"] = request_id
        wait = min(10, deadline - time.monotonic()) if deadline else 10
        require(wait > 0, "Timed out.")
        conn = http.client.HTTPSConnection("api.skysay.ai", timeout=wait)
        try:
            conn.request("POST" if body is not None else "GET", "/v1/" + path,
                         json.dumps(body) if body is not None else None, headers)
            response = conn.getresponse()
            require(response.status in (200, 201, 202), f"Skysay returned HTTP {response.status}.")
            return json.loads(response.read(2_000_000))
        finally:
            conn.close()


def resources(api):
    """Print only the selection fields. Never select or change a resource here."""
    for kind in ("agents", "numbers"):
        path = kind
        seen = set()
        while True:
            page = api(path)
            for row in page[kind]:
                item = {k: row[k] for k in ("organization_id", "project_id", "status")}
                if kind == "agents":
                    item.update(agent_id=row["id"], name=row["name"], language=row["language"])
                else:
                    item.update(from_phone_number_id=row["id"], last_four=(row.get("e164") or "")[-4:])
                print(json.dumps(item))
            pagination = page["pagination"]
            if not pagination["has_more"]:
                break
            cursor = pagination["next_cursor"]
            require(cursor and cursor not in seen, "Incomplete listing. Check the workspace before continuing.")
            seen.add(cursor)
            path = kind + "?" + urlencode({"cursor": cursor})


def preflight(api, config):
    org, project = config["organization_id"], config["project_id"]
    source, agent = config["from_phone_number_id"], config["agent_id"]
    caps = api(f"organizations/{org}/capabilities")["capabilities"]
    require(caps["status"] == "active" and "voice" in caps["channels"], "Voice unavailable.")
    rules = api(f"numbers/{source}/number-rules")
    a = api(f"agents/{agent}")
    for record in (rules, a):
        require(record["organization_id"] == org and record["project_id"] == project,
                "Wrong workspace or project.")
    outgoing = rules["outgoing"]
    require(rules["phone_number_id"] == source and outgoing["can_be_used_as_caller_id"] is True
            and (not outgoing["allowed_agents"] or agent in outgoing["allowed_agents"]),
            "Caller ID or agent not permitted.")
    voice = a["voice_config"]
    if isinstance(voice, str):
        voice = json.loads(voice)
    require(a["id"] == agent and a["status"] == "active" and a["mode"] == "hosted"
            and a["language"] == "en" and a["tools"] == [] and a["system_prompt"]
            and voice, "Use a published, dedicated English voice agent without tools.")
    decision = api("policies/authorize-outbound", {
        "organization_id": org, "project_id": project, "channel": "outbound_voice",
        "from_number_id": source, "to": config["to_phone_number"]})
    require(decision["decision"] == "allowed", "Outbound policy did not allow this call.")


def question(client, action):
    return f"{CLIENTS[client]} wants to {action}. Do you approve?"


def request_body(config, client, action, request_id):
    return {**config, "external_reference": request_id, "runtime_config": {
        "first_message": "Hi, this is Skysay. " + question(client, action),
        "instructions": ("Ask the opening question. If they just greet you, including yes hello, "
                         "repeat the full question once and listen. On a clear yes or no, "
                         "say thanks and goodbye and end the call immediately. Never claim the outcome. "
                         "Do not take other actions or leave voicemail. If asked if you are AI, answer truthfully.")}}


def normalized(text):
    return " ".join(re.sub(r"[.,?!]", " ", text.lower()).split())


def said_yes(page, call_id, prompt):
    # Only a final, directed answer counts. The AI never decides what was approved.
    if (page["call_id"] != call_id or page["transcript_settled"] is not True
            or page["transcript_status"] != "available" or page["pagination"]["has_more"] is not False
            or page["pagination"].get("next_cursor")):
        return False
    question_end = None
    asked = False
    approved = False
    for turn in page["turns"]:
        text = turn["text"]
        if turn["call_id"] != call_id or not text or turn.get("unavailable_reason"):
            return False
        words = normalized(text)
        if turn["speaker"] == "agent":
            question_end = turn["end_ms"] if words in (normalized(prompt), normalized("Hi, this is Skysay. " + prompt)) else None
            asked = asked or question_end is not None
        elif turn["speaker"] == "caller":
            if not asked and words == "yes":
                continue  # A pickup greeting can be split into two transcript turns.
            if not approved and words in {"hello", "hi", "hey", "yes hello", "hello there"}:
                question_end = None  # Wait for the actual question, or a repeat.
                continue
            if (approved or type(question_end) is not int or question_end <= 0
                    or type(turn.get("start_ms")) is not int or turn["start_ms"] < question_end
                    or words not in {"yes", "yes please", "yes i approve", "i approve", "approve"}):
                return False
            approved = True
        else:
            return False
    return approved


def verify_call(call, config, request_id):
    require(re.fullmatch(r"call_[a-zA-Z0-9_-]+", call["id"])
            and call["external_reference"] == request_id and call["direction"] == "outbound"
            and call["from_number_id"] == config["from_phone_number_id"]
            and call["to_e164"] == config["to_phone_number"]
            and all(call[k] == config[k] for k in ("organization_id", "project_id", "agent_id")),
            "Call identity mismatch.")


def call_once(api, config, client, action, deadline):
    rid = "permission-" + secrets.token_hex(16)
    print(f"Request {rid}. Reconcile in Calls before any retry.", flush=True)
    call = api("calls", request_body(config, client, action, rid), request_id=rid, deadline=deadline)
    verify_call(call, config, rid)
    cid = call["id"]
    print(f"Submitted {cid}", flush=True)
    while time.monotonic() < deadline:
        if call["status"] == "completed":
            if (call.get("answer_classification") != "human" or call.get("person_reached") is False
                    or call.get("termination_cause") != "connected"):
                return False
            page = api(f"calls/{cid}/transcript", deadline=deadline)
            if page.get("transcript_settled") and page.get("transcript_status") == "available":
                return said_yes(page, cid, question(client, action)) and time.monotonic() < deadline
        elif call["status"] not in {"requested", "queued", "dialing", "ringing", "answered",
                                   "in_progress", "media_started", "active", "connected"}:
            return False
        time.sleep(1.5)
        call = api(f"calls/{cid}", deadline=deadline)
        require(call["id"] == cid, "Different call returned.")
        verify_call(call, config, rid)
    return False


def settings(client):
    command = shlex.join([sys.executable, "-I", str(Path(__file__).resolve()), "hook", client])
    return {"hooks": {"PermissionRequest": [{"hooks": [
        {"type": "command", "command": command, "timeout": CALL_WINDOW + 15}]}]}}


def describe(tool, data):
    # Summarize locally. Do not forward full commands, payloads or justifications.
    if tool == "Bash":
        command = data.get("command", "")
        if re.fullmatch(r"(?:/usr/bin/)?mktemp -d(?: /tmp/[a-zA-Z0-9._-]+)?", command):
            return "create a temporary directory"
        match = re.match(r"^(?:/[\w./-]+/)?([a-zA-Z][\w.-]{0,31})(?:\s|$)", command, re.ASCII)
        if not match:
            return "run a shell command"
        name = match[1]
        if name in {"git", "npm", "docker", "kubectl", "gh", "glab", "uv", "brew"}:
            verb = re.match(r"([a-z][a-z-]{0,24})(?:\s|$)", command[match.end():])
            if verb:
                name += " " + verb[1]
        kind = "a compound shell command" if re.search(r"[;&|\n`<>$]", command) else "a shell command"
        return f"run {kind} starting with {name}"
    if tool in {"Write", "Edit", "Read", "MultiEdit", "apply_patch"}:
        return {"Write": "write a file", "Edit": "edit a file", "Read": "read a file",
                "MultiEdit": "edit a file", "apply_patch": "apply a code change"}[tool]
    name = tool.split("__")[-1]
    if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,60}", name):
        return "use the " + name.replace("_", " ").replace("-", " ") + " tool"
    return "use a tool"


def event_request(event, client):
    if (event.get("hook_event_name") != "PermissionRequest" or not event.get("tool_name")
            or not isinstance(event.get("tool_name"), str) or "tool_input" not in event
            or not isinstance(event.get("cwd"), str) or not event["cwd"].startswith("/")
            or not isinstance(event.get("session_id"), str) or not event["session_id"]
            or (client == "codex") != bool(event.get("turn_id"))):
        return None
    data = event["tool_input"]
    if event["tool_name"] == "Bash" and (not isinstance(data, dict) or not isinstance(data.get("command"), str)):
        return None
    return {"cwd": event["cwd"], "session": event["session_id"],
            "action": describe(event["tool_name"], data)}


def receive(channel):
    with channel.makefile("rb") as stream:
        line = stream.readline(LIMIT)
    require(line.endswith(b"\n"), "Invalid local request.")
    return json.loads(line)


def hook(event, client):
    request = event_request(event, client)
    if not request or not STATE.exists():
        return {}
    private(STATE, directory=True)
    # Never let another hook queue a second paid call behind an outstanding one.
    # If busy, leave that prompt with its native client.
    with (STATE / "pending.lock").open("a") as lock, socket.socket(socket.AF_UNIX) as s:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {}
        s.settimeout(CALL_WINDOW + 10)
        try:
            s.connect(str(STATE / (client + ".sock")))
        except (FileNotFoundError, ConnectionRefusedError):
            return {}
        s.sendall(json.dumps(request).encode() + b"\n")
        result = receive(s)
    if result == "pass":
        return {}
    decision = {"behavior": "deny", "message": "Phone approval was not confirmed. Do not retry."}
    if result == "allow":
        decision = {"behavior": "allow"}
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": decision}}


def handle(server, api, config, args):
    print(f"Listening for {CLIENTS[args.client]} in {args.cwd}. Anyone answering can approve.", flush=True)
    while True:
        channel, _ = server.accept()
        with channel:
            channel.settimeout(3)
            request = receive(channel)
            if (request["cwd"] != str(args.cwd)
                    or args.session and args.session != request["session"]):
                channel.sendall(b'"pass"\n')
                continue
            # Keep a decision on the requesting socket. Never broadcast or cache it.
            result = "deny"
            try:
                if call_once(api, config, args.client, request["action"], time.monotonic() + CALL_WINDOW):
                    result = "allow"
            finally:
                channel.sendall(json.dumps(result).encode() + b"\n")
                print(f"Hook decision: {result}", flush=True)
            if args.once:
                return


def listen(args):
    require(args.cwd.is_dir(), "Select an existing working directory.")
    api, config = Skysay(args.key_file), read_config(args.config)
    preflight(api, config)
    if args.check:
        print("Preflight passed. No call made.")
        return
    STATE.mkdir(mode=0o700, exist_ok=True)
    private(STATE, directory=True)
    path = STATE / (args.client + ".sock")
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        try:
            server.listen(1)
            handle(server, api, config, args)
        finally:
            path.unlink(missing_ok=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    key_default = STATE / "key"
    listing = sub.add_parser("resources", help="List agent and caller IDs without placing a call")
    listing.add_argument("--key-file", type=Path, default=key_default)
    for mode in ("settings", "hook", "listen"):
        command = sub.add_parser(mode)
        command.add_argument("client", choices=CLIENTS)
    command.add_argument("--config", type=Path, default=STATE / "phone.json")
    command.add_argument("--key-file", type=Path, default=key_default)
    command.add_argument("--cwd", type=lambda path: Path(path).resolve(strict=True), default=Path.cwd())
    command.add_argument("--session", help="Restrict to a particular CLI session ID")
    command.add_argument("--once", action="store_true", help="Stop after the first matching request")
    command.add_argument("--check", action="store_true", help="Verify configuration without starting")
    args = parser.parse_args()
    if args.mode == "resources":
        resources(Skysay(args.key_file))
    elif args.mode == "settings":
        print(json.dumps(settings(args.client), indent=2))
    elif args.mode == "listen":
        listen(args)
    else:
        output = hook(json.load(sys.stdin), args.client)
        if output:
            print(json.dumps(output))


if __name__ == "__main__":
    try:
        main()
    except SetupError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print("Missing setup file. Check your key file and, for listen, phone.json.", file=sys.stderr)
        sys.exit(1)
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, AttributeError, KeyboardInterrupt) as exc:
        # Never echo call data, a phone number, credentials or arbitrary hook input.
        print("Phone Skills stopped without granting permission.", type(exc).__name__, file=sys.stderr)
        sys.exit(1)
