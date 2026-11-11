# W-GURU validation (ticket #12): batch 1 and batch 2

Scope: the 500 existing W-GURU queries (`eval/corpus/annotations/w-guru/`, never validated before) and the
200 new queries on existing documents (`author-guru-existing-claude`, `author-guru-existing-author2`),
procedure `../VALIDATION.md`. Existing and new queries are reported separately throughout.

## Model and spend

- Answerability model: `mistralai/mistral-small-2603` (Mistral family; confirmed via GET /api/v1/models on
  2026-11-11; list price USD 0.15/M prompt, 0.60/M completion, 0.015/M cache read). Same model as `../validate-big`.
- temperature 0, `reasoning: {enabled: false}`, max_tokens 400, provider `{"data_collection": "deny", "sort": "price"}`.
  All 700 calls served by Mistral.
- Dry run: 10 queries, USD 0.000193; token-count projection for 700 queries USD 0.05 (cached) to 0.17 (worst case).
- Spend: 700 calls, USD 0.038065 (sum of usage.cost, `costs.tsv`). Cap for this agent: USD 1.50 over both batches.
- Balance (`balance.json`): before USD 7.885035, after batch 1 USD 7.684857. The drop (0.200) exceeds this agent's spend
  because other agents (W-BIG validation) spend on the same key at the same time; `costs.tsv` is this agent's spend.

## Scoring note

The model sometimes filled in path parameters (`/api/classes/wizard/features`), appended a query string, or
copied the whole "METHOD path | operationId | summary" line. `answer.resolve` maps such a pick to the listed
template with the same method (most literal match wins); invented paths and wrong methods stay unmatched.
This cleared 22 flags (68 -> 46). Raw picks are kept in `picks_raw`. In batch 2 the rule was extended: a missing
trailing slash is ignored, and a wrong method on a path that has exactly one listed operation maps to that
operation. Re-scoring batch 1 with the extended rule changed nothing; in batch 2 it cleared 4 flags (40 -> 36).

## 1. Near-duplicates (bge-small-en-v1.5, cosine >= 0.80, same document)

170 pairs (`neardup.jsonl`): 109 existing-existing, 61 involving a new query. bge-small scores topical
neighbours high, so most pairs are different operations on the same resource (useful hard negatives).
Each pair has a mechanical `proposal` (the rule in VALIDATION.md) and my `judgement`.

- Existing-existing (109): flagged for the user's review only; existing queries are never rewritten or dropped.
  21 have the same gold at >= 0.85 (likely the same request), 41 the same gold at lower cosine, 47 a different gold.
- Involving new queries (61), actionable:
  - rewrite guru-65-19 (Claude): template copy of guru-65-05 (0.920) / guru-65-10 (0.886).
    New text: "Download all HealthCare.gov article entries at once for an offline search index." (max cosine 0.735)
  - rewrite guru-35-11 (Claude): same gold as guru-35-02 (0.883). New text: "Change the human-readable name of an
    existing Assured Workload, and make the write conditional so it is rejected if the workload was modified
    after I read it." (max cosine 0.771)
  - drop guru-32-14 (author2): same request and gold as guru-32-04 (0.858).
  - drop guru-29-20 (author2): same request and gold as guru-29-01 (0.823), and a fragment.
  - guru-65-14 vs guru-65-03 (0.869): resolved by the answerability drop of guru-65-14.
  - keep guru-29-17 (author2) despite the same gold as guru-29-03 (0.868): different style.
  - the other 54: different gold, no action.

## 2. Answerability


| group | all | flagged | n | rate |
|---|---|---|---|---|
| existing | all | 28 | 500 | 5.6% |
| new | all | 18 | 200 | 9.0% |

| group | style | flagged | n | rate |
|---|---|---|---|---|
| existing | human | 20 | 250 | 8.0% |
| existing | llm | 8 | 250 | 3.2% |
| new | human | 11 | 100 | 11.0% |
| new | llm | 7 | 100 | 7.0% |

| group | kind | flagged | n | rate |
|---|---|---|---|---|
| existing | field | 10 | 100 | 10.0% |
| existing | op | 14 | 358 | 3.9% |
| existing | two-op | 4 | 42 | 9.5% |
| new | field | 11 | 40 | 27.5% |
| new | op | 6 | 140 | 4.3% |
| new | two-op | 1 | 20 | 5.0% |

| group | author | flagged | n | rate |
|---|---|---|---|---|
| existing | existing | 28 | 500 | 5.6% |
| new | author2 | 10 | 100 | 10.0% |
| new | claude | 8 | 100 | 8.0% |

| group | source | disposition | n |
|---|---|---|---|
| existing | answerability | add-equiv | 1 |
| existing | answerability | keep | 26 |
| existing | answerability | review | 1 |
| new | answerability | drop | 4 |
| new | answerability | keep | 14 |
| new | neardup | drop | 2 |
| new | neardup | rewrite | 2 |


Field queries are the weak spot of the new set (11 of 40 flagged); several are on parameters shared by every
operation of a document (PTV `signature`, healthcare.gov `mediaTypeExtension`). Human style flags more than llm
in both sets, as expected for queries that avoid the spec's words. The 1-operation documents (adyen, sheetlabs)
produce empty replies on 4 existing queries: a model failure, kept.

Dispositions (`dispositions.jsonl`, one line reason each):
- Existing: keep 26, add-equiv 1 (guru-54-06: GET /search, identical `query` parameter, rule c), review 1
  (guru-63-03: "responds at all" fits /liveness as well as /test).
