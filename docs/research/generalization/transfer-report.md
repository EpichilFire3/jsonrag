# What transfers: the generalization report

Codes: `#N` is an issue of this repository's tracker. GEN-nn and "Requirement n" are items of the generalization spec, a working file that is not in the repository. F1 and the rest are entries of [FINDINGS.md](../../FINDINGS.md). W-PM is the evaluation corpus's set of 20 Postman collections (see Workload in the [glossary](../../CONTEXT.md)). T05 and the other T-numbers are question templates of FHIR-AgentBench, the benchmark used for FHIR.

Written 2026-12-04, at the end of issue #140 (spec item GEN-08). It asks whether the derive command, tuned on seven formats, carries to Postman and to a format held out completely, FHIR, which no rule or number had seen. Postman is scored against a hand-made mapping and is one of the seven tuned formats (see the 2026-12-06 correction below). Every number is quoted from a results file or from the build issues' records, which are not in the repository: the ledger of #140 and, for the three lines of #139, its done comment and ledger. Nothing was tuned or re-derived for this document. Its only harness run is the second, confirming run of the scripted FHIR test, and no paid call was made (USD 0.00). The files are listed at the end.

Later changes:

- 2026-12-04, issue #153: the scripted FHIR test was extended and run twice more ("FHIR, run again"), and four statements of this report were corrected there and where they stand. The first scripted result, 18.4%, stays as it was.
- 2026-12-06, epic #156: this report said that Postman was a format derive was not tuned on. That is wrong. Postman is one of the seven formats derive was tuned on (`docs/ADAPTERS.md` names the seven; the picks are in "Requirement 47" below). The Postman line checks the derived mapping against the hand-made reference on a tuned format and is not a transfer to an untuned one.
- 2026-12-06, epic #156: FHIR was the one held-out format when the first scripted result was taken. It is held out no longer, because the product now ships a FHIR R4 class developed against it. "FHIR, shipped class" gives the scripted test run again after that work.
- 2026-12-16, ticket #172: "FHIR, after #172" reports the scripted test before and after the one-walk links and the removal of the entry units.

## Verdict per format

| format | requirement | verdict | the number |
| --- | --- | --- | --- |
| Postman | 29 | PASS | derived as written 0.9125 against the hand-made reference 0.9175, recall@10, hybrid: -0.50 points, paired bootstrap 95% interval -3.00 to +1.50; margin 3 points |
| FHIR | 31 and 49 | FAIL | share expressed and answered right, against the benchmark's own answer: 43.7% (1,280 of 2,931) with the default units limit, the run the 50% mark is read on, which is under the mark; 58.0% (1,701) with the limit raised; 18.4% (539 of 2,931) on the first scripted result |
| SBOM (CycloneDX) | 30 | PASS | 100 questions, every answer right |
| SARIF | 30 | PASS | 100 questions, every answer right; links asked of a log with its rules written into a temporary copy |
| CRDs | 30 | PASS | 100 questions, every answer right; 157 of 200 visible at 8,000 tokens, 78.5%, with no margin |
| OpenAPI | 33 | baseline | the format the twelve findings of `docs/FINDINGS.md` come from; not re-measured here |

The SBOM, SARIF and CRD lines are #139's own measurements, taken at its head 9dd32bd. Nothing on them was run, derived or re-run for this report. They are quoted from #139's done comment (`gh issue view 139`, merge 704d6bb of `feat/139-ship-postman-sbom-sarif-crd-mappings`) and its ledger, a working file that is not in the repository. Requirement 30's rule is "It passes when every answer is right", and each line is PASS by it.

- The real-data tier at #139's final head, over its three real-data files (`--realdata -m realdata`): 35 passed in 740 s.
- The questions: 100 for each of SBOM, SARIF and CRDs, over lookup, filter, count, group, percentile and, where the format has them, links (CRDs have none). The gold comes from a script that imports nothing of the product. The ledger records its own scratch run as 108/108 for SBOM, 100/100 for SARIF and 107/107 for CRDs. SARIF links are asked of a log with its rules written into a temporary copy, because no sample log holds rules.
- The 200 CRD questions: 157 visible at 8,000 tokens, 78.5%, exactly the figure of the spec's Verification, with no margin. The set is 10 CRDs and 10,227 field units. cert-manager's file of 46 documents holds 6 CRDs and lists the other 40 as skipped.

## Postman (requirement 29)

