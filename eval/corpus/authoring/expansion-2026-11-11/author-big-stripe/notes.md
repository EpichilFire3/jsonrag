# Notes: big_stripe (w-big, stripe_spec3.json), ticket #12

100 slots, author "claude" throughout. Briefs were not changed.

- Styles and kinds: llm 50 (op 37, field 8, two-op 5), human 50 (op 33, field 12, two-op 5).
- Openers: no three-word opener is used more than twice ("i want to" and "i need to" twice each).
- Brand name in 2 of 100 queries (025, 052). A literal path appears in 1 of 50 llm queries (079). No operationId is named.
- Scripts are in `scripts/`. All run with `python3 -I`:
  - `ops.py list REGEX | show METHOD PATH | field POINTER` indexes the 612 operations without reading the whole spec.
  - `build.py` holds the authored table and writes the four JSONL files. It asserts that every equivalent exists in the spec.
  - `check.py` checks length, openers, brand mentions and literal paths.

## Equivalence sets

19 slots have equivalents, 23 in total, and every one is type (b): an alias or an alternative path.

| Family | Slots | Equivalent |
|---|---|---|
| `/accounts/{a}/persons` vs `/people` (identical definitions, checked by diff) | 002, 008, 031, 046, 100 | the other alias |
| Customer source paths `bank_accounts` / `cards` / `sources` (identical definitions) | 006, 011 | the other two paths |
| `/linked_accounts` vs `/financial_connections/accounts` | 043, 087 | the other alias |
| Dispute addressed by charge vs by dispute ID | 030, 045, 069 | the other path |
| Refund under a charge vs top-level `/v1/refunds` | 026, 038, 097 | the top-level path (038 also has `POST /charges/{c}/refunds`) |
| Customer-scoped vs top-level tax IDs | 001, 046 | `/v1/tax_ids/{id}` |
| Customer-scoped vs top-level subscriptions | 057, 075, 099 | the other path |

## Flagged slots (judgment calls a reviewer should look at)

- **006, 011**: `/customers/{c}/cards...` is listed as equivalent for a bank-account query. The spec defines it exactly like the gold: same description, body and `payment_source` response. Only the path name says "cards". If the path name should count, drop the cards entries and keep `sources`.
- **038**: The gold `POST /charges/{charge}/refund` is the legacy call and returns the charge. The two equivalents return the refund. I counted the different response as a representation difference the query does not care about.
- **057**: `GET /v1/subscriptions` is counted as equivalent to the customer's active subscriptions. It takes a `customer` filter and leaves out canceled subscriptions by default, so the API does the filtering and the caller gets no superset. This is a reading of clarification 1.
- **012**: `POST /v1/accounts/{account}` (settings.payouts.schedule) can also set weekly payouts. The query also asks to keep "a small cushion", which only balance settings supports (`minimum_balance_by_currency`), so the gold is the best answer. The account update is a different resource and is not listed as equivalent.
- **067, 083**: Older card-source calls (`POST`/`DELETE /customers/{c}/sources/{id}`) could also satisfy these casual queries. They act on a different resource (source rather than PaymentMethod), so they were not added.
- **064**: `GET /v1/payment_methods/{pm}` was not added. The query names the customer scope (clarification 1), and the spec itself sends customer payment methods to the customer-scoped call.
- **052, 079**: `payment_method_domains` is a different resource from the Apple Pay domain, so it was not added. 079 is the one llm query that pastes a literal path.
- **037, 049**: These are field slots on path parameters (`authorization`, `id`) that have empty descriptions. The queries ask which ID goes in the URL. Only the path and parameter names answer that, so answerability is weak.
- **022, 023, 032, 035, 045, 047, 050, 072, 095**: These are field slots on fields in the response of an action. Other calls that return the same schema perform different actions and were not added. The exception is 045, whose dispute-ID alias performs the same action.
