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
units of FHIR-07 roughly double a patient's unit count, since an entry and its resource are both units and both count.) The
command:

    uv run python -m jsonrag_eval.fhir_transfer --zip demo.zip --questions qa.csv --work DIR --output DIR \
        --max-units 1000000 --shard I/6        # then the same with --summarise

The `--summarise` text states the limit in its `max_units` line (the flag is given to it too), so the committed summary carries
the value the figures were measured with: `max_units 1000000`.

**What the after run read.** The after run is the shipped `FHIRR4Retriever`, asked by the scripted test at two commits and on
two versions of the product, and its 2,931 rows are the two parts together:

- **2,075 rows at 135ad0c**, the scripted test as it stands on this branch, asked again with `--max-units 1000000`
  (`rows.9.jsonl`). 135ad0c is the branch after #163 as merged (93b7648, merged into the branch in c2ec310 before this rerun;
  `src/jsonrag/mappings/fhir_r4.json` there carries `Timing.event`), so these rows read the merged #163. They are the questions
  whose translation 135ad0c changed (a comparison of the two versions' calls on every question found 2,075 changed of the 2,677
  that reach the product).
- **856 rows at e43c17d**, with the completion shards at 41c4df8: the first full rerun, six shards (rows 0 to 5) that the
  run's 7,200-second timeout cut at 2,374 rows and three more (rows 6 to 8) that asked the 557 missing questions of 21 patients.
  These rows read #163's head (3c5fcb1), not the merged code. They are 254 questions that make no product call (not expressed
  or not translated) and 602 asked questions whose calls 135ad0c did not change: 417 visit questions, whose windows are
  JSONPath text, and 185 with no label, route, drug, specimen type or window.

So the table mixes two product versions for those 602 asked rows; the other 254 make no product call, and the 2,075 read the
merged code. The comparison of translations looked at the script's calls only, never at the product version, so it shows that
the script's calls for the 602 did not change, not that the product's answers to them did not. #163 as merged (93b7648)
differs from 3c5fcb1 in `places.py` (a time-of-day place is left unlisted, a place of lists of dates such as `Timing.event` is
listed), in the shipped `mappings/fhir_r4.json` that follows from it (the time-of-day places go, and `Timing.event` is added)
and in `derive_units.py` (derive reads a form's title as its name, which the built-in class does not run). What those changes
do to the 602 is not measured here. The 602 ask visit questions by JSONPath and questions with none of the places that
differ, which is why the difference is not expected to reach them, but that is a reading of what they ask, not a run. The 2,075
rows the first rerun held for the other questions were replaced, not mixed in.

The before figures are FHIR-01's raised-limit run (#157, head 84758d6, the mapping `jsonrag.derive` wrote, one unit type for
the whole Bundle, `max_units` 1,000,000), as its `summary-raised.txt` has them. Each summary and per-template table is in
[`results/`](results/): `fhir-before-development-summary.txt` and `fhir-before-development-per-template.tsv`,
`fhir-after-development-summary.txt` and `fhir-after-development-per-template.tsv`. (The older
`fhir-rerun-raised-limit-*` files are the same run's first summary, from before FHIR-01 fixed the gold of some kinds, and are
left as they were.)

