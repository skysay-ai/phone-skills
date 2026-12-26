---
name: skysay-outbound-campaigns
description: Plan, create, launch or review a Skysay outbound calling campaign, including audience selection, batches and retries. For dedicated appointment reminders or surveys use the matching specialty.
---

# Outbound calling campaigns

Load the [campaign workflow](../skysay-phone/references/campaigns.md) and its prerequisites. If missing, stop. Use the [reminder](../skysay-appointment-reminders/SKILL.md) or [survey](../skysay-feedback-survey/SKILL.md) workflow for those objectives.

## Plan before changing the audience

Clarify whether the user wants a proposal, a saved draft, an audience change, launch, or a progress report. A proposal is read-only. Confirm the goal, permitted contact source and eligible audience. Reconcile opt-outs, invalid destinations, duplicates, earlier attempts, unresolved callbacks and existing campaigns. A CRM entry alone does not establish permission to contact someone.

Read eligible agent languages, phone coverage and caller rules for the destinations. Split incompatible groups or report the gap. Show included and excluded counts with reasons, local windows, retry and stop rules, limits and estimated charges with unknowns. Do not promise a hard budget unless enforced.

## Execute and measure

Save a draft only when requested. Follow the shared launch checks against the saved configuration. Treat enrollment in any non-draft campaign (including paused), releasing a wave, resuming, or making a test call as potential paid outreach, never as draft edits. Verify current state, enrollment rules and approval for that precise audience and effect first. Use a separate unlaunched draft and list for proposed changes, never modify a live audience to preview them.

Where supported, use `list_campaign_waves` and `preview_campaign_wave` to show the proposed action and count. Recheck before `apply_campaign_wave`; stop for new approval on drift. Bind the exact confirmed preview action, size and token to one unique request ID. Reconcile an uncertain response with the existing campaign, wave and contact records. Do not queue another batch on uncertainty.

For reporting, page through `get_campaign_results` for the relevant run and `list_campaign_contacts` for audience status. Use `list_campaign_contact_attempts` with campaign contact IDs for retry and callback history. Report distinct contacts, attempts, confirmed outcomes and unresolved reviews separately. State missing evidence or truncated pages. A review request alone cannot launch, resolve or reschedule work.
