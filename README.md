# Phone Skills

**Claude Code or Codex needs permission while you’re away? Your phone can ring.** Hear a short description of the action, say “yes” or “no”, then hang up. Your answer applies once.

> **Skysay** “Claude Code wants to create a temporary directory. Do you approve?”
>
> **You** “Yes.”

Phone Skills also includes 18 [Skysay](https://skysay.ai) skills for calls, SMS, bookings and voice agents. You can use them without setting up permission calls.

| What you want | Where to start |
| --- | --- |
| Answer a pending Claude Code or Codex permission prompt by phone | [Set up phone approvals](#phone-approvals) |
| Have an assistant call you for a decision, book an appointment or check a delivery | [Connect your assistant](#connect-your-assistant) |
| See all 18 skills for calling, SMS and voice agents | [Browse the skills](#skills) |

## Phone approvals

The local hook runs on macOS or Linux with Python 3.10+. It calls [Skysay](https://skysay.ai) directly with a workspace API key. Installing skills or connecting MCP alone won't enable permission calls.

**Anyone who answers the phone can approve sensitive actions.** There is no PIN or speaker check. The spoken summary omits most arguments. Say no and review locally if you need more detail. Each prompt can place a paid, recorded call.

### 1. Set up your phone and voice agent

1. Choose a funded workspace, an outbound-ready number and a dedicated, published English voice agent with no tools. Set the callee to speak first. Use the [tested agent prompt and setup guide](docs/phone-permissions.md#1-prepare-your-workspace).
2. Create a [workspace API key](https://skysay.ai/api-keys) with `onboarding:read`, `numbers:read`, `agents:read`, `policy:evaluate`, `calls:write`, `calls:read` and `recordings:read`. Keep it out of chat and your project.
3. Clone this repository outside the project you work on. In a private terminal, save only the raw key in the file opened by the editor.

```sh
git clone https://github.com/skysay-ai/phone-skills.git "$HOME/phone-skills"
umask 077
mkdir -p "$HOME/.phone-skills"
chmod 700 "$HOME/.phone-skills"
nano "$HOME/.phone-skills/key"
chmod 600 "$HOME/.phone-skills/key"
python3 -I "$HOME/phone-skills/hooks/phone_permission.py" resources
```

The last command lists agent IDs and number IDs without placing a call. Choose records with matching workspace and project IDs. Caller numbers show only their last four digits.

Create `~/.phone-skills/phone.json` in your editor. Replace every placeholder. The destination is your own phone number with its country code and leading `+`.

```json
{
  "organization_id": "<workspace ID>",
  "project_id": "<project ID>",
  "agent_id": "<voice agent ID>",
  "from_phone_number_id": "<outbound number ID>",
  "to_phone_number": "<your phone in E.164 format>"
}
```

```sh
chmod 600 "$HOME/.phone-skills/phone.json"
```

### 2. Register your client

#### Claude Code

```sh
python3 -I "$HOME/phone-skills/hooks/phone_permission.py" settings claude
```

Add the printed `hooks.PermissionRequest` entry once to `~/.claude/settings.json`. If the file is new, use the complete JSON. Preserve any other hooks. Restart Claude Code and check `/hooks`. For a single session, save the printed JSON to a new file and start `claude --settings /absolute/path/to/that-file.json` instead. [Claude Code hook reference](https://code.claude.com/docs/en/hooks#permissionrequest)

#### Codex

```sh
python3 -I "$HOME/phone-skills/hooks/phone_permission.py" settings codex
```

Add the printed `hooks.PermissionRequest` entry once to `~/.codex/hooks.json` or `$CODEX_HOME/hooks.json` if set. If the file is new, use the complete JSON. Restart Codex, open `/hooks`, inspect the command and trust that entry. Untrusted hooks are skipped. [Codex hook reference](https://developers.openai.com/codex/hooks/)

### 3. Start listening

Open a second terminal in **the same project directory as your CLI**. Choose `claude` or `codex`. The first command checks the configuration without dialing. Start the listener only after that check passes.

```sh
client=claude  # or codex
hook="$HOME/phone-skills/hooks/phone_permission.py"
python3 -I "$hook" listen "$client" --check
```

```sh
python3 -I "$hook" listen "$client" --once
```

Ask the CLI to request permission to create an empty temporary directory. Wait until you hear “Do you approve?”, answer and hang up. The CLI resumes after the call ends and the transcript settles. A missed call or greeting alone cannot approve anything.

Remove `--once` to keep listening until Ctrl+C. All tool types that emit a permission request are eligible. If the CLI already allows or forbids the action, no new permission prompt reaches the hook. See [troubleshooting and removal](docs/phone-permissions.md#what-happens-on-failure).

## Connect your assistant

Use these instructions for ordinary calls, messages and voice-agent tasks. In supported clients, the **skysay-phone** skill can also call you to ask a question before the assistant continues. Only the [local hook above](#phone-approvals) answers a native permission prompt in this release. Other clients can still require an on-screen confirmation.

### Install the skills

For a local client, replace `claude-code` with its installer name from the table below. Review the destinations before confirming. Install all 18 together so the shared references resolve.

```sh
npx skills@1.12.2 add skysay-ai/phone-skills --skill '*' --agent claude-code --global --copy
```

For manual installation, copy the directories under [skills/](skills/) into the client's skills folder as siblings. Restart the client. Hosted clients such as Grok Bot and ChatGPT use their own connection flows.

### Connect Skysay

Use the remote Streamable HTTP server `https://api.skysay.ai/mcp` with browser OAuth. Choose your workspace on Skysay's consent screen. Grant `calls:write` to place calls and `recordings:read` to check transcripts. If already connected, check the existing account before adding another one.

| Client | Installer name | Connect and sign in |
| --- | --- | --- |
| [Claude Code](https://skysay.ai/docs/claude-code) | `claude-code` | Run `claude mcp add --transport http skysay https://api.skysay.ai/mcp` in your project. In Claude Code open `/mcp` and authenticate Skysay. |
| [Codex](https://skysay.ai/docs/codex) | `codex` | Run `codex mcp add skysay --url https://api.skysay.ai/mcp`, then `codex mcp login skysay`. |
| [Hermes Agent](https://skysay.ai/docs/hermes) | `hermes-agent` | Use Hermes 0.23.0 or later for the Skysay plugin. Follow the [Hermes steps below](#hermes-agent). |
| [OpenClaw](https://docs.openclaw.ai/cli/mcp/registry) | `openclaw` | Run `openclaw mcp add skysay --url https://api.skysay.ai/mcp --transport streamable-http --auth oauth`, then `openclaw mcp login skysay`. Use a private profile if others share your gateway. |
| [Grok Bot](https://skysay.ai/docs/grok-bot) | Hosted | Add the [Skysay Caller template](https://x.ai/bot/_UO6crmwQ8v1CHurN4rDQ) in the Grok Bot app. Ask it to connect your Skysay workspace and complete browser sign-in. |
| [Grok Build CLI](https://docs.grok.com/build/features/mcp-servers) | `grok` | Run `grok mcp add --transport http skysay https://api.skysay.ai/mcp`, then `grok mcp login skysay`. |
| [Google Antigravity](https://antigravity.google/docs/mcp/?tab=cli) | `antigravity` or `antigravity-cli` | Run `agy mcp add --type http skysay https://api.skysay.ai/mcp`, or add the URL under MCP Servers. Choose Authenticate for Skysay. |
| [Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) | `gemini-cli` | Run `gemini mcp add --transport http skysay https://api.skysay.ai/mcp`, then use `/mcp auth skysay` in Gemini. |
| [OpenCode](https://opencode.ai/docs/mcp-servers/) | `opencode` | Run `opencode mcp add`, choose a remote server named `skysay` with the URL above, then `opencode mcp auth skysay`. |
| [Cursor](https://cursor.com/docs/context/mcp) | `cursor` | Add the remote server to your MCP settings using the [Cursor configuration below](#cursor), then connect Skysay. |
| [Claude](https://skysay.ai/docs/connect-claude) | Hosted | Add a custom connector with the server URL above, choose Connect and authorize your workspace. |
| [ChatGPT](https://skysay.ai/docs/chatgpt) | Hosted | Install the Skysay plugin and use its existing connection. Its reviewed package has a separate release cycle and [account limits](distributions/openai/transactions.md). |

#### Hermes Agent

Run `hermes plugins install skysay`. In the active profile's `config.yaml`, merge this entry with any existing servers, then run `hermes mcp login skysay`. The [Skysay Hermes guide](https://skysay.ai/docs/hermes) explains the trust and sign-in settings. Hermes can ask for confirmation before placing the call.

```yaml
mcp_servers:
  skysay:
    url: https://api.skysay.ai/mcp
    auth: oauth
    enabled: true
    trust: untrusted
    oauth:
      cimd: false
```

#### Cursor

Merge the `skysay` entry into `~/.cursor/mcp.json`. Keep your existing servers.

```json
{
  "mcpServers": {
    "skysay": { "url": "https://api.skysay.ai/mcp" }
  }
}
```

### Check your connection

> Use Skysay to show my connected workspace, available caller numbers and voice agents. Don't call anyone, send anything or change settings.

If a client cannot find Skysay, follow the [connection guide](https://skysay.ai/docs/connect). Calls require purchased funds, a working agent and an outbound-ready number. Confirm who to call, why and what the agent may share before placing a paid call.

### Ask for a decision by phone

> If you need my decision on the proposal, call me once at the number I confirm. Ask whether to keep the draft short or include the full appendix. Wait for my answer, apply that choice to the draft and leave it unpublished. If you can't reach me, pause.

This workflow needs an assistant that can use Skysay tools while working. It cannot wake an already paused application or change the client's own permission settings.

## Skills

### Everyday phone tasks

| Skill | What it does |
| --- | --- |
| [skysay-phone](skills/skysay-phone/SKILL.md) | Shared calling workflow, custom errands, numbers, SMS and results |
| [skysay-get-phone-number](skills/skysay-get-phone-number/SKILL.md) | Compare eligible numbers, explain costs and verify order status |
| [skysay-book-restaurant](skills/skysay-book-restaurant/SKILL.md) | Reserve a table within approved dates and alternatives |
| [skysay-confirm-business-hours](skills/skysay-confirm-business-hours/SKILL.md) | Check branch hours, holidays and service cutoffs |
| [skysay-manage-appointment](skills/skysay-manage-appointment/SKILL.md) | Book, change or cancel an identified appointment |
| [skysay-check-availability](skills/skysay-check-availability/SKILL.md) | Check stock, product prices, parts or repair readiness |
| [skysay-compare-service-quotes](skills/skysay-compare-service-quotes/SKILL.md) | Collect comparable quotes from approved businesses |
| [skysay-follow-up-case](skills/skysay-follow-up-case/SKILL.md) | Follow up an order, repair, delivery, refund or support case |

### Agent setup, testing and business operations

| Skill | What it does |
| --- | --- |
| [skysay-setup-and-test-agent](skills/skysay-setup-and-test-agent/SKILL.md) | Check readiness, configure an agent and verify an approved test |
| [skysay-test-and-review-agent](skills/skysay-test-and-review-agent/SKILL.md) | Prepare simulation scenarios, preview costs and assess results |
| [skysay-appointment-reminders](skills/skysay-appointment-reminders/SKILL.md) | Prepare and schedule bounded appointment-confirmation campaigns |
| [skysay-call-review](skills/skysay-call-review/SKILL.md) | Review selected calls for outcomes, evidence gaps and next actions |
| [skysay-feedback-survey](skills/skysay-feedback-survey/SKILL.md) | Run an approved questionnaire and report actual responses |
| [skysay-setup-receptionist](skills/skysay-setup-receptionist/SKILL.md) | Configure answering behavior, number routing and handoff rules |
| [skysay-omnichannel-support](skills/skysay-omnichannel-support/SKILL.md) | Check connected inboxes, web chat and handoffs |
| [skysay-outbound-campaigns](skills/skysay-outbound-campaigns/SKILL.md) | Prepare an audience, check batches and review campaign outcomes |
| [skysay-crm-calling](skills/skysay-crm-calling/SKILL.md) | Call a selected CRM contact or log a completed call without redialing |
| [skysay-customer-follow-ups](skills/skysay-customer-follow-ups/SKILL.md) | Identify open commitments and prepare a callback list |

## Examples

- “Use skysay-book-restaurant to prepare a booking for four tomorrow at 19:00. You may accept 18:30–20:00. Show the plan before calling.”
- “Use skysay-manage-appointment to move my garage visit to an approved afternoon. Keep the existing booking until a replacement is confirmed.”
- “Use skysay-check-availability to ask this branch whether it has the exact part I specified and what the total price is.”
- “Use skysay-compare-service-quotes to compare these three cleaners for the same job. Collect quotes without booking.”
- “Use skysay-test-and-review-agent to draft a test suite for this agent and preview its cost before running it.”
- “Use skysay-call-review to review these call IDs and identify confirmed commitments and unresolved questions.”

## Boundaries

A skill cannot add a capability missing from the connected service or client.

Task approval is assistant behavior; OAuth consent and workspace controls do not verify approval of every task. Per-call briefs append to a saved agent prompt, so the selected agent must be compatible. Scheduled campaigns use Skysay's durable scheduling. Calendar/CRM writes and notifications after a chat ends require actual connected integrations or host automation.

The installation command installs instructions. It does not purchase numbers, change number routing, launch campaigns or authorize test calls. Costs and availability come from the connected workspace and [current Skysay pricing](https://skysay.ai/pricing).

## Maintain the package

```sh
python3 -m pip install -r requirements-dev.txt
python3 scripts/validate_skills.py
python3 -m unittest discover -s tests
```

Contributor tests use PyYAML. The optional permission hook uses the Python standard library. The other skills call Skysay through their connected client.

### Build the ChatGPT update

From a reviewed checkout, supply the original private November 4 submission archive, not a directory export with potentially different metadata. The builder checks its digest, keeps the icon and review material private, supplies the public OAuth discovery settings, and bundles only the declared skills and references. Keep both archives outside this repository.

```sh
python3 -m scripts.build_openai /private/path/skysay-openai-0.1.10-nov4.zip /private/path/skysay-openai-0.1.11.zip
```

Check the generated inventory, try representative prompts against a test workspace, and upload the new ZIP to the existing plugin. Verify the saved connection and skill checks before submitting. Packaging does not authorize or execute any phone activity.

The [research and rationale](docs/research.md) explain the sources and scope of the skills. Original task instructions were inspired by [PhoneZero](https://github.com/function1st/PhoneZero); the workflows here use Skysay. [MIT license](LICENSE) applies to this repository; the hosted service has its own [terms](https://skysay.ai/terms).