- New, answerability: keep 14, drop 4 (all author2: guru-64-16, guru-65-14, guru-67-20, guru-68-16), rewrite 0.
- New, near-duplicates: rewrite 2 (Claude), drop 2 (author2).

## Second-author queries in spec vocabulary (kept)

The 25 human-style author2 queries listed in `../author-guru-existing-author2/notes.md` as using spec words
(guru-29-11, 29-12, 29-17, 31-14, 32-11, 35-12, 39-15, 40-17, 40-19, 41-18, 42-12, 42-16, 43-11, 44-16, 45-15,
45-20, 64-16, 67-11, 67-19, 68-11, 68-16, 68-19, 69-15, 70-12, 70-20) are a measured author difference and were
not flagged or dropped for it. Two of them are dropped for other reasons: guru-64-16 and guru-68-16 (gold is not
the best answer). guru-29-11 was flagged by the model and kept.

# Batch 2: 200 new queries on the 20 new documents

Sets `author-guru-new-claude` and `author-guru-new-author2`; documents read from the ticket worktree
`/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru/`. Rows carry `"batch": 2` in `answerability.jsonl`,
`neardup.jsonl` and `dispositions.jsonl`; `costs.tsv` and `run_batch2.log` hold the calls.

## Spend

- Same model and settings (`mistralai/mistral-small-2603`), all 200 calls served by Mistral.
- Dry run: 10 queries, USD 0.000608; token-count projection USD 0.03 (cached) to 0.13 (worst case).
- Batch 2: USD 0.027611. Both batches: USD 0.065676 of the USD 1.50 cap.
- Balance: before batch 2 USD 7.684857, after USD 7.657823 (other jobs share the key).

## Near-duplicates (within each new document only)

7 pairs at cosine >= 0.80, all with different gold operations (e.g. guru-88-08 vs guru-88-10: TELNET vs SNMPTCP
trace status, each naming its protocol). No action: these are hard negatives, not duplicates.

## Answerability

| group | all | flagged | n | rate |
|---|---|---|---|---|
| new | all | 36 | 200 | 18.0% |

| group | style | flagged | n | rate |
|---|---|---|---|---|
| new | human | 24 | 100 | 24.0% |
| new | llm | 12 | 100 | 12.0% |

| group | kind | flagged | n | rate |
|---|---|---|---|---|
| new | field | 12 | 40 | 30.0% |
| new | op | 16 | 140 | 11.4% |
| new | two-op | 8 | 20 | 40.0% |

| group | author | flagged | n | rate |
|---|---|---|---|---|
| new | author2 | 17 | 100 | 17.0% |
| new | claude | 19 | 100 | 19.0% |

| group | source | disposition | n |
|---|---|---|---|
| new | answerability | add-equiv | 2 |
| new | answerability | drop | 7 |
| new | answerability | keep | 24 |
| new | answerability | rewrite | 3 |
| new | author-note | keep | 1 |


Two-op (8 of 20) and field queries (12 of 40) flag most. The NBA document has no summaries or descriptions,
and 4 of its 10 queries flag.

Dispositions:
- keep 24, add-equiv 2, rewrite 3 (all Claude), drop 7 (all author2). No near-duplicate actions.
- add-equiv: guru-78-01 second gold + `POST /senders/list.json` (same `senders` schema, alternative path, b);
  guru-83-01 + `GET /health` (same liveness check, empty body instead of a version string, c; a judgement call).
- rewrite (new text in `dispositions.jsonl`, max same-document cosine <= 0.74): guru-80-05 (the paperwork wording
  also fits creating a number-order document), guru-85-01 ('job' reads as a task; the gold is the project),
  guru-87-02 ('register as a new member' reads as user registration; the gold is create organization).
- drop: guru-73-04 (5-word fragment, no action), guru-79-05 (/homepageleaders takes the same parameters as the gold
  /leaderstiles), guru-79-07 (points per game is /leagueleaders), guru-79-08 ('player combinations' are lineups),
  guru-83-05 (vuln/{vtype} is the better answer), guru-84-08 (fragment from a misnamed key, POST fits as well),
  guru-86-10 (nothing points to a group batch create).

Slots the coordinator asked about:
- guru-83-08 (text from a misnamed key): it reads as a complete query and the model found the gold. Kept
  (`source: author-note`).
- guru-84-08 (misnamed key, 6-word fragment): dropped.
- guru-83-05 (gold may not be the best answer): confirmed, dropped.

The 18 human-style author2 queries that the author2 notes list as using spec words were kept; none was flagged
or dropped for that reason. guru-80-07 and guru-89-06 were flagged by the model and kept.

## Files

`neardup.jsonl`, `answerability.jsonl`, `dispositions.jsonl`, `costs.tsv`, `balance.json`, `run.log`, `ops/`
(operation lists sent to the model), `scripts/`:
- `oplist.py [sets]` (run with `.experiment/P0-llm-screen/.venv/bin/python`, needs ruamel.yaml), `check_gold.py`,
- `neardup.py [sets]` and `check_rewrite.py` (`uv run --with fastembed --with numpy python -I ...`),
- `answer.py --model ID --sets ...`, `rescore.py`, `review.py`, `balance.py`, `report_stats.py`,
- `dispositions_batch1.py` (the manual judgements as data).
- `dispositions_batch2.py`; `report_stats.py [batch]` prints the tables for one batch.
Batch 2 ran as: `oplist.py author-guru-new-claude author-guru-new-author2`; `neardup.py --batch 2 <sets>` (appends);
`answer.py --sets <sets> --batch 2` (the cap is checked against the cumulative `costs.tsv`); `dispositions_batch2.py`.
