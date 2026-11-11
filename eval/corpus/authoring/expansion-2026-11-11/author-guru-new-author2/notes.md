# Second-author slice: guru_new, author2 (ticket #12)

100 slots of `draw/briefs/guru_new.jsonl` with `"author": "author2"`, 20 W-GURU documents, 5 slots each.
The documents were read read-only from the ticket worktree, `/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru/`.
The procedure is the same as the guru_existing batch (`../author-guru-existing-author2/notes.md`), with no changes:

- the same model, `qwen/qwen3-235b-a22b-2507` (USD 0.14 / 0.80 per M input / output tokens; instruct-only, no reasoning mode);
- the same `prompt.txt` (byte-identical) and the same per-slot opening hint and brand rule;
- temperature 0.7, top_p 0.95, max_tokens 400;
- the same routing, `{"data_collection": "deny", "sort": "price"}`. All 104 calls were served by DeepInfra.

Claude wrote the equivalence sets. The model's query text is unedited apart from stripping surrounding whitespace.

## Spend

- Dry run: 5 slots, USD 0.000472, projecting about USD 0.0094 for 100, so the run continued.
- This batch: 104 calls, USD 0.00919461 (sum of usage.cost in `costs.tsv`).
- Both batches together: USD 0.01902. The USD 1.50 cap was checked against this cumulative sum before every slot (`spent_cumulative`).
- Balance (remaining credit): before USD 7.926114, after USD 7.685009 (`balance.json`). The balance fell by USD 0.241, much more than
  this batch's USD 0.0092. Other jobs were using the same OpenRouter key at the same time; the balance also fell by about USD 0.032
  between the two batches. `costs.tsv` is the measure of this slice's spend.

## Retries

- 4 slots failed the first attempt with the same fault as in the first batch: valid JSON, but the `"query"` key garbled to `"游戏副本"`.
  - guru-72-08 and guru-89-09: the retry was valid and was used.
  - guru-83-08 and guru-84-08: both attempts had the garbled key. I made no third call. The query is the string under the garbled key
    in the second reply, unedited (the same `assemble` fallback as the first batch). **Review these two slots.**
    guru-84-08's text is "additional plan for a sub account" (see below).
- Every other reply was strict JSON.

## Counts

- llm/op 39, human/op 34, human/field 11, llm/field 8, human/two-op 5, llm/two-op 3 (50 human, 50 llm). Every human slot has a persona.
- All queries are 6 to 45 words. None opens with "How do I", "How can I" or "How to".

## Rule breaks noticed (kept as written)

- Opener variety: "Any way to" opens 11 of 100 queries, above the 10 percent limit. "I need to" opens 9.
- guru-84-08: "additional plan for a sub account" is a 6-word fragment with no verb. It does not say update (the gold PUT) rather than
  subscribe (`POST /accounts/{accountId}/plans/addons`), and as written the POST fits at least as well. It is also a misnamed-key fallback.
- The gold is not the best answer, or the query does not single it out:
  - guru-83-05 asks for "just the vulnerability data" of an image. The better answer is `GET /images/{imageDigest}/vuln/{vtype}`,
    not the gold `get_image_metadata_by_type`.
  - guru-86-10 (field `expiration`) asks whether data expires. Nothing in it points to a batch create in a group feed.
  - guru-74-04: "clear all my sessions" fits the gold, but `DELETE /users/{userId}/sessions` (server-side, per user) is close. It is not
    added as an equivalent (see below).
  - guru-79-07 asks for points-per-game leaders "in the 2022 regular season and playoffs". The gold is `/homepageleaders`, which is
    plausible, but `/leagueleaders` and similar endpoints compete. Not checked in depth.
- Human style using the spec's vocabulary: guru-72-02 ("signature method"), guru-75-06 ("service credentials"), guru-78-02 ("pool",
  "Mandrill"), guru-78-07 ("IP warmup"), guru-79-09 ("draft combines", "spot shooting"), guru-80-01 ("billing group by its ID"),
  guru-80-04 ("credential connection", "webhook URLs", "SIP"), guru-80-07 ("SIM card orders"), guru-81-05 ("webhook"), guru-81-08 ("payor ID"),
  guru-83-03 ("archive rules"), guru-84-05 ("call log"), guru-85-05 ("file ID"), guru-86-08 ("request URL"), guru-88-03 ("SNMP user settings"),
  guru-88-07 ("DHCP settings", "agent"), guru-89-06 ("Reverb shop's public storefront"), guru-90-08 ("site", "contact name").
