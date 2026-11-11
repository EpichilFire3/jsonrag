# Second-author slice: guru_existing, author2 (ticket #12)

100 slots of `draw/briefs/guru_existing.jsonl` with `"author": "author2"`, 20 W-GURU documents, 5 slots each.
The query text and personas were written by an open-weights model of another family. Claude wrote the prompt,
ran the calls, and wrote the equivalence sets. No W-REST, Spotify, TMDB or Twitter content was used.

## Model and settings

- Model: `qwen/qwen3-235b-a22b-2507` (Qwen3 235B A22B Instruct 2507, open weights `Qwen/Qwen3-235B-A22B-Instruct-2507`).
  Confirmed via GET /api/v1/models on 2026-11-11. List price USD 0.14 per M prompt tokens, USD 0.80 per M completion tokens.
- Instruct-only model with no reasoning mode (`reasoning` is not among its supported parameters), so reasoning was off.
- temperature 0.7, top_p 0.95, max_tokens 400. No seed. No response_format, so the JSON-only request rests on the prompt.
- Provider routing on every request: `{"data_collection": "deny", "sort": "price"}`. All 103 calls were served by DeepInfra (fp8).
- Prompt: `prompt.txt`, a single template. Per-slot fields are filled by `scripts/author.py build_prompt`.
  Two per-slot fields come from the slot index, not from the brief:
  - an opening hint cycling through 8 opener types, so that independent calls still vary openers;
  - a brand rule: the brand is allowed on even indices and forbidden on odd ones, to keep brand mentions under half.

## Spend

- Dry run: 5 slots, USD 0.000463, projecting about USD 0.0093 for 100. That is under the USD 1.00 gate, so the run continued.
- Total: 103 calls, USD 0.00982653 (sum of usage.cost in `costs.tsv`). The balance delta matches to the cent.
- Balance (remaining = total_credits - total_usage): before USD 7.968344, after USD 7.958518 (`balance.json`).

## Retries and parsing

- 3 slots failed the first attempt. In each one the reply was valid JSON with the `"query"` key replaced by the
  garbled key `"游戏副本"`. Each was retried once with the same prompt. All attempts are in `calls.jsonl`.
  - guru-66-12 and guru-69-16: the retry was valid and was used.
  - guru-31-19: both attempts had the garbled key. No third call was made. The query is the string under the
    garbled key in the second reply, unedited (`assemble` fallback: valid JSON whose only non-persona value is a
    string). The text is the model's own. Only the key name was wrong. **Review this slot.**
- Every other reply was strict JSON. Nothing needed code-fence stripping or quote stripping.
- The query text is exactly as returned, minus surrounding whitespace. No other edits.

## Counts

- human/op 36, llm/op 27, llm/field 14, llm/two-op 11, human/field 9, human/two-op 3 (48 human, 52 llm).
- Every human slot has a persona. Personas for llm-style slots are null in `query_meta.jsonl`; the model returned null for all of them anyway.
- All queries are 6 to 45 words. No query opens with "How do I", "How can I" or "How to". The most common 3-word
  opener is "I want to" (8 of 100), under the 10 percent limit.
- Brand or product name: about 38 of 100 queries mention one, under half. This is a rough substring count.

## Rule breaks noticed (kept as written, per the slice's rules; for the validation step)

Human style drifting into the spec's vocabulary is the most common break. These human-style queries use the
API's own resource names, product names or field names:
- guru-29-11 ("task run", "Azure Container Registry", "task run name"), guru-29-12 ("run"), guru-29-17 ("run", "container registry", "queued")
- guru-31-14 ("quotas", "virtual machine families"), guru-32-11 ("Update the SignalR service", "resource ID")
- guru-35-12 ("operations"), guru-39-15 ("radius settings"), guru-40-17 ("peering authorizations", "VPC"), guru-40-19 ("game sessions", "fleet")
- guru-41-18 ("Google Cloud Messaging channel", "Amazon Pinpoint"), guru-42-12 ("Redshift Serverless workgroups"), guru-42-16 ("VPC endpoint")
- guru-43-11 ("geo-match rule"), guru-44-16 ("insight events", "X-Ray insight", "group", "traces"), guru-45-15 ("verification code")
- guru-45-20 (names the "If-Match header" and "ETag"), guru-64-16 (names the "signature parameter" and "PTV Timetable API")
- guru-67-11 ("pay run ... using its ID"), guru-67-19 ("leave application"), guru-68-11 ("DAG warnings"), guru-68-16 ("conf")
- guru-68-19 ("DAG", "Airflow"), guru-69-15 ("subclass"), guru-70-12 ("spot ... ID"), guru-70-20 ("spot identifiers")

