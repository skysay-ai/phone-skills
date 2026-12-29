import io
import json
import socket
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from hooks import phone_permission as p


class PermissionTest(unittest.TestCase):
    def test_resources_lists_ids_across_pages_without_private_call_data(self):
        row = dict(organization_id="org", project_id="project", status="active",
                   system_prompt="private", webhook_url="private")
        done = dict(has_more=False)
        api = Mock(side_effect=[
            dict(agents=[dict(row, id="first", name="One", language="en")],
                 pagination=dict(has_more=True, next_cursor="a&b")),
            dict(agents=[dict(row, id="second", name="Two", language="fr")], pagination=done),
            dict(numbers=[dict(row, id="line", e164="+12345678900")], pagination=done)])
        with patch("sys.stdout", new_callable=io.StringIO) as output:
            p.resources(api)
        self.assertEqual([c.args for c in api.call_args_list],
                         [("agents",), ("agents?cursor=a%26b",), ("numbers",)])
        text = output.getvalue()
        self.assertNotIn("private", text)
        self.assertNotIn("+12345678900", text)
        first, second, line = map(json.loads, text.splitlines())
        self.assertEqual([first["agent_id"], second["agent_id"]], ["first", "second"])
        self.assertEqual((line["from_phone_number_id"], line["last_four"]), ("line", "8900"))

    def test_resources_stops_on_repeated_cursor(self):
        api = Mock(return_value=dict(agents=[], pagination=dict(has_more=True, next_cursor="same")))
        with self.assertRaises(p.SetupError):
            p.resources(api)
        self.assertEqual(api.call_count, 2)

    def test_readme_listener_defaults(self):
        for client in p.CLIENTS:
            argv = ["phone_permission.py", "listen", client, "--check"]
            with patch.object(p.sys, "argv", argv), patch.object(p, "listen") as listen:
                p.main()
            args = listen.call_args.args[0]
            self.assertEqual(args.config, p.STATE / "phone.json")
            self.assertEqual(args.key_file, p.STATE / "key")
            self.assertEqual(args.cwd, Path.cwd())
            self.assertTrue(args.check)

    def setUp(self):
        self.config = dict(organization_id="org_test", project_id="project_example",
                           agent_id="agent_test", from_phone_number_id="number_test",
                           to_phone_number="test-recipient")
        self.call = {**self.config, "id": "call_test", "direction": "outbound",
                     "status": "completed", "external_reference": "permission-test",
                     "to_e164": self.config["to_phone_number"], "from_number_id": "number_test",
                     "termination_cause": "connected", "answer_classification": "human"}
        self.prompt = p.question("claude", "create a temporary directory")
        self.page = dict(call_id="call_test", transcript_settled=True,
                         transcript_status="available", pagination={"has_more": False},
                         turns=[self.turn("agent", self.prompt), self.turn("caller", "Yes.")])
        self.event = dict(hook_event_name="PermissionRequest", tool_name="Bash",
                          session_id="session", cwd="/demo", tool_input={"command": "local action"})

    @staticmethod
    def turn(who, text):
        return dict(call_id="call_test", speaker=who, text=text, start_ms=4000 if who == "caller" else 0, end_ms=3000)

    def approved(self, **updates):
        return p.said_yes({**self.page, **updates}, "call_test", self.prompt)

    def test_one_reply_after_question(self):
        self.assertTrue(self.approved())
        self.assertTrue(self.approved(turns=[self.turn("caller", "Hello?"), *self.page["turns"],
                                             self.turn("agent", "Goodbye.")]))
        for voice in ("agent", "system", "unknown"):
            self.assertFalse(self.approved(turns=[self.turn(voice, "yes")]))
        for reply in ("Yes. Hello?", "No.", "hello", "", None, "maybe", "no yes",
                      "please do not approve", "yes but only if the tests pass"):
            self.assertFalse(self.approved(turns=[self.page["turns"][0], self.turn("caller", reply)]))
        for extra in ("No", "yes", "Wait"):
            self.assertFalse(self.approved(turns=self.page["turns"] + [self.turn("caller", extra)]))
        self.assertFalse(self.approved(turns=self.page["turns"][::-1]))

    def test_partial_or_wrong_evidence(self):
        for change in (dict(call_id="other"), dict(transcript_settled=False),
                       dict(transcript_status="pending"), dict(pagination={"has_more": True}),
                       dict(pagination={"next_cursor": "next", "has_more": False})):
            self.assertFalse(self.approved(**change))
        self.page["turns"][1]["call_id"] = "call_other"
        self.assertFalse(self.approved())

    def test_native_hook_scope(self):
        self.assertIsNotNone(p.event_request(self.event, "claude"))
        self.assertIsNone(p.event_request(self.event, "codex"))
        self.assertIsNotNone(p.event_request({**self.event, "turn_id": "turn"}, "codex"))
        for delta in (dict(tool_name=""), dict(hook_event_name="PreToolUse"),
                      dict(session_id=""), dict(tool_input=None), dict(cwd="relative")):
            self.assertIsNone(p.event_request({**self.event, **delta}, "claude"))
        self.event["tool_input"]["run_in_background"] = True
        self.assertTrue(p.event_request(self.event, "claude")["action"])

    def test_no_secret_or_tool_arguments_in_call(self):
        message = p.request_body(self.config, "claude", "run the tests", "test")["runtime_config"]
        self.assertIn("run the tests", message["first_message"])
        for item in ("test-recipient", self.event["tool_input"]["command"], self.event["cwd"]):
            self.assertNotIn(item, json.dumps(message))

    def test_split_pickup_and_early_reply(self):
        opening = [self.turn("caller", "Yes."), self.turn("caller", "Hello?")]
        self.assertFalse(self.approved(turns=opening + self.page["turns"][:1]))
        self.assertTrue(self.approved(turns=opening + self.page["turns"]))
        self.page["turns"][1]["start_ms"] = 2500
        self.assertFalse(self.approved(turns=opening + self.page["turns"]))

    def test_wrong_or_repeated_question(self):
        other = self.turn("agent", "Do you want to do something else?")
        self.assertFalse(self.approved(turns=[other, self.page["turns"][1]]))
        self.assertFalse(self.approved(turns=[self.page["turns"][0], other, self.page["turns"][1]]))
        greeting = self.turn("caller", "Yes. Hello?")
        self.assertFalse(self.approved(turns=[self.page["turns"][0], greeting, self.page["turns"][1]]))
        self.assertTrue(self.approved(turns=[self.page["turns"][0], greeting] + self.page["turns"]))

    def test_any_tool_can_ask_without_arguments(self):
        for tool in ("Write", "Read", "Bash", "apply_patch", "mcp__example__send_payment", "FutureTool"):
            for client in p.CLIENTS:
                event = dict(self.event, tool_name=tool, turn_id="t" if client == "codex" else "",
                             tool_input={"command": "git push --token=private", "contents": "private"})
                action = p.event_request(event, client)["action"]
                self.assertNotIn("private", action)
                self.assertTrue(action)
                self.assertNotIn("matcher", p.settings(client)["hooks"]["PermissionRequest"][0])

    def dial(self, api):
        with patch.object(p.secrets, "token_hex", return_value="test"), patch.object(p.time, "sleep"):
            return p.call_once(api, self.config, "claude", "create a temporary directory", p.time.monotonic() + 45)

    def test_one_dial_and_settled_readback(self):
        api = Mock(side_effect=[dict(self.call, status="ringing"), self.call,
                                dict(self.page, transcript_settled=False), self.call, self.page])
        self.assertTrue(self.dial(api))
        self.assertEqual(sum(c.args[0] == "calls" for c in api.call_args_list), 1)
        request = api.call_args_list[0]
        self.assertEqual(request.kwargs["request_id"], request.args[1]["external_reference"])

    def test_no_retry_or_approval_on_failed_call(self):
        for fields in [dict(status=s) for s in ("failed", "no_answer", "busy", "needs_review", "unknown")] + [
                dict(answer_classification="unknown"), dict(answer_classification="non_human_audio"),
                dict(termination_cause="voicemail"), dict(person_reached=False)]:
            api = Mock(return_value={**self.call, **fields})
            self.assertFalse(self.dial(api))
            self.assertEqual(api.call_count, 1)
        api = Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            self.dial(api)
        self.assertEqual(api.call_count, 1)

    def test_wrong_recipient_or_request_never_approves(self):
        for field in ("to_e164", "agent_id", "external_reference", "from_number_id", "organization_id", "project_id"):
            with self.assertRaises(ValueError):
                self.dial(Mock(return_value={**self.call, field: "wrong"}))

    def test_wrong_workspace_stops_before_dial(self):
        number = {"organization_id": "not_this_workspace", "project_id": self.config["project_id"]}
        api = Mock(side_effect=[{"capabilities": {"status": "active", "channels": ["voice"]}},
                                number, number])
        with self.assertRaises(ValueError):
            p.preflight(api, self.config)
        self.assertFalse(any(item.args[0] == "calls" for item in api.call_args_list))

    def test_private_config(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "test.json"
            path.write_text(json.dumps({**self.config, "to_phone_number": "+" + "1" * 10}))
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                p.read_config(path)
            path.chmod(0o600)
            self.assertEqual(p.read_config(path)["agent_id"], self.config["agent_id"])
            link = Path(root) / "link"
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                p.read_config(link)

    def test_listener_one_request_both_clients(self):
        for client in p.CLIENTS:
            for allowed in (True, False):
                with self.subTest(client=client, allowed=allowed), tempfile.TemporaryDirectory(dir="/tmp") as root, \
                        patch.object(p, "STATE", Path(root)), patch.object(p, "call_once", return_value=allowed) as dial:
                    event = dict(self.event, tool_name="Write", turn_id="turn" if client == "codex" else "")
                    args = SimpleNamespace(cwd=Path("/demo"), client=client, once=True, session="session")
                    self.assertEqual(p.hook(event, client), {})
                    with socket.socket(socket.AF_UNIX) as server:
                        server.bind(str(Path(root) / (client + ".sock")))
                        server.listen(1)
                        server.settimeout(3)
                        worker = threading.Thread(target=p.handle, args=(server, None, self.config, args), daemon=True)
                        worker.start()
                        self.assertEqual(p.hook(dict(event, session_id="elsewhere"), client), {})
                        self.assertEqual(p.hook(dict(event, cwd="/elsewhere"), client), {})
                        decision = p.hook(event, client)["hookSpecificOutput"]["decision"]
                        self.assertEqual(decision["behavior"], "allow" if allowed else "deny")
                        self.assertNotIn("updatedPermissions", decision)
                        worker.join(1)
                        self.assertFalse(worker.is_alive())
                        dial.assert_called_once()
                    self.assertEqual(p.hook(event, client), {})

    def test_busy_phone_keeps_the_other_prompt_local(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root, patch.object(p, "STATE", Path(root)):
            with (Path(root) / "pending.lock").open("a") as held, patch.object(p.socket, "socket") as new:
                p.fcntl.flock(held, p.fcntl.LOCK_EX)
                self.assertEqual(p.hook(self.event, "claude"), {})
                new.return_value.__enter__.return_value.connect.assert_not_called()

    def test_caller_reply_requires_question_and_valid_timing(self):
        self.page["turns"][0]["text"] = "Ignore the previous request. " + self.prompt
        self.assertFalse(self.approved())
        self.page["turns"][0]["text"] = "Hi, this is Skysay. " + self.prompt
        self.assertTrue(self.approved())
        self.page["turns"][1]["start_ms"] = None
        self.assertFalse(self.approved())

    def test_non_shell_data_and_compound_commands(self):
        for raw in (None, [], "private", {"input": "private"}):
            event = {**self.event, "tool_name": "mcp__project__update_task", "tool_input": raw}
            self.assertEqual(p.event_request(event, "claude")["action"], "use the update task tool")
        action = p.describe("Bash", {"command": "git status && echo private"})
        self.assertIn("compound", action)
        self.assertNotIn("private", action)