The test takes the 200 queries of W-PM over its 20 collections, each ranked over its own collection. It scores recall@10 (the share of a query's gold requests among the top 10 units of `retrieve`) with the local embedder (BAAI/bge-base-en-v1.5), at no cost. [results/postman-transfer.md](results/postman-transfer.md) holds the other four arms, the per-collection results and the hand check.

| arm | hybrid | dense |
| --- | --- | --- |
| reference: the hand-made mapping, `eval/corpus/annotations/w-pm/hand_mapping.json` | 0.9175 | 0.9275 |
| derived by `jsonrag.derive` from the 18 collections the metaschema accepts, scored as written | 0.9125 | 0.9175 |

- Derived against reference: -0.50 points on hybrid (interval -3.00 to +1.50) and -1.00 point on dense. The rule was fixed in the harness before any arm ran: the derived mapping passes when its recall@10 is not more than 3 points below the reference. It passes on the point difference. The interval's low end, -3.00, sits on the margin, so the interval does not clear it, and a reader who wants it to would not call this a clear pass.
- The derived mapping was scored as written, with no hand edit. The reference is #137's hand-written mapping, written from the metaschema and the collections. #137's ledger records that its author ran and read no derive output.
- The two collections the metaschema refuses as written (Teamcenter and decodable) give no sample for the derive command. Both arms build them with the fixes their refusal proposes, which the spec's Verification names: 2 fixes for Teamcenter and 1 for decodable in the screen log. These are fixes of the data, not of the mapping. Both arms score all 200 queries.
- Head of the screens: the numbers here and in the findings table were measured before #139's source fix 854d8ee, which changed how render keeps a request written as a URL when auth is inherited. The screens ran over `src` byte-identical to the frozen rule head 8d5320d and to a6f9588 (`git diff a6f9588 8d5320d -- src` is empty), with harness commit 829383c. They were not re-run after the fix, because the screen takes about 60 minutes of local embedding. Every number is kept as measured.
- A hand check re-scored 20 queries by 2 rankings, 40 scorings, each equal to its stored row to 1e-9. The two misses (pm-02-05, pm-02-07) are real, with the gold outside the top 10. The file is `results/postman-transfer-handcheck.jsonl`.
- A first run scored every query 0.0 on both arms, a harness fault fixed in commit 829383c, and its rows were discarded. Every number in this report is from the corrected harness.

## FHIR (requirements 31 and 49)

The derived FHIR mapping was made once, with the rule frozen at head 8d5320d, and used as the command wrote it (`results/fhir-derived.mapping.json`). The documents are one patient's Bundle each from the open MIMIC-IV-on-FHIR demo. The scripted test (`python -m jsonrag_eval.fhir_transfer`, a stub embedder, no model call) turns the 76 templates of FHIR-AgentBench into calls of `search` and `aggregate`. It compares the answers with the benchmark's own answer, read by one rule, `is_answer`, which the agent run of requirement 32 also grades by. It also compares them with a gold computed by plain Python over the raw resources, which checks the selection.

This is the second run of the script. The first (22:30Z) gave 22.8% right, 667 of 2,931. It misread three forms of the benchmark's time filter ('today', 'last month' and 'last year' were filed as needing a visit link; 'since N days, months or years ago' lost its lower bound; 'in 09/this year' gave a window no time falls in), scored only against the script's own gold, and filed 415 questions about the admission and the ICU stay as not scripted although they need fields the command never writes. The script was corrected to read the benchmark's own SQL and answers and run again over the same frozen mapping, with no choice made by its effect on the share. The numbers below replace the first run's.

| bucket | questions | share of 2,931 |
| --- | --- | --- |
| not expressed (the template needs a field the command never writes) | 1,635 | 55.8% |
| not scripted (this script does not translate the template's form) | 264 | 9.0% |
| refused (the core would not build the patient's Bundle) | 292 | 10.0% |
| asked of the product | 740 | 25.2% |
| of those, right (against the benchmark's own answer) | 539 | 18.4% |
| of those, wrong | 201 | 6.9% |

- Share expressed and answered right: 539 of 2,931 = 18.4%, against the benchmark's own answer (requirement 31 compares answers with the gold, and a benchmark's gold is its own answer). The mark of requirement 49 is 50%. FAIL.
- Against the script's own gold (the plain-Python selection over the FHIR resources), the product's answer is right in 709 of the 740 asked, 24.2% of the 2,931. The two golds differ by 170 questions: 172 where the product agrees with the FHIR resources and the benchmark's answer is another, and 2 the other way. The benchmark's answers come from MIMIC-IV tables, and the script's gold follows the FHIR resources (a Specimen's collection time for a microbiology test, `MedicationRequest.authoredOn`, `effectiveDateTime`). The script's gold agrees with the benchmark's answer in 447 of 739 asked (one asked row has no gold, a call the core refused). Neither figure reaches the mark.
- Share expressed: 44.2% (all but the 1,635 not-expressed, 1,296 of 2,931). It counts the questions the derived mapping could in principle state, whatever the script translated, the core built or the product answered. It is not the share the mark is set on and it is not a pass.
- The ceiling: if all 264 not-scripted and all 201 wrong questions were answered right, the share would be (539 + 264 + 201) / 2,931 = 34.3%, still below 50%. The 264 are what the mapping could ask and the script does not translate: 186 for two selections or a computed series, 78 for maximum, minimum and average. The 1,635 not-expressed are the mapping's gap, not the script's: each needs a field the command never writes, so they become answerable only with the hand edits listed below. The verdict is for the mapping as the command wrote it.
- The 1,635 not-expressed, by the field the command never writes:
  - the visit link, `Observation.encounter`: 800 (715 for a value that belongs to a visit, 85 for the current visit, the Encounter whose `period.end` is absent);
  - the drug name, in the Medication that `MedicationRequest.medicationReference` names: 284, because no Medication is in any patient's Bundle;
  - the place for the visit's own `Period.start` and `Period.end`, where a `Period.start` key also matches the location periods inside the unit: 241 (the admission, discharge, length of stay and hospital visit templates);
  - `Encounter.partOf`, which tells an ICU or emergency stay from a hospital visit: 151;
  - the organism and microbiology result, Observations that reach their Specimen by reference: 108;
  - the care unit, `Encounter.location.location`: 51.

  The tables per template and per question are `results/fhir-transfer-per-template.tsv` and `results/fhir-transfer-per-question.tsv`.
- The 201 wrong are mostly where the product's answer is the script's gold and the benchmark's answer is another (172 of 201): T05 39, T18 36, T15 33, T33 25 and T08 18 (prescription times and counts of drugs, specimen names and times, output volumes). In the other 29 the product differs from the gold: T27 22 (a lab or chart value at a time, which loses to ties at one time and to `Quantity.value` of a lab also reading the reference-range bounds), T06 3, T01 2 and T15 2.
- The refused bucket, 292 questions (10.0%), is the questions of 18 of the 94 patient Bundles: 17 hold more units than the core's cap of 13,524 (272 questions), and one fails validation under the derived mapping (20 questions) on a string with a no-break space that the FHIR schema's pattern refuses. Three other Bundles derived and validated. The first run built fewer Bundles, because fewer questions reached the product, and counted 8 over the cap.
- What the derive command wrote: one unit type, `bundle_entry` at `$.entry[*]` (every resource type together), recognition `resourceType = Bundle`, 7 closed filters (durationUnit, comparator, gender, resourceType, status, identifier.use, name.use), one short view, no link, no inherited context and no component schema.

## FHIR, run again (requirements 60 to 62 and 71, ticket #153, 2026-12-04)

The scripted FHIR test was extended after its first result was known, and run twice more over the same frozen mapping (`results/fhir-derived.mapping.json`, derived once at source head 8d5320d; `git diff` of the file against #140's merge is empty). The extension is the only change. The script was written again to use what the retriever offers, so the shares below are not comparable with the first result, 18.4% (539 of 2,931), as a measure of the derive command alone.

What changed in the script (`fhir_transfer.py`, head 113e8b1):

- Every argument of `search` and `aggregate` may be used, a JSONPath included, and one call's result goes into the next. Every value the script uses comes from such a result, never from the document (requirement 71).
- A visit question finds its Encounter by a JSONPath on the Encounter's own `period`, counts the visits by `aggregate`, and asks in a second call for the resources that name the visit, including ICU and emergency visits that name it by `partOf`. (`Period.start` also names the start of every location period inside the Encounter.)
- The first, last, second and second-to-last value, the maximum, minimum and average, and the time of the largest value are percentiles, means and filters of `aggregate`. A change or a comparison of two values is two such calls and the script's subtraction or comparison.
- A drug question finds the prescriptions that bear the name by `search` (the prescription's own coding, else the dispense or administration that refers to it) and asks `aggregate` over them.
- A question is not expressed only for a reason of the three kinds of requirement 60, read before any Bundle is built, so a refused Bundle does not move a question out of its group.

The translations were written from the question templates and their SQL, the FHIR metaschema, the resource shapes and invented documents. No benchmark answer was read except to grade, with one exception: a smoke run on the three smallest patients printed the benchmark's answers of their 61 questions while the script was first being checked, before the first figures below. No translation was changed after it, and the later checks printed none.

| run | right | wrong | refused | not translated | not expressed | share expressed and right |
| --- | --- | --- | --- | --- | --- | --- |
| first scripted result (#140; its "not translated" was called "not scripted") | 539 | 201 | 292 | 264 | 1,635 | 18.4% |
| extended script, default units limit (13,524), first reading | 1,104 | 476 | 536 | 164 | 651 | 37.7% |
| extended script, units limit raised to 60,000, first reading | 1,459 | 624 | 33 | 164 | 651 | 49.8% |
| extended script, default units limit (13,524), corrected (see the corrections) | 1,280 | 565 | 648 | 164 | 274 | 43.7% |
| extended script, units limit raised to 60,000, corrected | 1,701 | 750 | 42 | 164 | 274 | 58.0% |

The pass mark stays 50% and is read on the run with the default units limit, which is what a caller gets without changing anything: 43.7% (1,280 of 2,931), **FAIL** again. The run with the limit raised until no Bundle is refused for it (the largest patient Bundle holds 52,601 units, so 60,000) gives 58.0% (1,701 of 2,931). That is over 50% but is not the run the mark is read on. It reuses the default run's rows for every patient whose Bundle is under 13,524 units, which gets the same Bundle, calls and answers under either limit, and it was run for the 17 patients (786 questions) the default run refused for the units cap. The agent run of requirement 32 is not started, because requirement 63 holds it for the user's yes, to be given after these shares are known. The harness spent nothing (USD 0.00).

- Refused: with the default limit, 606 questions are refused for the units cap (17 patient Bundles) and 42 for the no-break space (1 Bundle). With the limit raised the 17 build, and the refused group is the 42 questions of the one Bundle that fails validation, which the core rightly refuses.
- Asked of the product, right or wrong: 1,845 of 2,931 with the default limit (62.9%) and 2,451 with the limit raised (83.6%). Of those asked, right: 69.4% in both. Share expressed (all but the not expressed): 90.7%.
- Not expressed, 274 questions in both runs (9.3%), each for a reason checked against the 100 patient files:
  - a record that is not in the patient's document: 198. The care unit is the name of a Location, which names no patient: the files hold 0 Location resources and the 1,012 `Encounter.location` references carry no display (54 questions). The current visit is an Encounter with no `period.end`, and none of the 637 Encounters (275 hospital, 222 emergency, 140 ICU) lacks one (144 questions).
  - a function the product does not have: 76. These questions list a daily, monthly or yearly average, which `aggregate`'s group (the distinct values of a key) cannot make.

  No question is filed as not expressed for a field of the mapping that no argument stands in for.
- Not translated, 164 questions (5.6%), the script's limit and not the product's: the organism and result of a microbiology test, reached from the specimen through the test (132: T13, T41, T51, T52 and T65); a stay question that is not one of the forms the script translates (7, the marital status); and a comparison or change of two values of which one has no first or last in the question (25). With every one of them right, the default-limit share would be 68.5% and the raised-limit share 89.2%.
- Right answers that needed the script itself to order values, choose the first, last or nth, compare two values or subtract one from another (requirement 71): 381 of the 1,280 with the default limit (29.8%) and 484 of the 1,701 with the limit raised (28.5%). They are the visit questions, the questions scoped to a first or last visit, and the change and comparison of two values.
- The tables of each run are `results/fhir-rerun-default-limit-*` and `results/fhir-rerun-raised-limit-*`: a summary, a table per template with its reasons and a table per question. `--summarise` computed the shares again from the rows of both runs.

**Answers lost to a place that joins two paths.** A place named by its owner and key reads the values of every path that ends in that key: `Quantity.value` is an Observation's own value and also the low and high of its reference range. 62 of the 565 wrong answers of the default-limit run and 88 of the 750 of the raised-limit run are right when the same call takes the values of one path only (`valueQuantity.value`, read by a JSONPath beside the same filters, from what a search shows). The script asked a wrong answer of one of the numeric kinds again with the same calls, changing only the call that reads `Quantity.value` (294 and 388 questions, none of the re-asks raised), and counted those that turned right. They are 2.1% and 3.0% of the questions. The spec asked whether this costs enough answers in `aggregate` to change how places are named. This is the count; this ticket does not change how places are named.

**Four corrections of this report's earlier statements.**

1. *The reason for the questions filed as not expressed.* The first report filed 1,635 questions as not expressed because each "needs a link or a place the command never writes". 211 of them are still not expressed, now for a reason of requirement 60's kinds (a record that is not in the document, or a function the product does not have). The other 1,424 are not. With every argument of `search` and `aggregate` and one call's result in the next, they are asked (668 right and 319 wrong with the default limit, 855 and 409 with the limit raised), refused (298 and 21) or not translated (139). A reference is a value the mapping already has (`encounter.reference` is a filter and a JSONPath condition), so a missing link is no reason by itself. The spec estimated 1,300 such questions, and the count measured is 1,424.
2. *Who names a place.* The first report said the derive command names a place by its datatype. The core does, by the owner (the named metaschema definition that declares the key) and the key, as in `Quantity.value`. The derive command writes no place.
3. *The breadcrumb result on Postman.* The first report filed finding F4, "a breadcrumb does not help", as held by the rule with a note. It is inconclusive: the estimate is +2.50 points on hybrid with an interval of -0.50 to +5.50, which excludes neither a gain above 3 points nor no gain.
4. *The drug questions.* The first reading of this ticket's runs (37.7% and 49.8%) filed 392 questions as not expressed because "a drug's name is in a Medication, which names no patient, so no Bundle holds one". That was false. All 100 patient files hold a drug name: 16,452 of the 17,552 MedicationRequests are named (2,158 in their own coding, the rest by a MedicationDispense or MedicationAdministration that refers to them), and the Medication is not needed. The questions are asked now.

**Corrections of the script after a share was known.** There were two.

- *The grader.* The first run of the extended script stopped at 2,772 of 2,931 rows, because the grader raised on 103 benchmark answers printed as an array without commas between rows (1,014 right of the rows written, no complete share). Commit 530325b reads such an answer by its quoted strings, else its numbers, and the run was started again whole. No share was read before it.
- *The review of the ticket*, after the shares 37.7% and 49.8% were known. It found three faults, and the correction was made for them and for nothing else: the 392 drug questions were filed as not expressed on a reason the patient files contradict (correction 4); the values of the visit questions were read from the document and not from the results of `search` and `aggregate` (requirement 71, which the review settled); and the re-ask of the joined places ranked other units than the first ask did.

  Drug names moved the shares. Of the 377 questions formerly not expressed that are no longer (the other 15 of the 392 are now not expressed for the current visit), 176 are right and 89 wrong with the default limit (112 refused), and 242 right and 126 wrong with the limit raised (9 refused). That is +176 and +242 answers, +6.0 and +8.3 points. No answer asked before changed its group: of the 1,580 and 2,083 questions asked in both readings, none went from right to wrong or from wrong to right, so the visit questions and the re-ask kept their figures. The counts of 62 and 88 joined-place answers are the same before and after, over 294 and 388 re-asks where 258 and 341 were counted before, the new ones being drug questions. The route of a drug question is now read as the benchmark's SQL writes it (`'IM'`), not as its placeholder (`im`), which matched no Coding. Nothing was tuned towards the 50% mark, and the default-limit share, which the mark is read on, stays under it.

## FHIR, shipped class (2026-12-06, epic #156)

The scripted FHIR test after the FHIR work, at the product's default units cap (13,524), on `development` at 38a6787. No model was called and nothing was spent. Three runs:

| run | script | mapping | right | wrong | refused | not translated | right of all 2,931 | right of those asked |
|---|---|---|---|---|---|---|---|---|
| shipped class | `fhir_transfer.py` of ae3bd6e (written for the shipped class) | `FHIRR4Retriever` as shipped | 1,085 | 396 | 1,196 | 32 | 37.0% | 73.3% of 1,481 |
| untuned check | `fhir_transfer.py` of this commit, unchanged since the first run | `results/fhir-derived.mapping.json` | 1,279 | 566 | 648 | 164 | 43.6% | 69.3% of 1,845 |
| no entry units | as the shipped-class run | the shipped mapping without its entry units | 1,041 | 928 | 708 | 32 | 35.5% | 52.9% of 1,969 |

The untuned check repeats the default-limit run of "FHIR, run again" (1,280 right) within one question, which fails the same way on the code before the FHIR work, so nothing regressed on the derived path. The shipped class answers more of the questions it is asked, but refuses nearly twice as many, because it counts each resource twice: once as the resource and once as its Bundle entry, a unit that carries the entry's `fullUrl`. Removing the entry units lowers the refusals but loses more answers than it gains: a JSONPath that selects an entry (`$.entry[?@.resource...]`) then finds no resource unit, and the search answers with the document's root. The shipped class keeps its entry units, and a large patient needs `max_units`.

The shipped-class script was written while reading this dataset's wrong answers, so its figures are results after development on FHIR, not a held-out transfer. The summaries are `fhir-final-shipped-class-summary.txt`, `fhir-final-derived-mapping-summary.txt` and `fhir-final-no-entry-units-summary.txt`.

## FHIR, after #172 (2026-12-16)

The scripted FHIR test before and after ticket #172, which resolves every mapping link in one walk of the document, links all 146 resource types in the shipped FHIR R4 mapping, lets a resource inherit its entry's `fullUrl` without an entry unit (`ancestor_path`), and answers a JSONPath that selects an entry with the resource it holds. These are results after development on FHIR, not a held-out transfer: the core and the shipped mapping were developed against this dataset. No model was called and nothing was spent (USD 0.00); no key was read.

Method. The script (`fhir_transfer.py` and `scripted_questions.py` as they were on `development` at 0b3375c) was frozen before any code change and checked byte for byte before each run. Each run is one process, `--shard 0/1`, at the product's default units cap (13,524), on a detached checkout of the code it measures (before: 0b3375c; after: 3c04a4c, the merge of #172), one run at a time with no other heavy job beside it. No benchmark answer was read except by the grader; only the summary counts and the per-question groups were compared.

| run | mapping | right | wrong | refused | right of all 2,931 | right of those asked |
|---|---|---|---|---|---|---|
| before | shipped class (`src/jsonrag/mappings/fhir_r4.json`) | 287 | 1,102 | 1,104 | 9.8% | 20.7% of 1,389 |
| after | shipped class | 375 | 1,470 | 648 | 12.8% | 20.3% of 1,845 |
| before | `results/fhir-derived.mapping.json` | 1,280 | 565 | 648 | 43.7% | 69.4% of 1,845 |
| after | `results/fhir-derived.mapping.json` | 1,280 | 565 | 648 | 43.7% | 69.4% of 1,845 |

Both runs of each mapping leave 274 questions not expressed and 164 not translated.

- *Shipped class.* With one unit per resource, the shipped class refuses the same 648 questions as the derived mapping, against 1,104 before. All 456 questions that moved were refused before: 88 are now right and 368 wrong. No question that was asked in both runs changed group.
- *Derived mapping.* It has no links and no entry units, and its figures and its per-question groups are identical before and after, so the core change took nothing from it.
- *Not comparable with "FHIR, shipped class".* That section's 37.0% was read with the script of ae3bd6e, written for the shipped class. That script left `development` with 5c69ee2 (2026-12-06), and the script on `development` is the one written for the derived mapping, which is why the shipped class scores 9.8% on it before #172. Its 37.0% and 35.5% stand as recorded and are not compared with this section's figures.

Build times, FHIRR4Retriever with `ranking="lexical"`, one core (`taskset`), the median of three builds. Each entry carries `fullUrl` `urn:uuid:<id>`. The core was shared with other work, so the three builds spread widely, and the 8 s of commit `0851357` was read on an idle machine:

| Bundle | before (5 links, entry units) | after (146 links in one walk, no entry units) |
|---|---|---|
| 1,701 resources (patient cd462e42) | 3,402 units, 15.5 s (18.6, 10.8, 15.5) | 1,701 units, 12.0 s (18.7, 12.0, 9.1) |
| 52,601 resources, the largest (patient 77e10fd0, `max_units` 120,000) | 105,202 units, 273.8 s (273.7, 273.8, 303.0) | 52,601 units, 286.4 s (one build, in a fresh process) |

The after figure for the largest Bundle is one build in a fresh process. The three-build measurement in the same process as the 1,701-resource builds did not finish its first build of it in 18 minutes, at 5.7 GB resident with swap in use, and was stopped; it is not used. One build each of the first N resources of that Bundle, in a fresh process:

| first N resources | before | after, 146 links | after, the five compartment links only |
|---|---|---|---|
| 5,000 | 34.3 s | 30.8 s | 31.2 s |
| 10,000 | 68.2 s | 58.0 s | 55.6 s |
| 20,000 | 139.6 s | 122.6 s | 94.1 s |
| 35,000 | not run | 174.4 s | not run |

The builds grow linearly. Linking all 146 types costs about a third more than linking five on a Bundle of 20,000 resources, and the one unit per resource saves more than that, so the shipped class builds in about the time it took before #172.

The summaries are `results/fhir-172-before-shipped-summary.txt`, `fhir-172-after-shipped-summary.txt`, `fhir-172-before-derived-summary.txt` and `fhir-172-after-derived-summary.txt`.

## The agent run of requirement 32: not made

Requirement 32 starts the paid run only when the share of requirement 31 is at least 50%, and requirement 63 holds it for the user's yes once the new shares are known. The share read on the default units limit is under that mark ("FHIR, run again"), so the run was not made. Spend: USD 0.00, against the USD 2 limit. No key was read, exported or printed.

Prepared and checked at no cost:

- The sample: 300 of the 2,931 questions in proportion to their templates (74 templates), in a random order fixed before any run with seed 20261204 (`random.Random(seed)`: a per-template sample, then a shuffle). The ids and the run order are in `results/fhir-agent-sample.tsv`.
- The harness, one command: `python -m jsonrag_eval.fhir_agent`. With OPENROUTER_API_KEY unset it raises an error naming the variable. With a dummy value and `--count 0` it builds the client and sends nothing.
- The stub run, 2 questions end to end (`--model stub --stub-cost 0 --count 2 --limit 2.00`, no key in the environment): score 0.0000 over 2 answered questions of 2, spent USD 0.0000, 1 tool call (`search_options`) and the answer `stub` for each.
- The cost-limit check (`--stub-cost 0.4 --limit 1.00 --count 5`): score 0.0000 over 1 answered question of 5, spent USD 1.2000 of 1.00, stopped by the limit. The second question started at 0.80, below 1.00, and its first reply took the spend to 1.20. The loop stopped before another call, and every reply's cost was counted.

If the run is ever made, the share must reach 50% first, which needs the hand edits below, and its embedder would be the stub: every view of the derived mapping is the entry's pointer, so a ranking carries no information.

## The mapping fields that needed hand edits

### Postman

None was made. The derived mapping was scored as written, and it passed. Read side by side, it lacks or differs from the hand-made reference in these ways:

- Unit types. Both name the request node by `$..item[?@.request]` and the folder node by `$..item[?@.item]` (the derived names are `item` and `item_group`, the reference's `request` and `folder`). The reference adds a third, `collection` at `$`.
- Inherited context. The reference inherits the nearest `auth` down to a request (`inherited_context`, mode `nearest`). The derived mapping has none.
- Views. The reference writes three by hand: terse (name, method, url), descriptive (the collection title from the root document, name, method, url, the three description fields, the query keys with a prefix) and full (name and the unit's JSON without `response`, `event` and two exporter ids). The derived views are `name`, `name_and_prose` (the name and the text found at `$..content`, `$..body`, `$..description`, `$..raw`, `$..name`, `$..query`) and `unit` (the whole unit's JSON). They carry no method and no collection title as such, and `unit` omits nothing.
- Header and stub line. The reference's `render_header` and `stub_line` carry method and name (and the url). The derived ones carry the name, and the stub line the first 20 words of `$..content`.
- Document card. The reference has 7 fields with plain labels and a trim. The derived card has 22 fields (a value per `info` key, a count and a tally per path found in the samples) and 13 trims.
- Filter keys. The derived list has 10 (disabled, hostOnly, httpOnly, method, mode, secure, session, system, tunnel, type) and the reference has 6 (method, mode, type, disabled, listen, protocol). The derived list lacks `listen` and `protocol` and adds six the reference does not list (hostOnly, httpOnly, secure, session, system, tunnel).
- Text keys. The derived list is body, content, description, name, query, raw. The reference's is name, description, content, raw, key, value, so the derived mapping lacks `key` and `value`.
- Version check. The reference has a `version` entry (the path `$.info.schema` and the pattern it accepts). No derived mapping has one (requirements 10 and 48).
- Tools. The derived tools are `find_item` and `get_item` with 13 closed-value filters. The reference's are `find_requests` and `get_request` with one filter, `method`.

None of these is a hand edit made for this test. They are the differences a reader would have to close to make the derived mapping equal to the reference.

### FHIR

None was made, by the rule of requirement 49. The hand edits to list are the fields the command never writes, which are the reasons of the not-expressed questions under "FHIR" above:

- Links, which the derive command never writes into a mapping: `Observation.encounter` (to Encounter), `Observation.specimen` (to Specimen), `Observation.hasMember` and `partOf`, `MedicationRequest.medicationReference` (to Medication), `Encounter.partOf` and `Encounter.location.location` (to Location).
- A unit type for each resource type. The derived mapping has one, `bundle_entry`, with `resourceType` as a closed filter, so an Observation and an Encounter are the same kind of unit.
- Places that tell `Observation.valueQuantity.value` from `referenceRange.low.value` and `high.value`, and `Encounter.period.start` from `Encounter.location.period.start`. "FHIR, run again" corrects this (correction 2): the core names a place by its owner and key, and the derive command writes none.

"FHIR, run again" also corrects two points. The 54 care-unit questions cannot be answered with the links above, because the target of `Encounter.location.location`, a Location that holds the name, is in no patient's Bundle: `split_demo` leaves out the resources that no `subject` or `patient` owns. The drug-name questions can be answered, because the name is in the prescription's own coding or in the dispense or administration that refers to it.

### SBOM, SARIF and CRDs

These three are #139's. #139 lists their hand edits, each with its reason, in `docs/ADAPTERS.md`, under each format's entry in "The shipped mappings":

- CycloneDX 1.5: the `unit_types.component.path` and the `links` edge from `dependsOn` to `bom-ref`.
- SARIF 2.1.0: the `unit_types.reporting_descriptor.path` and the `links` edge from `ruleId` to the descriptor.
- Kubernetes CRD v1: `unit_types`, `component_schemas`, `views` and `stub_line`, `document_card`, `tools`, `text_keys` and `filter_keys`.

They are not repeated here, and this ticket made none.

## Kubernetes CRDs: which unit shows the right field (experiment of 2026-12-03)

The shipped CRD class makes each field a unit, and an experiment chose that rule. Its working notes are not published, so this section is its record, with the figures of its verdict.

A CRD holds one large embedded schema that nothing else in the document uses, so the question is how to cut it into units. Four options were built on the same 10 CRDs, from the Argo CD, cert-manager and Prometheus operator install files, indexed as one set:

- control: each CRD version is one unit, of which the embedder reads the first 512 tokens.
- naive: schema-blind chunks of 224 tokens from the recursive JSON splitter.
- top-level: each property under `spec` and `status` is a unit.
- described: each field with a description is a unit, showing its path, type, description and the names of its children, and no subtree. A field without a description belongs to its nearest described ancestor.

A language model wrote the 200 questions before any option ran. It saw only a sampled field's kind, path, type, enum and description, and was told not to reuse the field's name or copy four words in a row from its description. 50 questions are about top-level fields, 70 at depth 3 to 5, 60 deeper and 20 about ApplicationSet, a CRD that has no description anywhere. A question counts when the field is visible in the assembled context, with its name and type at its place and its description when it has one. Ranking was the product's default (hybrid, bge-base), under the list budgets of 8,000 and 2,000 tokens. The rule, fixed beforehand: a gap counts when the paired bootstrap interval excludes 0 and the gap is at least 5 points; the 2,000-token result decides; described wins only if it loses no more than 10 points to top-level on ApplicationSet.

| option | units | visible at 8,000 | visible at 2,000 | embedded tokens | cold build |
|---|---|---|---|---|---|
| control | 10 | 26.5% | 3.5% | 5,120 | 10 s |
| naive | 3,163 | 57.0% | 54.0% | 797,714 | 783 s |
| top-level | 272 | 32.5% | 19.5% | 62,685 | 107 s |
| described | 3,942 | 72.5% (66.0 to 78.5) | 71.0% | 351,206 | 364 s |

Described led the control by 46.0 points, naive by 15.5 and top-level by 40.0 at 8,000 tokens, and it stays at 71.0% at 2,000. Top-level did not differ from the control at 8,000 (+6.0, interval -0.5 to +12.5). The product's assembly shows a unit over its share as a one-line stub, which cost top-level most: with rank-greedy assembly it reaches 64.5% at 8,000. Described cannot show a field of ApplicationSet (0 of 20), because a unit shows no subtree, so an undescribed field is never on the page. The rule's ApplicationSet clause held only because top-level also scored 0 under the product's assembly. Under rank-greedy assembly top-level scored 15.0 on that stratum.

What the figures do not show:

- They measure whether the right field is shown, not whether the answer is right. No model read any context.
- The questions were written from the field's description, which described embeds as written and the other options only partly, so the design favours described.
- There was one embedder, 10 CRDs of three projects and no field-less fallback. The cold build times come from a single run on a shared machine.

The shipped class later reached 157 of the same 200 questions (78.5%; see "Verdict per format"). The questions and the field list are in [`eval/corpus/annotations/crd-units/`](../../../eval/corpus/annotations/crd-units/).

## The findings of docs/FINDINGS.md, one by one (requirement 33)

The findings were tested on Postman, with the local embedder, at no cost. The rules were fixed before any arm ran: "X does not help" held when X is not more than 3 points above, and a view number moves only when another number is at least 3 points above the derived one.

| finding | status | evidence |
| --- | --- | --- |
| F1 truncating operation units to 512 tokens did not hurt | not tested | no truncation arm was run |
| F2 finer schema units retrieve worse than schema-blind chunking | not tested | no leaf-unit or splitter arm was run |
| F3 hybrid adds nothing over dense | held | derived: hybrid 0.9125 against dense 0.9175, -0.50 points (interval -2.50 to +1.00); reference: 0.9175 against 0.9275, -1.00 point (interval -3.00 to +1.00); hybrid is not above dense on either mapping |
| F4 a breadcrumb does not help | inconclusive (corrected: not held) | hybrid 0.9375 against 0.9125, +2.50 points (interval -0.50 to +5.50); dense 0.9275 against 0.9175, +1.00 point (interval -2.00 to +4.00); both estimates are under 3 points, but the hybrid interval reaches +5.50, so a gain above 3 is not excluded and a gain of none is not excluded either: the test cannot say either way |
| F5 filtering before retrieval lowers recall | not tested | no filter-first arm was run |
| F6 the embedding model reorders the winning configuration | not tested | one embedder (bge-base-en-v1.5) |
| F7 serialization format does not matter; references do | not tested | no assembly run |
| F8 tools make the agent worse than injected context | not tested | the agent run was not made |
| F9 the reply parser decides which agent design wins | not tested | the agent run was not made |
| F10 on small specs retrieval ties pasting the whole spec | not tested | no whole-spec arm |
| F11 pointers hurt a reader but help an agent | not tested | the agent run was not made |
| F12 Claude's tokenizer counts about 1.58x o200k_base | not tested | no frontier-model call |
| the views of requirement 6 (not an F-numbered finding of docs/FINDINGS.md) | held: the view numbers stay | the short view alone is not above the three views and not 3 points above (details below) |

The views of requirement 6 were also tested on Postman: the short view alone, at 64, 128 and 32 tokens, against the three views the derive command writes. On hybrid the short views score 0.9025, 0.9025 and 0.8950 against 0.9125: -1.00, -1.00 and -1.75 points (intervals -4.25 to +2.25, -4.25 to +2.25 and -5.25 to +1.75). On dense they score 0.8850, 0.8825 and 0.8800 against 0.9175. No short-view number is above the three views, let alone 3 points above, so the view numbers STAY. At 64 tokens the short view is below the three views on 5 collections and above on 4, and nets -1 point, so no collection points to a number to move. The breadcrumb arm is P1's long level carried to Postman: the collection title, the names of the enclosing units, the unit's own name and its pointer, put before each of the three view texts.

Because no view number changed, `src/jsonrag/derive.py` was not touched, and the derive picks above are unchanged. At the head of the screens `git diff a6f9588 8d5320d -- src` is empty (the merge of #138's final head, 8d5320d, brought tests and the adapter guide only). After the sync with origin/development (merge abd66f4), `git diff 8d5320d HEAD -- 'src/jsonrag/derive*.py'` is also empty, so the derive source is the frozen rule head's. `src` as a whole is no longer the same at HEAD: #139's mappings, metaschemas and fix 854d8ee came with the merge.

## Requirement 47: where component schemas hold the best score

On 13 of 24 single OpenAPI 3.0 specs the rule picks the component schema. On the other 11 the best score is the path item's, and the operation is at 98.4% to 99.8% of it. Nothing is tuned for the 13.

The check was made here from the band's file `single_specs.tsv`, a working file that is not committed and was only read. It has 24 lines and four columns: the file, the best score, the type that holds it, and the operation's share of that best score.

- On the 11 `PathItem` lines the operation's share runs from 0.9844 (conjur) to 0.9977 (codesearch.debian.net). Every one is at or above the 97% of requirement 46, so the rule picks the operation.
- On the 13 `Schema` lines the highest operation share is 0.837 (anchore), below 97%, and 2 lines (driveactivity, entitlement.marketplace) record no operation at all. The 97% does not move a `Schema` line either, so the rule picks the component schema. That is the case the adapter guide states as one where the rule is wrong.

The file names no script that made it (the three scripts beside it make `out.json` and `window.json`), so this check reads the file's own numbers and does not re-run a measurement.

The picks of the derive command on the seven tuned formats at the 97%, from `out.json`: Postman `item`; CycloneDX `component`; SARIF `result` and `reportingDescriptor`; OpenAPI 3.0 `Operation`, as a sibling; AsyncAPI 2.6 `message`; GitHub Actions `normalJob`; dbt `$.nodes.*`. The Postman screen leaves them unchanged (see the end of the findings section).

## Proposals, not filed

The run's rulings file asks for no new tickets. These are listed for the person who reads this report.

1. The core names a place by its owner and key, so `Quantity.value`, `Period.start` and `Coding.display` join the values of two paths on FHIR ("FHIR, run again" counts the cost).
2. The core's units cap (13,524) refuses 17 of the 94 patient Bundles.
3. One Bundle fails validation under the derived mapping, on a string pattern in the FHIR schema that a real value breaks. The command should say so, or the mapping should not carry the pattern.
4. The embedding test of the heavy-setup CPU limit, `tests/embedding/test_embedding_batches_by_length.py::test_each_row_is_the_vector_its_text_gets_embedded_alone[lengths-alternating-over-several-batches]`, is intermittent: 47.9 CPU seconds in a parallel run and 32.4 serially against a limit of 30 at the baseline, and green earlier the same day on the same code. It is a pre-existing failure that this ticket does not reach (rulings, Part 2 item 1).

## Commands and numbers

The CPU was strained and shared: the header line of `screen2.log` reads "load 18.3 on 12 cores, 5.1 GB available", so a quiet machine would be faster.

- Postman screen, all six arms, through `epf3-slot --slots 1`:
  `uv run --frozen python -m jsonrag_eval.postman_transfer --corpus <checkout>/eval/corpus/data --metaschema <probes>/probe/meta/postman.json --cache <cache dir> --output <results dir>`
  One command runs the six arms: reference, derived, derived-short-64, derived-short-128, derived-breadcrumb, derived-short-32. In the corrected run, from `screen2.log`: reference 96 s, derived 1626 s, derived-short-64 69 s, derived-short-128 55 s, derived-breadcrumb 1829 s, derived-short-32 40 s. The reference arm of the first, discarded run took 2129 s of embedding; the corrected run reused that cache, which is why its reference arm took 96 s.
- Derive on FHIR, once, source head 8d5320dbdfc6a6f245d1d47a6104302c1a508e7a, through `epf3-slot --slots 1`:
  `uv run --frozen python -I -m jsonrag.derive <probes>/fhir/schema/fhir.schema.json docs/research/generalization/results/fhir-derived.mapping.json <3 patient Bundles>`
  It exited 0 in 33 s (22:19:20Z to 22:19:53Z) and wrote 7,909 bytes. The samples are the first 3 patient ids in sorted order (a rule fixed before the run), with 1,946, 9,515 and 1,510 patient-linked resources. `git diff 8d5320d -- src/jsonrag/derive.py` is empty after the derive.
- Scripted FHIR test, second run (the confirming run after the review fix wave, at head 05be85e), through `epf3-slot --slots 1`:
  `uv run --frozen python -I -m jsonrag_eval.fhir_transfer --zip <probes>/fhir/data/demo.zip --questions <probes>/fhir/q/qa.csv --metaschema <probes>/fhir/schema/fhir.schema.json --mapping docs/research/generalization/results/fhir-derived.mapping.json --work <scratch> --output <scratch> --shard 0/1`
  then `--summarise`; 00:02Z to 00:21Z, about 19 minutes. The first run, 22:30Z to 22:50Z, gave the numbers this one replaced. Two runs before it, at 22:28Z and 22:29Z, were killed by a script fault (the gold of a Specimen's time, a missing display), and no number of them is used.
- Scripted FHIR test, run again after the script was extended (ticket #153, first reading, head 530325b): two shards of `fhir_transfer --shard I/2` side by side, then `--summarise`. The default units limit ran 07:22Z to 07:53Z and `--max-units 60000` 07:22Z to 08:26Z. The first run of the extended script stopped at 2,772 rows on a grader fault, 530325b, and was started again whole. The largest Bundle, 52,601 units, with its 11 questions, took 159 s in a separate check and peaked at 2.9 GB resident, with one retriever per patient.
- The same, corrected after the review (head 113e8b1; the figures of the table are these): the default units limit in four shards, `fhir_transfer --shard I/4` side by side, then `--summarise`, 15:14Z to 15:35Z. Then `--max-units 60000` over the questions of the 17 patients the default run refused for the units cap, in four shards, 15:35Z to 16:12Z. Its rows replace the 606 refused rows of the default run, every other row is copied from it, and `--summarise` runs over the 2,931 rows. Before the runs, the grader ran over the 2,931 benchmark answers with ten forms of reply (no exception) and the script over the 10 smallest patients (211 rows, no traceback). No benchmark answer was printed.
- Agent harness, no cost: the 2-question stub run and the cost-limit check above.
- Static and scoped checks of the three rounds: `ruff format --check eval/src/jsonrag_eval` (16 files already formatted), `ruff check` (all checks passed), and a serial scoped pytest run of the files the radius selector named and the always-run tests (round B: 44 passed in 1.86 s). No wide run.
- Scripted FHIR test before and after #172 (2026-12-16): `uv run --frozen python -I -m jsonrag_eval.fhir_transfer --zip <probes>/fhir/data/demo.zip --questions <probes>/fhir/q/qa.csv --metaschema <probes>/fhir/schema/fhir.schema.json --mapping <checkout>/src/jsonrag/mappings/fhir_r4.json (or <checkout>/docs/research/generalization/results/fhir-derived.mapping.json) --work <scratch> --output <scratch> --shard 0/1`, then `--summarise`, each through `epf3-slot --slots 4` on a detached checkout. Before, at 0b3375c: shipped class 13:14Z to 13:50Z, derived mapping 14:06Z to 14:41Z (a first derived run was killed at 1,189 rows by a restart and none of its rows is used). After, at 3c04a4c: shipped class 15:36Z to 16:14Z, derived mapping 16:14Z to 16:56Z. Build times: a one-file script that builds each Bundle three times with `FHIRR4Retriever(path, ranking="lexical")` under `taskset -c 2`.

## Files

- Harness: `eval/src/jsonrag_eval/postman_transfer.py`, `fhir_transfer.py`, `fhir_agent.py`, `agent_run.py`, `scripted_questions.py`.
- Results: `docs/research/generalization/results/`. It holds `postman-transfer.md` with its comparisons, per-collection, per-query and hand-check files and `postman-derived.mapping.json`; `fhir-derived.mapping.json`, `fhir-transfer-summary.txt`, `fhir-transfer-per-template.tsv`, `fhir-transfer-per-question.tsv` and `fhir-agent-sample.tsv`; and, from #153, the two reruns as `fhir-rerun-default-limit-*` and `fhir-rerun-raised-limit-*`, each a summary, a per-template and a per-question table. The files hold ids, templates, counts and reasons, and no collection text or patient row.
- Measurements for requirement 47: the band's working files (single_specs.tsv, out.json, window.json and their scripts), not committed.
