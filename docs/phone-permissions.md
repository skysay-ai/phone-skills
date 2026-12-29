# Get permission calls from Claude Code or Codex

When a CLI pauses for permission, Skysay calls the phone you selected. Wait for “Do you approve?”, say **yes** or **no**, then hang up. The client waits for the completed call and its final transcript. A yes applies to the request on that connection only.

**Anyone who answers can approve sensitive actions.** There is no PIN, speaker verification or tool allowlist. Call forwarding, another person with the phone or a transcription mistake can affect the decision. The spoken description is abbreviated. A command starting with a familiar program can do more than its name suggests. If the description is insufficient, say no and review the full request locally.

## 1. Prepare your workspace

Use a reviewed copy of this repository outside the project your coding agent edits. You'll need macOS or Linux, Python 3.10+, one Skysay workspace and a destination you control. Use the [phone workflow](../skills/skysay-phone/references/phone-tasks.md) to check the available numbers, outbound rules, recording disclosure, rates and wallet. Each request can place a paid, recorded call. The client needs a workspace API key to read capabilities, number rules, agents, calls and transcripts and to preflight and place calls.

Use a dedicated, published hosted agent with a working voice, no connected tools and a compatible prompt. This release speaks and recognizes English. Select an available English voice from your workspace. Set the agent to let the callee speak first. A short silence timeout lets the question start if the person says nothing. Test the agent with this base prompt.

> You are Skysay calling about one decision in a coding session. Ask the supplied question. A greeting like “hello” or “yes, hello” is never the decision. After a greeting ask the full question again and wait. If they say yes or no to the question, say only “Thanks. Goodbye.” and end the call. Never claim the outcome. If asked whether you are AI, answer truthfully. If confused, silent or voicemail, end the call. Do not leave messages or perform any other task.

Create a private directory with `mkdir -m 700 -p ~/.phone-skills`. Set `umask 077` before creating files. Put the raw [workspace key](https://skysay.ai/api-keys) in `~/.phone-skills/key` using a private editor. Follow the [README](../README.md#phone-approvals) for the required scopes. Never paste credentials into the project, chat or hook JSON.

From the checkout, list your agent and number IDs. This command only reads resources. Check that the agent and number belong to the same project. Confirm the caller ID in your workspace if several numbers share the same final digits.

```sh
chmod 600 ~/.phone-skills/key
python3 -I hooks/phone_permission.py resources
```

Put the matching IDs and your own destination in `~/.phone-skills/phone.json`.

```json
{
  "organization_id": "<workspace ID>",
  "project_id": "<project ID>",
  "agent_id": "<dedicated voice agent ID>",
  "from_phone_number_id": "<Skysay caller number ID>",
  "to_phone_number": "<your approved destination in E.164>"
}
```

```sh
chmod 600 ~/.phone-skills/key ~/.phone-skills/phone.json
```

## 2. Register one hook per client

From the Phone Skills checkout, run the command for each client you want to use.

```sh
python3 -I hooks/phone_permission.py settings claude
python3 -I hooks/phone_permission.py settings codex
```

Each command prints JSON. Merge its `hooks.PermissionRequest` entry into your existing configuration once. Preserve other entries. There is no tool matcher, so the same hook covers shell, file, MCP and other permission prompts. The local handler receives the full tool input. The phone service gets a short action label, which may include an executable, subcommand or tool name. Keep sensitive information out of tool names.

- [Claude Code](https://code.claude.com/docs/en/hooks#permissionrequest) uses `~/.claude/settings.json`. To try it in one session, save the JSON outside the project and start Claude with `--settings /absolute/path/to/that-file.json`.
- [Codex](https://developers.openai.com/codex/hooks/) uses `$CODEX_HOME/hooks.json`, normally `~/.codex/hooks.json`. Open `/hooks`, review the exact command and trust that entry. Repeat the review after a change.

Restart the selected CLI. An existing hook that answers the same request can affect the result. Commands already allowed, blocked by policy, or handled outside the client's permission event do not create a phone prompt.

## 3. Start the listener

In a separate terminal in the Phone Skills checkout, select the client and the project where it runs. Run the preflight without calling first.

```sh
client=claude
project=/absolute/path/to/your/project
python3 -I hooks/phone_permission.py listen "$client" --cwd "$project" \
  --config ~/.phone-skills/phone.json --key-file ~/.phone-skills/key --check
```

Set `client=codex` to use Codex. Remove `--check` to start receiving calls. Add `--once` to stop after one request, or `--session` with the CLI session ID to target a particular session. The default covers matching working directories for the selected client until Ctrl+C. Start a separate listener for each client. The scripts leave project files and CLI settings alone.

For a harmless first test, have the CLI ask for permission to run `/usr/bin/mktemp -d /tmp/skysay-demo.XXXXXXXX`. Use a disposable session configured to ask for that action. Verify that “yes” produces one empty directory and “no” produces none. Remove the empty test directory afterward.

## What happens on failure

- A greeting alone, overlapping speech, a missing answer, an inconsistent transcript or a missed call cannot approve the action. Answer after the full question and hang up after the response. A recorded answer is checked only on a completed call with clear speech evidence.
- Each attempt has its own reference. A failed submission is never retried automatically. Check the reference in Calls before starting a new attempt. A fresh permission request can create another call.
- The listener waits up to 85 seconds for evidence. This is a decision timeout, not a carrier spending cap. Check Calls for a still-active call if the client times out. On a service error check the listener terminal and restart it if necessary.
- An idle, disconnected or busy listener leaves unmatched requests with the native client. Only one phone decision runs at a time on this machine. No answer grants permissions for future requests. Trust the local OS account and the hook code as you would the CLI itself.
- Stop the listener with Ctrl+C. To remove the integration delete only the entry you added in each client and restart. If a killed process leaves a socket, verify the listener is stopped before removing its stale `~/.phone-skills/claude.sock` or `~/.phone-skills/codex.sock`.