- Noun-phrase fragments from the "start with the thing" hint: guru-71-09, guru-75-01, guru-76-09, guru-78-02, guru-79-10, guru-81-07,
  guru-83-01, guru-84-08, guru-87-09, guru-89-06.
- llm style naming a literal parameter: guru-80-09 (`filter[comment_record_type]`) and guru-90-06 (`parent_id__n`). These are field slots,
  where naming the field is natural.
- Near-copies of the summary: guru-82-04 ("Get the dictionary meaning of a word" ≈ "Fetch the dictionary meaning of a word") and
  guru-90-05 ("Delete the virtual chassis with the given ID").

## Equivalence sets (written by Claude, not the model)

Every slot has a `gold_equiv.jsonl` line. 6 slots have equivalents, 7 in all (`reasons.jsonl`):
- guru-77-05: `PATCH /authentication/authkey` for the deprecated `PATCH /authkey`. Same operation, current path (b).
- guru-77-08: `POST /authentication/appkey` for the deprecated `POST /appkey`. Same operation, with supportsYubikey in the same role (b).
- guru-81-07: v3 for v4 `GET .../payors/{payorId}/invitationStatus`. A deprecated versioned alias with the same filters (b).
- guru-81-08: `GET /v3/paymentaudit/payouts` for v4. Deprecated alias, with payorId in the same role (b).
- guru-81-10: v3 resend-invite and v3 batch-status for the two v4 gold operations (b).
- guru-86-10: `POST /{username}/feeds/{feed_key}/data/batch` for the group-scoped batch create. Same feed data and schemas, and the query
  names no group (a).

Considered and rejected:
- XTRF Classic vs Smart (`/jobs/...` vs `/v2/jobs/...`, `/quotes/...` vs `/v2/quotes/...`; guru-85-07, guru-85-09). The tags mark these
  as different job and quote kinds (Classic vs Smart) with different request schemas, so they are not versioned aliases.
- guru-85-05: `/v2/quotes/files/{fileId}`, which serves quote files, not project files.
- guru-82-04: the word path without `{provider}`, because the query names a provider.
- guru-82-07: the shorter `/transform/list/tool/...` paths, because the query names the source and target languages.
- guru-84-02: `/report/operationlogs`, the account-wide report, because the query names the phone system.
- guru-84-01: `/users/{userId}`, a different resource from the phone user profile.
- guru-74-04: `DELETE /users/{userId}/sessions`. This is the server or admin path that needs a user id and an API key, not the
  signed-in user's own sessions. Doubtful, so excluded.
- guru-71-05 and guru-71-08: the POST `evidence` and `evidence/filter` variants. These are batch forms, and their free-form JSON body
  does not declare the asked field (clarification 3, field condition).
- guru-87-05: `readPublicDocument`, which reads public documents, a different resource.
- guru-90-08: PATCH for PUT (clarification 2).
- guru-73-04: list vs get for a field query (clarification 7).
- guru-80-06: `/phone_numbers`, a superset, and the query names the messaging profile.
- guru-86-04: DELETE activities, a different action.

## Files

- Same set as the first batch: `queries.jsonl`, `query_meta.jsonl` (author = `qwen/qwen3-235b-a22b-2507`), `gold_equiv.jsonl`,
  `reasons.jsonl`, `prompt.txt`, `costs.tsv`, `balance.json` and `calls.jsonl` (every raw reply, retries included).
- `run.log` is the console log of the run.
- `scripts/author.py` points at guru_new and the worktree documents, and caps cumulative spend.
- `scripts/oplist.py`, `scripts/review.py` and `scripts/candidates.py` (a finder for possible equivalents) support the manual pass.
  `scripts/equiv.py` holds the equivalence decisions.
