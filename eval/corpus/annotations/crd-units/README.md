# CRD unit questions

The 200 questions and the field list of the CRD unit experiment, which compared four ways to cut a CustomResourceDefinition
into units (the record is in [the transfer report](../../../../docs/research/generalization/transfer-report.md), "Kubernetes
CRDs: which unit shows the right field").

- `fields.jsonl`: one line for each sampled field: its `id`, `stratum`, the `document` (an install file of
  [the lock](../../crd_cyclonedx_sources.lock.json)) and `stream_index` of the CRD in it, `kind`, `version`, JSON `pointer`,
  `path`, `name`, `depth`, `type`, `enum` and `parents`, and `gold`, every pointer that counts as the field: the field itself,
  or any field of the same kind with the same name and description (an undescribed field accepts the fields of its kind whose
  last three names agree, because ApplicationSet repeats one template in every generator). Descriptions are not copied; read
  one at `pointer` in the downloaded file.
- `questions.jsonl`: `id` and `question`, in the order of `fields.jsonl`. A language model wrote each from its field's kind,
  path, type, enum and description, and could not use the field's name or copy four words in a row from the description.

Strata: 50 top-level fields, 70 at depth 3 to 5, 60 deeper and 20 of ApplicationSet, which has no description anywhere. At most
40% come from one CRD. Fetch the three files with `uv run eval/corpus/fetch_unseen.py crd_cyclonedx_sources.lock.json`.