| the 2,931 questions | before | after |
| --- | --- | --- |
| right | 1,699 | 1,968 |
| wrong | 752 | 664 |
| refused (a patient's Bundle the core refuses: a no-break space) | 42 | 45 |
| not expressed | 274 | 222 |
| not translated | 164 | 32 |
| share expressed and answered right, against the benchmark's own answer | 57.97% | 67.14% |
| share expressed (not "not expressed") | 90.65% | 92.43% |
| right of the questions asked | 69.32% | 74.77% |
| ceiling if every not-translated question were right | 89.22% | 90.89% |

The wrong and refused answers, by group:

| group | before | after |
| --- | --- | --- |
| benchmark mismatch (the product's answer is the gold's; the benchmark's differs) | 580 | 623 |
| script error | 63 | 28 |
| product error | 103 | 7 |
| refused (the core refused a call or a Bundle: 42 and 45 Bundles, and 6 refused calls in each) | 48 | 51 |

The questions not expressed and not translated, by reason:

| reason | before | after |
| --- | --- | --- |
| not expressed: a group by calendar day, month or year | 76 | 0 |
| not expressed: a record that is not in the patient's document (a visit with no end 144 and 144, a care unit that is a Location's name 54 and 54, and after the epic a microbiology result scoped to a visit, 0 and 24) | 198 | 222 |
| not translated: the chain through the test and the specimen | 132 | 0 |
| not translated: two values with no first or last in the question, or a question about the stay of a form not translated | 32 | 32 |

Other lines of the summaries: the product gives the script's gold from the raw resources in 2,254 of 2,445 questions before
and 2,574 of 2,626 after; the script's gold agrees with the benchmark's own answer in 1,590 of 2,445 and 1,762 of 2,626; right
answers that needed the script to order, choose, compare or subtract are 482 of 1,699 and 583 of 1,968; the wrong answers that
turn right when the same call takes one path only are 88 (of 386 asked again) and 0 (of 301).

### What the script asks by now

By one rule for each kind of question, never for an answer:

- **A group by calendar day, month or year** (the 76 `[unit_average]` questions, templates T28, T57, T58 and T59) is `aggregate`
  with the long name of the value as `value`, the long name of the time as `group` and `group_by` day, month or year; the
  answer is the aggregate each group gives, in the order of the groups' dates.
- **A window of time** is a `range` filter on the long name of the resource's datetime place, with ISO 8601 bounds that are
  instants in **the patient's own UTC offset**. The benchmark writes its windows as local times without an offset, and the
  values carry -04:00 or -05:00 in this data, so a bound takes the offset of the patient's value nearest to it by local time (a
  bound on a date that has values gets that date's own offset, which differs between summer and winter). A window the benchmark
  writes as a month or a day is a partial date, and the bound is the first or the last microsecond of that period; a window
  that ends at an instant ends a microsecond before it, as range bounds are inclusive. The offsets are read from the patient's
  values by a search of the resource's time place. When a patient has no value at that place there is no
  unit and the bound carries no offset. (The windows of visit questions are JSONPath text comparisons of local times with
  local times, with no `range`, and are unchanged.)
- **A filter whose short name has several long names asks by a long name**, whatever its kind: a label is
  `observation.code.coding.display` (or the long name of the type that the kind reads: specimen, procedure, condition), a route is
  `medication_request.dosageInstruction.route.coding.code`, a specimen type is the specimen's `type.coding.display`, a drug name is
  `<unit>.medicationCodeableConcept.coding.code`, with `<unit>` the unit type that the call's path belongs to (a dispense, an
  administration or a request). The short names `Coding.display`, `Coding.code`, `Quantity.value` and `Period.start` each carry several long names
  in the shipped mapping, and a filter or a value on one of them was refused or read across resources.
- **A value** is read at the long name of the record type the question is about, `observation.valueQuantity.value` for charts,
  labs and outputs and `medication_request.dosageInstruction.doseAndRate.doseQuantity.value` for doses, not the short name
  `Quantity.value`. (A long name starts with the unit type's name in the mapping, in lower case: the capitalised
  `Observation.valueQuantity.value` is refused by the build, which names `observation.valueQuantity.value` as the closest.)
- **The organism, test and result chain** follows the links: the specimens of a type are found by a filter, the tests that name
  them by `links_to` on each specimen's pointer, and the organisms derived from those tests by `links_to` on each test's
  pointer. A question that has several organisms at the chosen time is answered with the list of them.