The gold is not clearly the best answer, or the query does not single it out:
- guru-64-16 (field `signature`): every PTV operation has the same `signature` parameter, and nothing in the query points to the disruption-modes operation.
- guru-65-14 (field `mediaTypeExtension`): every healthcare.gov operation has this parameter, and the query says "fetching pages", not states.
- guru-65-18: "Get pages content ... using the media type extension parameter" fits all 16 operations. It nearly copies the shared summary "Returns pages content".
- guru-65-13: the gold is the Spanish page `/es/{pageName}`, but the query does not mention Spanish. `/{pageName}` (English) answers it at least as well. By clarification 6 it is still not added as an equivalent.
- guru-68-16 (field `conf` on `set_dag_run_note`): the query asks why conf cannot be changed after a run starts and how to set it. The field's description answers that, but the operation a reader would reach for is post_dag_run, not setNote.
- guru-29-17: "trigger a new run ... based on a schedule". Registries_ScheduleRun queues a run now, not on a time schedule, so the query partly misreads the operation. The gold is still the closest operation.
- guru-67-20: a fragment with no verb ("a payroll employee in Xero Payroll AU, including personal details ..."). It does not say create rather than get.

Fragments and odd openers: the opening hint "start with the thing or object" often produced noun-phrase fragments.
These are guru-29-20, guru-32-15, guru-36-12, guru-39-15, guru-41-13, guru-42-19, guru-44-16, guru-63-11,
guru-64-16, guru-66-13, guru-67-20 and guru-69-15.

Near-copies of the summary or description: guru-32-19 ("list of all available API operations for the
Microsoft.SignalRService provider"), guru-69-14 ("proficiencies available for a specific race") and guru-65-18 (above).

llm style naming an operationId: guru-42-19 ("the ListNamespaces operation's maxResults"). This is 1 of 52 llm
queries, within the allowed rate.

## Equivalence sets (written by Claude, not the model)

Every slot has a `gold_equiv.jsonl` line. 2 of 100 slots have an equivalent, one each (`reasons.jsonl`):
- guru-31-13: Workspaces_ListBySubscription for Workspaces_ListByResourceGroup. This is a scope variant (a) with the same
  WorkspaceListResult, so the field `value` has the same role, and the query names no scope.
- guru-66-19 (second gold op): `GET /resources/{account}` (showResourcesForAccount) for `GET /resources`. This is the same
  per-account resource list under an alternative path (b). The query says "in the account" and names no kind.

Considered and rejected, among others:
- guru-32-15: ListBySubscription, because the query names "a specific resource group".
- guru-32-11: SignalR_CreateOrUpdate, because PUT is not PATCH (clarification 2).
- guru-64-13: GetForStopAndRoute, which is narrower.
- guru-64-17: GetAllDisruptions, which is a superset and the query names the stop. ByRouteAndStop is narrower.
- guru-65-11, guru-65-13 and guru-65-15: `/{pageName}`, `/es/{stateName}` and `/es/{pageName}`. They return a different
  schema (page vs statePage) or are a localised page (clarifications 4 and 6).
- guru-68-19 and guru-68-20: the batch and per-run task-instance and DAG-run lists (clarification 3, or they answer only part of the query).
- guru-69-11: `/api/classes/{index}/levels`, because list vs get stays different for field queries (clarification 7).
- guru-69-19: `/api/{endpoint}`, which is a list, not a get by index.
- guru-66-19: showResourcesForKind, which narrows to one kind.
- guru-40-19: DescribeGameSessions, which has no sort and answers only part of the query.
- guru-44-17: GetServiceGraph, which works by time range, not by trace IDs.
- AWS JSON-protocol documents (ds, gamelift, pinpoint, redshift-serverless, waf-regional, xray): one operation per action, so no equivalents.

## Files

- `queries.jsonl`, `query_meta.jsonl` (author = `qwen/qwen3-235b-a22b-2507`), `gold_equiv.jsonl`, `reasons.jsonl`, `prompt.txt`, `costs.tsv`, `balance.json`.
- `calls.jsonl`: every call's raw reply, parse result, usage and resolved provider, retries included. The key is not in it.
- `scripts/author.py`: check, run, balance_after and assemble. Run it with `.experiment/P0-llm-screen/.venv/bin/python`, which has httpx and ruamel.yaml.
- `scripts/oplist.py`: prints the operation lists. `scripts/review.py`: prints the queries beside their slots. `scripts/equiv.py`: writes the equivalence files.
