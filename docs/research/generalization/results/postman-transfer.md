# Postman transfer screen

Codes: Requirement n is an item of the generalization spec, a working file outside the repository. F3 and F4 are entries of [FINDINGS.md](../../../FINDINGS.md). W-PM is the corpus's set of 20 Postman collections (Workload in the [glossary](../../../CONTEXT.md)). The [transfer report](../transfer-report.md) reads this screen.

Measured 2026-12-04 with the local embedder (BAAI/bge-base-en-v1.5): nothing left the machine and nothing was spent. The 200 queries of W-PM are each ranked over their own collection and scored on recall@10, the share of a query's gold requests among the top 10 units of `retrieve`. The files beside this one hold query ids and numbers only: the Twitter collection's text never leaves the machine.

Harness: `eval/src/jsonrag_eval/postman_transfer.py`. The command ran once through `epf3-slot --slots 1` (the author's run lock; leave it out elsewhere):

    uv run --frozen python -m jsonrag_eval.postman_transfer --corpus <checkout>/eval/corpus/data \
        --metaschema <probes>/probe/meta/postman.json --cache <local cache dir> --output <results dir>

It runs six arms in this order: reference, derived, derived-short-64, derived-short-128, derived-breadcrumb, derived-short-32. The reference is the hand-written mapping `eval/corpus/annotations/w-pm/hand_mapping.json`. The derived mapping is what `jsonrag.derive` writes from the 18 collections the metaschema accepts ([`postman-derived.mapping.json`](postman-derived.mapping.json)), scored as written. The other two collections (Teamcenter, decodable) give no sample, and every arm builds them with the fixes their refusal proposes.

A first run scored every query 0.0 on both arms: the result's pointer was cut at a `#` it does not hold. The fault was found before any figure was read as a result and fixed in commit 829383c, and the rows were discarded. Every number below is from the corrected harness.

## Rules fixed before any arm ran

The module docstring held these rules before the first arm:

- The derived mapping passes when its recall@10 is not more than 3 points below the reference.
- "X does not help" holds when X is not more than 3 points above.
- A view number moves only when another number is at least 3 points above the derived one (the margin of P1's "inert").

The 95% interval is a paired bootstrap over queries (10,000 resamples, seed 20261204); the verdict uses the point difference.

## Numbers (recall@10, 200 queries)

| arm | hybrid | dense |
| --- | --- | --- |
| reference (hand-written mapping) | 0.9175 | 0.9275 |
| derived, as written (three views) | 0.9125 | 0.9175 |
| derived, short view at 64 tokens | 0.9025 | 0.8850 |
| derived, short view at 128 tokens | 0.9025 | 0.8825 |
| derived, short view at 32 tokens | 0.8950 | 0.8800 |
| derived, with a breadcrumb | 0.9375 | 0.9275 |

Differences with intervals are in [`postman-transfer-comparisons.tsv`](postman-transfer-comparisons.tsv), per collection in [`postman-transfer-per-collection.tsv`](postman-transfer-per-collection.tsv) and per query in [`postman-transfer-per-query.tsv`](postman-transfer-per-query.tsv).

## Verdicts

- Requirement 29, derived against reference: PASS. On hybrid the difference is -0.50 points (95% interval -3.00 to +1.50), within the 3-point margin; on dense it is -1.00 point. The interval's lower end reaches the margin (-3.00), so the pass rests on the point difference the rule fixed.
- Requirement 33, hybrid against dense (F3, "hybrid does not beat dense"): HELD on both mappings. Derived: hybrid -0.50 points (interval -2.50 to +1.00). Reference: hybrid -1.00 point (interval -3.00 to +1.00). Hybrid is not above dense.
- Requirement 33, breadcrumb against none (F4, "a breadcrumb does not help"): HELD by the rule, with a note. On dense the breadcrumb is +1.00 point (interval -2.00 to +4.00) and on hybrid +2.50 points (interval -0.50 to +5.50). Both are under the margin, but the hybrid interval reaches above it, so a gain of more than 3 points is not excluded. The transfer report calls the result inconclusive.
- Requirement 33, the views (requirement 6): the short view alone, at 64, 128 and 32 tokens, against the three views the derive command writes for Postman, on hybrid: -1.00, -1.00 and -1.75 points (intervals -4.25 to +2.25, -4.25 to +2.25 and -5.25 to +1.75). None is above the three views: STAYS. Dense ranks the short views lower still (0.8850, 0.8825 and 0.8800 against 0.9175).

Per collection on hybrid, the short view at 64 tokens is below the three views on 5 collections: Adyen ManagementService 0.80 against 1.00, Stripe 0.85 against 1.00, thomasdarimont acme 0.70 against 0.80, Twitter 0.70 against 0.80 and SAP Sales-and-Commerce 0.70 against 0.80. It is above on 4: oracle 0.80 against 0.60, Teamcenter 1.00 against 0.90, Binance Wallet 0.80 against 0.70 and SAP Master-Data 0.90 against 0.85. Each collection has 10 queries. The gains and losses net to -1 point, and no collection points to a number to move.

## Decision on the view numbers

No view number changes. `src/jsonrag/derive.py` is untouched, so the derive command's picks on the seven tuned formats are what they were. The three view texts, the 20-word threshold and the short-view cap stay. The screen patched derive's constants in its own process only.

## Hand check of the harness

Before the numbers were recorded, 20 queries (all of smartgic and of thomasdarimont acme) were re-scored by hand from the screen's mapping and its embedding cache, which held the same 124 files before and after, so no unit text was embedded again. Each of the 40 scorings (derived arm, two rankings) equals the stored row to 1e-9. [`postman-transfer-handcheck.jsonl`](postman-transfer-handcheck.jsonl) holds the gold pointer, the top 10 pointers, the hit, the recall and the stored row.

- pm-18-01, gold `/item/0/item/1`: rank 1 of 10, recall 1.0. pm-18-03, gold `/item/3/item/0`: rank 8, recall 1.0. pm-18-07 has two gold requests, both in the top 10: recall 1.0.
- pm-02-05, gold `/item/0/item/4/item/1`, and pm-02-07, gold `/item/0/item/4/item/0`, are not in the top 10: recall 0.0. They are real misses, not harness faults. The gold pointer of pm-02-05 was also resolved by hand from the annotation's key (`Standards/OA2~1OIDC Util/OIDC Introspect`) in the raw collection: item 1 of folder 4 of folder 0, a request.
