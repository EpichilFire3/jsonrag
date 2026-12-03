# Postman transfer screen (requirements 29 and 33)

Measured 2026-12-04 on this machine, with the local embedder (BAAI/bge-base-en-v1.5), so no embedding left the machine and
nothing was spent. The 200 queries of w-pm, each ranked over its own collection of the 20, scored on recall@10: the share of a
query's gold requests among the top 10 units of `retrieve`. The files beside this one hold query ids and numbers only; no
collection text is committed (the Twitter collection's text never leaves the machine).

Harness: `eval/src/jsonrag_eval/postman_transfer.py`. Command, run once through `epf3-slot --slots 1`:

    uv run --frozen python -m jsonrag_eval.postman_transfer --corpus <checkout>/eval/corpus/data \
        --metaschema <probes>/probe/meta/postman.json --cache <local cache dir> --output <results dir>

(all six arms, which the command runs in the order reference, derived, derived-short-64, derived-short-128,
derived-breadcrumb, derived-short-32.) The reference is the hand-written mapping
`eval/corpus/annotations/w-pm/hand_mapping.json`. The derived mapping is what `jsonrag.derive` writes from the 18 collections
the metaschema accepts as written ([`postman-derived.mapping.json`](postman-derived.mapping.json)), scored as written. The
two collections the metaschema refuses as written (Teamcenter, decodable) give no sample and are built, in every arm, with
the fixes their refusal proposes. The first run of the screen scored every query 0.0 on both arms: a harness fault (the
result's pointer was cut at a `#` it does not hold), found before any figure was read as a result, fixed in commit 829383c,
and its rows were discarded. Every number below is from the corrected harness.

## Rules fixed before any arm ran

Written in the module docstring before the first arm: derived passes against the reference when its recall@10 is not more
than 3 points below; a finding that "X does not help" held when X is not more than 3 points above; a view number moves only
when another number is at least 3 points above the derived one (the margin of P1's "inert"). The 95% interval is a paired
bootstrap over queries (10,000 resamples, seed 20261204), reported beside each difference; the verdict uses the point
difference.

## Numbers (recall@10, 200 queries)

| arm | hybrid | dense |
| --- | --- | --- |
| reference (hand-written mapping) | 0.9175 | 0.9275 |
| derived, as written (three views) | 0.9125 | 0.9175 |
| derived, short view at 64 tokens | 0.9025 | 0.8850 |
| derived, short view at 128 tokens | 0.9025 | 0.8825 |
| derived, short view at 32 tokens | 0.8950 | 0.8800 |
| derived, with a breadcrumb | 0.9375 | 0.9275 |

Differences, with intervals, in [`postman-transfer-comparisons.tsv`](postman-transfer-comparisons.tsv); per collection in
[`postman-transfer-per-collection.tsv`](postman-transfer-per-collection.tsv); per query in
[`postman-transfer-per-query.tsv`](postman-transfer-per-query.tsv).

## Verdicts

- Requirement 29: PASS. Derived as written 0.9125 against the reference 0.9175 on hybrid: -0.50 points (95% interval -3.00
  to +1.50), within the 3-point margin. On dense: 0.9175 against 0.9275, -1.00 point. The lower end of the interval reaches
  the margin on hybrid (-3.00), so the pass is not clear of it by the interval, only by the point difference the rule fixed.
- Requirement 33, hybrid against dense (F3, "hybrid does not beat dense"): HELD on both mappings. Derived: hybrid -0.50
  points (interval -2.50 to +1.00); reference: hybrid -1.00 point (interval -3.00 to +1.00). Hybrid is not above dense.
- Requirement 33, breadcrumb against none (F4, "a breadcrumb does not help"): HELD by the rule, with a note. On dense the
  breadcrumb is +1.00 point (interval -2.00 to +4.00); on hybrid +2.50 points (interval -0.50 to +5.50). Both are under the
  3-point margin, but the hybrid interval reaches above it, so a gain of more than 3 points is not excluded.
- Requirement 33, the views (requirement 6): the short view alone, at 64, 128 and 32 tokens against the three views the
  derive command writes for Postman, hybrid: -1.00, -1.00, -1.75 points (intervals -4.25 to +2.25, -4.25 to +2.25, -5.25 to
  +1.75). No short-view number is above the three views, let alone by 3 points: STAYS. Dense ranks them lower still
  (0.8850, 0.8825, 0.8800 against 0.9175).

Per collection (hybrid): the short view at 64 tokens is below the three views on 5 collections (Adyen ManagementService 0.80
against 1.00, Stripe 0.85 against 1.00, thomasdarimont acme 0.70 against 0.80, Twitter 0.70 against 0.80, SAP
Sales-and-Commerce 0.70 against 0.80) and above it on 4 (oracle 0.80 against 0.60, Teamcenter 1.00 against 0.90, Binance
Wallet 0.80 against 0.70, SAP Master-Data 0.90 against 0.85). Gains and losses are spread over collections of 10 queries each
and net to -1 point; no collection points to a number to move.

## Decision on the view numbers

No view number changes. `src/jsonrag/derive.py` is not touched, so the derive command's picks on the seven tuned formats are
what they were at its base; the three view texts, the 20-word threshold and the short-view cap stay as written. The screen
patched derive's constants in its own process only.

## Hand check of the harness

Before these numbers were recorded, 20 queries (the whole of smartgic and of thomasdarimont acme) were re-scored by hand
against the corrected harness from the screen's mapping and its embedding cache (no unit text re-embedded: the cache held
the same 124 files before and after), each ranking, derived arm: 40 scorings, each equal to the stored row to 1e-9
([`postman-transfer-handcheck.jsonl`](postman-transfer-handcheck.jsonl): gold pointer, the top 10 pointers, the hit, the
recall, the stored row). Examples: pm-18-01 gold `/item/0/item/1` is rank 1 of 10, recall 1.0; pm-18-03 gold `/item/3/item/0`
is rank 8, recall 1.0; pm-18-07 has two gold requests, both in the top 10, recall 1.0; pm-02-05 gold `/item/0/item/4/item/1`
is not in the top 10, recall 0.0, and pm-02-07 gold `/item/0/item/4/item/0` is not either (real misses, not harness
faults). The gold pointer of pm-02-05 was also resolved by hand from the annotation's key
(`Standards/OA2~1OIDC Util/OIDC Introspect`) in the raw collection: it is item 1 of folder 4 of folder 0, a request.
