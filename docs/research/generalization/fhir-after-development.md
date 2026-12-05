# FHIR results after development

Written 2026-12-06, at the end of ticket #165 (FHIR-09), the last ticket of the FHIR transfer epic (#156). These are results
after development on FHIR, with no pass mark. FHIR was held out of the tuning when the generalization phase measured it
([`transfer-report.md`](transfer-report.md)); after the epic's changes (a long name for every place, datetime places, one unit
type per resource, links, `lexical` ranking, a units cap that names its way out, the built-in `FHIRR4Retriever`) it is a format
the product was developed on, so nothing here is a transfer test and no figure is read against a threshold. The 50% mark of
the first report is not applied again.

## The scripted FHIR test, before and after

The test is `jsonrag_eval.fhir_transfer` over the 2,931 questions of FHIR-AgentBench on the MIMIC-IV demo Bundles (94
patients), with a stub embedder (no model, no cost). It is run on the built-in `FHIRR4Retriever` as shipped, with
**`max_units` 1,000,000**: more than any patient's Bundle holds, so no Bundle is refused for its size. (The entry units of
FHIR-07 roughly double a patient's unit count, since an entry and its resource are both units and both count.) The command:

    uv run python -m jsonrag_eval.fhir_transfer --zip demo.zip --questions qa.csv --work DIR --output DIR \
        --max-units 1000000 --shard I/6        # for I in 0 to 5; then the same with --summarise

The before figures are FHIR-01's run (#157, head 84758d6, the mapping `jsonrag.derive` wrote, one unit type for the whole
Bundle, `max_units` 1,000,000):

| | before |
| --- | --- |
| right | 1,699 |
| wrong | 752 |
| refused (a patient's Bundle the core refuses: 42 Bundles holding a no-break space) | 42 |
| not expressed | 274: 198 a record that is not in the patient's document, 76 a group by calendar day, month or year |
| not translated | 164: 132 the chain through the test and the specimen |
| wrong or refused, by group | benchmark mismatch 580, script error 63, product error 103, refused 48 |
| share expressed and answered right | 0.5797 |

103 product errors by template: T26 27, T42 18, T27 16, T32 11, T10 9, T06 5, T01 5, T40 4, T16 4, T02 2, T33 1, T05 1. In 61
of them the same call over one path only gave the benchmark's answer: the shared place `Quantity.value` mixed reference
ranges and other resources' quantities with the value.

### What the script asks with now

By one rule for each kind of question, never for an answer:

- **A group by calendar day, month or year** (the 76 `[unit_average]` questions) is `aggregate` with the long name of the value
  as `value`, the long name of the time as `group` and `group_by` day, month or year; the answer is the aggregate each group
  gives (mean, minimum or maximum), in the order of the groups' dates. Before the epic these were not expressed.
- **A window of time** is a `range` filter on the long name of the resource's datetime place, with ISO 8601 bounds. A window the
  benchmark writes as a month or a day is a partial date, which the filter reads as a period; a window that ends at an instant
  ends a microsecond before it, as range bounds are inclusive.
- **A value** is read at the long name of the record type the question is about, `observation.valueQuantity.value` for charts,
  labs and outputs and `medication_request.dosageInstruction.doseAndRate.doseQuantity.value` for doses, not the short name
  `Quantity.value`. (A long name starts with the unit type's name in the mapping, in lower case: the ticket's example
  `Observation.valueQuantity.value` is refused by the build, which names `observation.valueQuantity.value` as the closest.)
- **The organism, test and result chain** follows the links: the specimens of a type are found by a filter, the tests that name
  them by `links_to` on each specimen's pointer, and the organisms derived from those tests by `links_to` on each test's
  pointer. Before the epic these 132 questions were not translated. A microbiology question scoped to a visit is not
  expressed: no microbiology record names an Encounter.

### The after figures

The full after run (2,931 questions, 605 rows at the time of writing) is not finished: a patient's Bundle takes about a
minute to build on this machine, six shards share it with other work, and the run needs about two hours. What is measured is
the **same questions, before and after, for the patients the run had finished** (11 of 94 patients, 312 of the 2,931
questions, taken in the order the shards reached them, so not a random sample). The full table replaces this one when the run
is summarised with `--summarise`.

| the 312 questions of 11 patients | before | after |
| --- | --- | --- |
| right | 183 | 208 |
| wrong | 65 | 58 |
| refused (a Bundle) | 42 | 45 |
| not expressed | 8 | 1 |
| not translated | 14 | 0 |
| by group: benchmark mismatch / script error / product error / refused | 49 / 7 / 9 / 42 | 53 / 4 / 1 / 45 |

By kind, on the same patients: the 7 calendar-group questions were all not expressed before and are 5 right and 2 refused (the
Bundle) after; the 14 chain questions were all not translated and are 13 right and 1 refused after. The product errors fall
from 9 to 1 (before: T26 3, T27 2, T42 2, T10 1, T32 1; after: T08 1). The 3 more refused rows are questions that reach the
product now and meet the same refused Bundle.

Two effects the numbers hide, found while building the script:

- The benchmark's windows are naive local times and the values carry offsets (-04:00 and -05:00 in this data), while a bound
  with no offset is read as UTC (spec requirement 15). A value within five hours of a window's edge can fall on either side of
  it by instants, so the script's window and the benchmark's can differ at an edge.
- `aggregate` lists the 20 groups with the most units, so a calendar group over more than 20 days is cut by the product.

## The agent run, before and after

The baseline (FHIR-03, #159, commit e532522, `ranking="lexical"`, deepseek/deepseek-v4.1-flash, seed 20261204): the first 100
questions of `results/fhir-agent-sample.tsv`; 57 of 100 right; 81 reached the model and 19 were refused by the default units
cap (13,524) before it; USD 0.1986 spent ([`fhir-agent-baseline-summary.txt`](results/fhir-agent-baseline-summary.txt)).

The after run asks the same 100 with `--max-units 1000000` (the harness takes `--max-units`, commit beadedc), and the 19
questions the cap refused are asked again at the same raised value from the baseline's pinned commit with only that flag, by
resuming the baseline's own `--output`: the 81 answered replay from the response cache at no cost and the 19 reach the model
(about USD 0.05). Both runs then hold 100 answered questions, and the comparison is made on those 100 and on the questions both
runs answered:

    python -m jsonrag_eval.fhir_agent --questions qa.csv --work DIR --output DIR --sample fhir-agent-sample.tsv \
        --limit 2.00 --seed 20261204 --count 100 --max-units 1000000 --baseline <the baseline's run.json>

The paid steps run from the main thread, where the user's spend approval is: this ticket builds the flag and checks the
harness with stub runs and no key. The agent figures of both runs, the questions both answered and the spend are filled in
here from the two `run.json` files once they exist; none is claimed before.

## What is not here

- A pass mark, a held-out claim or a comparison with the earlier 50% mark. The first report's figures stay as they were.
- A new held-out format: rejected in the spec.
- The 42 Bundles the FHIR string pattern refuses (a no-break space in `Mitral<NBSP>stenosis`): refused as before, on the user's
  ruling; they stay in the `refused` row, and the refusal names the value's pointer, the pattern and the character.
- Product errors found by the rerun that no ticket carries go to the user, not into this file.

## Files

Code: `eval/src/jsonrag_eval/fhir_transfer.py` and `fhir_agent.py`. The per-question table of a scripted run holds each
patient's gold values, so it stays in scratch; only counts, ids and masked reasons are committed.
