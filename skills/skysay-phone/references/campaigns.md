# Bounded campaign workflow

Load [workspace operations](workspace-operations.md), [the phone skill](../SKILL.md) and [the calling workflow](phone-tasks.md) before preparing an outbound campaign. If any is unavailable, stop before launch. A specialty supplies its task-specific facts and outcome rules.

## Prepare the list and agent

Resolve the project, compatible published agent, caller numbers, authorized recipients, consent basis, timezone rules, calling windows, finite attempt limits, end time and cost basis. Confirm whether the task is a draft or an approved launch. Check workspace capabilities and number rules. A draft approval does not authorize launch.

Use `list_contact_lists`, `get_contact_list` and `list_contacts` to inspect an existing list, or `create_contact_list` and `add_contacts` for the requested import. Use only source data the user authorized. Preserve external references and task variables, deduplicate the intended recipient/task pairs and report missing or invalid entries. Read the current contact and campaign schemas before choosing field names. A display name alone is not a stable match for a customer or appointment.

Provide each call with its own appointment, survey or other task facts using the agent's supported variables/templates. Verify the actual mapping in the published agent. Do not rely on an ad hoc `runtime_config` field in `create_campaign`, and do not insert every customer's details into one common prompt. Never invent absent dates, consent records, appointment identifiers or callback numbers.

Use a dedicated list or campaign when the requested population differs from an existing one. Record the IDs and reconcile uncertain creates/imports before repeating them. A second campaign is a new calling job, not an idempotent recovery mechanism.

Treat an attached contact list as an immutable snapshot in this workflow. The exposed contact tools can add rows but do not provide an edit/delete path for correcting them. Do not append a correction beside a stale record. Build a new list from the corrected remaining population and a new draft pointing to that list, then verify the saved list ID. Leave a superseded draft unlaunched. For stale scheduled, paused or active work, stop future attempts using the supported cancellation path and verify its state before launching a replacement; do not resume the stale campaign. Reconcile queued, live, completed and uncertain attempts first. Exclude recipients with unresolved original attempts, already satisfied or otherwise closed task outcomes, and any recorded opt-out (persisted or chat-only) at its requested scope. Retain a retry only when that task remains eligible within its original total attempt/cost limits across both campaigns. Verify these exclusions in the replacement audience. If prior outcomes, opt-outs, limits or cancellation cannot be established, return the blocker instead of launching the replacement.

## Save and launch

Use `create_campaign` for a draft with the actual required project, agent, caller numbers, contact list, purpose and consent basis. The live schema also governs schedule, timezone behavior, windows, retries and concurrency. Pick values appropriate to the approved population and workspace limits. Do not copy a sales or collections retry preset into a reminder or feedback task without checking what it does.

Read the saved draft with `get_campaign` and verify the audience, agent, schedule, windows, attempts and stop conditions. Launch only under authorization for that concrete plan, using `launch_campaign` once and saving the returned ID/state. Reconcile an uncertain response with `get_campaign` before another action.

Use `pause_campaign`, `resume_campaign` and `cancel_campaign` only for the selected campaign and requested action. Inspect resulting state: cancellation or pausing may not end an already connected call. Use the shared call workflow's documented live hangup path if stopping an active call is authorized.

## Audience changes and waves

Save a draft only when requested. Follow the shared launch checks against the saved configuration. Treat enrollment in any non-draft campaign (including paused), releasing a wave, resuming, or making a test call as potential paid outreach, never as draft edits. Verify current state, enrollment rules and approval for that precise audience and effect first. Use a separate unlaunched draft and list for proposed changes, never modify a live audience to preview them.

Where supported, use `list_campaign_waves` and `preview_campaign_wave` to show the proposed action and count. Recheck before `apply_campaign_wave`; stop for new approval on drift. Bind the exact confirmed preview action, size and token to one unique request ID. Reconcile an uncertain response with the existing campaign, wave and contact records. Do not queue another batch on uncertainty.

## Observe and report

Identify the requested runs and waves first. Both `get_campaign_results` (last call per contact) and `list_campaign_contacts` (audience status) cover only the latest run. Page through them and use `list_campaign_contact_attempts` with campaign contact IDs for retry and callback history. Check `list_campaign_waves` for manual wave history. For earlier or cumulative results, reconcile verified run and call records without double counting. If history is missing or truncated, label the partial scope, leave the total unknown and never use it to release another wave.

Report distinct contacts, attempts, confirmed outcomes and unresolved reviews separately. Job completion, answered calls, confirmed appointments and completed surveys are separate counts. A review request alone cannot launch, resolve or reschedule work.

Follow the [shared opt-out rules](phone-tasks.md#opt-outs) for the selected campaign. Stop affected future attempts and verify the persisted restriction or report the enforcement blocker before further outreach.

Calendar changes, CRM records and exported survey answers require their actual destination integration. Save or send them only as authorized, and verify the external response. Report a follow-up request separately when no write was made.
