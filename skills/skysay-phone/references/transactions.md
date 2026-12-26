# Transactions

Use only operations permitted by this client and exposed in the connected workspace. Missing or restricted operations are blockers. Do not work around them through another service.

## Order only the agreed option

Show the project, offer, required capabilities, charges including renewal, and any assignment uncertainty. Exact digits required? A preferred number is not guaranteed. Stop at selection in the secure number picker unless the available tool guarantees the exact choice. Direct documents to the secure workspace.

Only after explicit approval of the concrete purchase, call `request_number` once with the approved live offering and `customer_purchase_confirmed: true`. Keep its ID. Reconcile a timeout with `list_number_requests` and `get_number_request`; never reorder on uncertainty. For a changed-price order awaiting confirmation, show the revised first payment and recurring terms and obtain fresh approval before `confirm_number_request`. Bind the exact approved first charge in minor units to that request; stop on another mismatch. Never cancel and reorder automatically.

## Billing

Browser testing credit does not fund numbers, telephone calls or SMS. If the user requests funding, read the wallet currency, confirm the exact amount and purpose, and use `create_wallet_topup` only where available with permission. Let the user complete secure checkout. Never request payment details in chat. Verify the balance before describing funds as available.