- **A filter on a place no unit holds reads as no unit.** A long name is a key only where some value is at it, and the build
  refuses a filter on a name that is no key of the search options with "is not a key of search options". The script now reads
  that refusal as no unit (the `is_absent` rule), as it already read "does not occur", and only for a refusal of a `filters[`
  entry. The recorded run cannot show what the rule changed: the drug-name long-name filters that need it arrived in the same
  commit, and the first rerun asked `Coding.code`, a key every document holds, so it could never meet "is not a key of search
  options". The measure of its effect is the implementer's smoke run of 3 small patients: without it, 12 of the 23 drug
  questions came back refused, because a patient's prescriptions often hold no coding of their own (the name is on the
  dispense). A mistyped long name would also read as no unit; it would show as wrong answers against the gold, not hide.

**A limit, not a fix:** a microbiology record names no visit. The micro-test, micro-org and specimen resources of the MIMIC
Bundles carry no reference to an Encounter, so a microbiology question scoped to a visit asks for a record that the document
does not hold. The 24 such questions are *not expressed* (reason: "a microbiology result names no Encounter"), and the write-up
counts them there; this format's data does not say which visit a test belongs to, and the script does not guess it.

### What each feature did, on the questions it was built for

Each figure is the question's group in FHIR-01's run against its group in the final rows.

- **Calendar groups.** All 76 were not expressed; 74 are right and 2 are refused (a patient's Bundle the core refuses).
- **The specimen chain.** Of the 132 not translated: 105 are right, 2 are benchmark mismatches, 1 is a refused Bundle, and 24 are
  not expressed, the microbiology questions scoped to a visit.
- **The long names and the offsets.** Of the 103 product errors before, 66 are now right, 30 are benchmark mismatches and 7
  stay product errors (the same 7 are all that is left: T02 2, T42 2, T26 1, T33 1, T05 1). By template, the product errors
  before and after: T26 27 and 1, T42 18 and 2, T27 16 and 0, T32 11 and 0, T10 9 and 0.
- **Script errors** fall from 63 to 28: 27 are right now and 8 are benchmark mismatches. T07 (19) and T02 (6) hold 25 of the 28.

Between the two runs 3 questions that were right are not right now (all three are T10 and now benchmark mismatches) and 272 that
were not right are: 1,699 less 3 and plus 272 is 1,968. The 272 are 105 of the chain, 74 of the calendar groups, 66 that were
product errors and 27 that were script errors. The benchmark mismatches grow from 580 to 623: 30 were product errors, 8 script
errors, 3 right, and 2 not translated.

### What the first rerun found, and the rerun after it

A first full rerun (the scripted test at e43c17d, before the rules of long names for every filter and of the patient's own
offset) gave right 1,936, benchmark mismatch 616 and product error 46, which is 37 product errors more than FHIR-01 had in
places (T01 10, T08 8, T22 5, T06 5, 9 others) among questions that were right or mismatches before. The candidate was a
window read at no offset while the values carry -04:00 or -05:00, and the missing long names of some filters. Of the 2,075
questions asked again at 135ad0c, 33 product errors became right, 6 became benchmark mismatches, 6 stayed product errors, and 1
right became a benchmark mismatch; the refused set is the same before and after (37 Bundle questions and 5 calls among the
2,075, and 45 and 6 in all). 39 of the 45 product errors among the questions asked again changed group at 135ad0c, and 6 stay. The script and the product
both changed for those 39 (the merged #163 and the new rules of long names and offsets), so this run does not say which of the
two removed the errors.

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
  refused Bundles after (45) are questions that were not expressed or not translated before (two calendar groups and one
  chain question), now reach the product and meet the same refusal.
- A run of the 602 asked questions that the translation did not change on the merged code (93b7648): they read #163's head
  (3c5fcb1), as said above, so the effect of the difference between the two on them is not measured.
- The README's FHIR row.

## Files

Code: `eval/src/jsonrag_eval/fhir_transfer.py` and `fhir_agent.py`. The per-question table of a scripted run holds each
patient's gold values, so it stays in scratch (`.epf3/runs/fhir-scripted-after/out`); only counts, ids and masked reasons are
committed.
