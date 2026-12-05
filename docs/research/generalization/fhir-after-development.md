# FHIR results after development

Written 2026-12-06, at the end of ticket #165 (FHIR-09), the last ticket of the FHIR transfer epic (#156) that changes the
scripted test. These are results after development on FHIR, with no pass mark. FHIR was held out of the tuning when the
generalization phase measured it ([`transfer-report.md`](transfer-report.md)); after the epic's changes (a long name for every
place, datetime places, one unit type per resource, links, `lexical` ranking, a units cap that names its way out, the
built-in `FHIRR4Retriever`) it is a format the product was developed on, so nothing here is a transfer test and no figure is
read against a threshold. The 50% mark of the first report is not applied again.

## The scripted FHIR test, before and after

The test is `jsonrag_eval.fhir_transfer` over the 2,931 questions of FHIR-AgentBench on the MIMIC-IV demo Bundles (94
patients), with a stub embedder (no model, no cost). The two runs below ask the same 2,931 questions of the same Bundles with
the same **`max_units` of 1,000,000**: more than any patient's Bundle holds, so no Bundle is refused for its size. (The entry
units of FHIR-07 roughly double a patient's unit count, since an entry and its resource are both units and both count.) The after run is on the
built-in `FHIRR4Retriever` as shipped; the command:

    uv run python -m jsonrag_eval.fhir_transfer --zip demo.zip --questions qa.csv --work DIR --output DIR \
        --max-units 1000000 --shard I/6        # for I in 0 to 5; then the same with --summarise

The `--summarise` text states the limit in its `max_units` line (the flag is given to it too), so the committed summary carries
the value the figures were measured with: `max_units 1000000`.

**What the after run read.** The scripted test at e43c17d (with ce6845f, a pure inline, after it) on the head of #163, 3c5fcb1.
The merged #163 (93b7648) differs from that head only in `places.py`: time-of-day places are left unlisted, and
list-of-dates places such as `Timing.event` are listed. The run's rows are 2,931, from two parts of the same code: six shards
(rows 0 to 5) that the run's 7,200-second timeout cut at 2,374 rows, and three more (rows 6 to 8) that asked the 557 missing
questions of 21 patients.

The before figures are FHIR-01's raised-limit run (#157, head 84758d6, the mapping `jsonrag.derive` wrote, one unit type for
the whole Bundle, `max_units` 1,000,000), as its `summary-raised.txt` has them. Each summary and per-template table is in
[`results/`](results/): `fhir-before-development-summary.txt` and `fhir-before-development-per-template.tsv`,
`fhir-after-development-summary.txt` and `fhir-after-development-per-template.tsv`. (The older
`fhir-rerun-raised-limit-*` files are the same run's first summary, from before FHIR-01 fixed the gold of some kinds, and are
left as they were.)

