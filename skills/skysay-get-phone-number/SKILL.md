---
name: skysay-get-phone-number
description: Find and compare Skysay phone numbers, check requirements or track number requests and activation. Not for choosing an existing caller ID.
---

# Get a phone number

Load [workspace operations](../skysay-phone/references/workspace-operations.md) first. If unavailable, stop. A search or price comparison is not an order.

## Match the actual need

Resolve area or country, number type, call direction, messaging needs and any spending limit. If the user is flexible, compare eligible markets using `get_coverage`; never infer a destination from language, timezone or the first result. Distinguish the country of the number from where the user wants to call. Use `get_number_catalog` for current offerings and `check_number_requirements` for the chosen market and type. Check workspace eligibility. If requirements cannot be met, offer alternatives without silently changing market, type or capabilities.

For exact inventory inspect `list_available_numbers`; when necessary, use `search_available_numbers` with the selected market and type. Neither a catalog row nor a search result reserves a number. Report the scope of comparison and whether more results exist. Compare currency, first charge, recurring rental, usage charges, verification and activation steps separately. Do not rank unknown costs as zero or compare unlike currencies as equivalent.

## Requests and activation

For any purchase or change in price follow the client's [transaction rules](../skysay-phone/references/transactions.md). If missing, stop before ordering. Do not collect documents in chat.

Use `list_number_requests` and `get_number_request` to check a prior request. Track assignment separately. Read `get_number_activation` on an assigned number and report blockers rather than promising service. Routing, sending a message and making a test call are separate actions.
