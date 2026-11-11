# Notes: guru_new, author "claude" slots (ticket #12)

100 slots, 20 documents (5 each), read from /home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru/.
All documents have more than 10 operations, so every slot has an equivalence set (most empty).

Counts: llm 50 (op 38, field 8, two-op 4); human 50 (op 29, field 13, two-op 8).
Openers: no three-word opener appears more than twice ("i'm making a" x2); no two-word opener more than 3 ("when i").
Brand or product names appear in 7 of 100 queries. No llm query pastes an operationId or a full path.

## Equivalents added (9 in 7 slots)

- guru-77-01, guru-77-10: kumpeapps `/appkey` PUT/PATCH are deprecated aliases of `/authentication/appkey` (same
  parameters, description and response schema).
- guru-77-07: POST `/authentication/authkey` gets three equivalents. `POST /authkey` is the deprecated alias. `GET /authentication/authkey`
  and `GET /authkey` are listed because the spec declares the same login operation under GET, with the same summary, description,
  username/password/otp query parameters and response schema. This is a method variant, not a path variant. Drop the two
  GET entries if the reviewer reads (b) strictly as path-only.
- guru-80-10: Telnyx DELETE `/porting_orders/{id}` ("Request cancellation") and POST `/porting_orders/{id}/actions/cancel`
  cancel the same order with the same id and the same ShowPortingOrder response.
- guru-81-01: Velo v2 fundingRequest is deprecated; v3 is the same action. The v3 body also requires `fundingAccountId`.
- guru-81-03: Velo GET `/v3/payees` is deprecated ("Use v4 instead") and has the same payeeCountry filter. The query avoids
  `ofacStatus`, which only v4 has.
- guru-84-04: Zoom GET `/im/users/{userId}/chat/messages` is deprecated (IM API notice). GET `/chat/users/{userId}/messages`
  lists the same user's messages with one contact or channel on a date. The spec does not name it as the replacement.
  It is a judgement call.

## Excluded on purpose (the query names the scope, rule clarification 1)

- guru-74-08 says "currently logged-in user", so `/users/{userId}/sessions` (admin view) is excluded.
- guru-80-05 says "just that one number", so the order-level and sub-order PATCH calls are excluded.
- guru-82-03 says "one specific engine I've chosen", so the provider-less translate route is excluded.
- guru-84-07 names a group, so the account-level and user-level virtual-background deletes are excluded.
- guru-86-01 names a group, so the plain feed data list is excluded.
- guru-88-02 names shared/global storage and guru-88-05 names one agent, so the other scope's store call is excluded.
- guru-71-03 asks for a JSON body with ~200 IDs, so the single-gene GET is excluded (batch vs single).
- guru-85-01 asks to change all extra fields "in a single go", so the v2 per-key update is excluded (it answers only part).
- guru-90-02, guru-90-03, guru-90-09 are worded to match their method: "rewrite everything" for PUT, "change only" for PATCH.
  The other method was not added (rule 2).

## Flagged slots

- guru-71-06 (two-op): the gold pair is GET and POST of the same opentargets evidence filter. The POST is declared as the
  "POST version" of the GET. One natural task rarely needs both. The query is a compound request: a shareable link (GET)
  plus a large batch submission (POST). Neither gold is listed as the other's equivalent.
- guru-89-03: the Reverb summary for `/my/orders/selling/awaiting_shipment` is "Get unpaid seller orders", identical to
  `/my/orders/selling/unpaid`. This looks like a copy-paste error in the spec. The query follows the path ("waiting to be
  shipped"), so retrieval on summaries alone may favour `/unpaid`.
- guru-83-04: the gold (`POST /import/images`) is marked deprecated in favour of `/imports/images`. The new route starts a
  Syft import and does not take the tar.gz archive, so it is not equivalent. The query still asks for the archive upload.
- guru-79-01..06 (NBA) and guru-76-xx (TCGdex): the operations have no summaries or descriptions. Queries rely on the path
  names and parameters, plus response descriptions for TCGdex.
- guru-74-03 / guru-87-01 / guru-87-03: these fields sit in shared response schemas (token, GuidCollection, Guid). Other
  operations return the same schema, but they are different actions, so no equivalents were added.
