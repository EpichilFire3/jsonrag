# Provenance: final comparison, run 1

The run was made by `jsonrag_eval.rerun_run` at commit `e3f8c1b3478d26d11c48cb3ec5271cdbe3de9d27`; the report by
`jsonrag_eval.rerun_report` after issue #195. To read the run's own question records, use that commit: later ones refuse the repeated
ids described in the report's table of changes.

## What is here

- `results/held-out/`: the 5,110 answers the report reads, the draw, and the questions dropped before the run. 856 answers are the
  pilot's, graded again, and say so in `note`. 28 are of the two questions answered afterwards (ids ending in 158f3a39).
  `documents.json` names each question's document, a FHIR patient by a number.
- `results/dry-run/`, `results/bonus/`, `results/check-2.json`: the other paid stages.
- `results/tune/`: what tuning chose, check 1, recall and the table of every setting.
- `results/held-out-sweep/`: the retrieval scores on the held-out questions.
- `results/questions.jsonl`: the questions of the dry run and the held-out run, with their gold answers, FHIR's left out.
- `results/cost_log.tsv`: every paid call. `results/changes.json`: the changes behind the report's last table.

## Left out

- For FHIR: the questions, the replies and the tool calls' arguments, which can repeat a patient's record. The grades, tokens and
  costs of those rows are here, so every figure can be recomputed. The data is the MIMIC-IV on FHIR demo, under the ODbL v1.0
  (<https://physionet.org/content/mimic-iv-fhir-demo/>).
- The per-question tuning rows (87 MB), the embedding vectors and the documents themselves
  ([eval/corpus/README.md](../../../eval/corpus/README.md) says how to fetch them).
- The 28 rows the two late answers replaced. The local paths in the manifests are shortened.