| the 2,931 questions | before | after |
| --- | --- | --- |
| right | 1,699 | 1,936 |
| wrong | 752 | 696 |
| refused (a patient's Bundle the core refuses: a no-break space) | 42 | 45 |
| not expressed | 274 | 222 |
| not translated | 164 | 32 |
| share expressed and answered right, against the benchmark's own answer | 57.97% | 66.05% |
| share expressed (not "not expressed") | 90.65% | 92.43% |
| right of the questions asked | 69.32% | 73.56% |
| ceiling if every not-translated question were right | 89.22% | 90.89% |

The wrong and refused answers, by group:

| group | before | after |
| --- | --- | --- |
| benchmark mismatch (the product's answer is the gold's; the benchmark's differs) | 580 | 616 |
| script error | 63 | 28 |
| product error | 103 | 46 |
| refused (the core refused a call or a Bundle: 42 and 45 Bundles, and 6 refused calls in each) | 48 | 51 |

The questions not expressed and not translated, by reason:

| reason | before | after |
| --- | --- | --- |
| not expressed: a group by calendar day, month or year | 76 | 0 |
| not expressed: a record that is not in the patient's document (a visit with no end, a care unit that is a Location's name, and after the epic a microbiology result scoped to a visit, which names no Encounter) | 198 | 222 |
| not translated: the chain through the test and the specimen | 132 | 0 |
| not translated: two values with no first or last in the question, or a question about the stay of a form not translated | 32 | 32 |

Other lines of the summaries: the product gives the script's gold from the raw resources in 2,254 of 2,445 questions before
and 2,526 of 2,626 after; the script's gold agrees with the benchmark's own answer in 1,590 of 2,445 and 1,762 of 2,626; right
answers that needed the script to order, choose, compare or subtract are 482 of 1,699 and 583 of 1,936; the wrong answers that
turn right when the same call takes one path only are 88 (of 386 asked again) and 0 (of 320).

### What the script asks with now

By one rule for each kind of question, never for an answer:

- **A group by calendar day, month or year** (the 76 `[unit_average]` questions, templates T28, T57, T58 and T59) is `aggregate`
  with the long name of the value as `value`, the long name of the time as `group` and `group_by` day, month or year; the
  answer is the aggregate each group gives, in the order of the groups' dates.
- **A window of time** is a `range` filter on the long name of the resource's datetime place, with ISO 8601 bounds. A window the
  benchmark writes as a month or a day is a partial date, which the filter reads as a period; a window that ends at an instant
  ends a microsecond before it, as range bounds are inclusive.
- **A value** is read at the long name of the record type the question is about, `observation.valueQuantity.value` for charts,
  labs and outputs and `medication_request.dosageInstruction.doseAndRate.doseQuantity.value` for doses, not the short name
  `Quantity.value`. (A long name starts with the unit type's name in the mapping, in lower case: the ticket's example
  `Observation.valueQuantity.value` is refused by the build, which names `observation.valueQuantity.value` as the closest.)
- **The organism, test and result chain** follows the links: the specimens of a type are found by a filter, the tests that name
  them by `links_to` on each specimen's pointer, and the organisms derived from those tests by `links_to` on each test's
  pointer. A question that has several organisms at the chosen time is answered with the list of them.

### What each feature did, on the questions it was built for

- **Calendar groups.** All 76 were not expressed; 74 are right and 2 are refused (a patient's Bundle the core refuses).
- **The specimen chain.** Of the 132 not translated: 105 are right, 2 are benchmark mismatches, 1 is a refused Bundle, and 24 are
  not expressed, because a microbiology question scoped to a visit asks for a record the document does not hold (micro-test,
  micro-org and specimen carry no reference to an Encounter in these resources).
- **The long name of the value.** Of the 103 product errors before, 61 were the shared `Quantity.value`, in which a reference
  range's bounds and other resources' quantities were among the values. By template, the product errors before and after:
  T26 27 and 1, T42 18 and 2, T27 16 and 0, T32 11 and 0, T10 9 and 0. Of the 103, 64 are now right, 30 are benchmark mismatches
  and 9 stay product errors.
- **Script errors** fall from 63 to 28: 27 are right now and 8 are benchmark mismatches. T07 (19) and T02 (6) hold 25 of the 28.

Between the two runs 34 questions that were right are not right now and 271 that were not right are: 1,699 less 34 and plus 271
is 1,936. The 34 are 31 that are now product errors and 3 that are now benchmark mismatches.

## What the rerun found that is not fixed

**37 questions are product errors after that were not product errors before** (31 were right, 6 were benchmark mismatches): T01
10 (the time a value was above a limit), T08 8 and T22 5 (a total of outputs in a window), T06 5, and 9 others. In the six
rows read (T01 and T22) the script's gold is the benchmark's own answer (`gold_is_benchmark`), and the values it rests on are
not among the values the answering calls returned. The cause is not confirmed here. The candidate is the one found while building the
script: the benchmark's windows are naive local times and the values carry offsets (-04:00 and -05:00 in this data), while a
bound with no offset is read as UTC (spec requirement 15), so a value within five hours of a window's edge can fall on either
side of it by instants; of the five T01 golds read, three (23:13, 23:52, 23:00) sit near a day's edge. This is a product error the rerun found that no ticket
carries: it goes to the user, and the figure above counts it as it is.

Also: `aggregate` lists the 20 groups with the most units, so a calendar group over more than 20 days is cut by the product.

## The agent run

The baseline (FHIR-03, #159, commit e532522, `ranking="lexical"`, deepseek/deepseek-v4.1-flash, seed 20261204): the first 100
questions of `results/fhir-agent-sample.tsv`; 57 right; 81 reached the model and 19 were refused by the default units cap
(13,524) before it; USD 0.1986 spent ([`fhir-agent-baseline-summary.txt`](results/fhir-agent-baseline-summary.txt)). These are the
baseline's own numbers and stay the baseline's.

The agent run after the epic is not in this write-up. It follows in FHIR-10 (#168), because a recorded paid run must start from
a commit that is on `development`, so it runs after this ticket merges. What this ticket leaves for it is the harness: the
agent command takes `--max-units` and `run.json` keeps the value (beadedc), and the scripted test reads the same flag.

## What is not here

- A pass mark, a held-out claim or a comparison with the earlier 50% mark. The first report's figures stay as they were.
- An agent figure after the epic, and the comparison of the agent run with its baseline: FHIR-10 (#168).
- A new held-out format: rejected in the spec.
- The 42 Bundles the FHIR string pattern refuses (a no-break space in `Mitral<NBSP>stenosis`): refused as before, on the user's
  ruling; they are in the `refused` rows, and the refusal names the value's pointer, the pattern and the character. The 3 more
  refused Bundles after (45) are questions that now reach the product and meet the same refusal.
- The README's FHIR row.

## Files

Code: `eval/src/jsonrag_eval/fhir_transfer.py` and `fhir_agent.py`. The per-question table of a scripted run holds each
patient's gold values, so it stays in scratch (`.epf3/runs/fhir-scripted-after/out`); only counts, ids and masked reasons are
committed.
