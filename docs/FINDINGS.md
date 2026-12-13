# Findings that went against expectation

A running log. Each entry records a result that contradicts common practice, a pre-registered
hypothesis or our own prior, with its numbers and the file they come from. Phases and experiments
add entries as their verdicts land. A later result that qualifies or overturns an entry adds a line
under it; the entry itself is never deleted, so the history of what we believed stays readable.

Entry shape: the claim in one sentence, then Expected, Observed, Scope (where it holds and where it
does not), Source.

Numbers are percentage points (pts) of recall@10 or task success unless stated. "Inert" is P1's
analysis term: the effect sits inside the 3-point margin.

Codes: F1 and the rest number the entries below. P0 to P4 are the research phases, summarised in the [experiments
index](experiments/README.md). W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (see Workload in the
[glossary](CONTEXT.md)): 70 public API descriptions, Stripe, GitHub and Kubernetes, Spotify and TMDB, and 275 small service
descriptions.

---

## F1. Truncating operation units to 512 tokens did not hurt retrieval

- Expected: bge-small's 512-token input limit would cost recall on long operation units.
- Observed: bge-small truncates 67% of W-GURU operation units at 512 tokens yet matches the
  long-context model on them. All four embedders rank the partitions in the same order (Kendall tau 1.0).
- Scope: W-GURU, where recall@10 sits near its ceiling (0.90-0.99), which can hide a difference.
  F7 shows the embedding model matters once configurations are compared, not partitions.
- Source: experiments/phase_0/P0-embed-screen/DECISION.md (Notes).
- Later (2026-12-06): on W-BIG, where recall is far from its ceiling, the long-input model gained nothing: nomic-embed-text-v1.5 at 8,192 tokens scores 0.638 pooled, 1.3 points below bge-small (interval -5.5 to +3.0), though bge-small truncates 49 to 56% of W-BIG's full texts at 512 tokens and nomic 0.2%. Confound: the published ONNX file lacks the model's long-input position scaling, so this is not a clean test of long input. Source: experiments/phase_1/P1-embed-followup/verdict.md (Hypothesis check, and its caveats).

## F2. Finer schema units retrieve worse than schema-blind chunking

- Expected: smaller, schema-aligned units (one per leaf) would be more precise than a generic splitter.
- Observed: leaf units score 9.8 pts below the recursive-json splitter; operation units score 13.3 pts
  above it, and operation+component 13.4 above. Fixed 512-token windows are inert against the splitter.
- Scope: OpenAPI, P1 grid, model A. The gain comes from choosing the right unit, not from following the
  schema as such. That is the question for the generalization phase: can the right unit be derived from the schema?
- Source: experiments/phase_1/P1-retrieval/VERDICT.md, "Level effects against the reference" (model A, partition).
- Later (2026-12-06): the right unit is only partly derivable from the schema. The derive rule picks the component schema, which the adapter guide gives as the case where it is wrong, as the unit on 13 of 24 single OpenAPI 3.0 descriptions, and the Kubernetes CRD mapping needed hand edits. Source: docs/research/generalization/transfer-report.md (Requirement 47; the mapping fields that needed hand edits); docs/ADAPTERS.md (the unit rule, and the shipped mappings).
- Later (2026-12-03): in a CRD's embedded schema, a unit per described field beat schema-blind chunks, 72.5% of questions against 57.0% with the field visible at 8,000 tokens. See F15.

## F3. Hybrid BM25 + dense adds nothing over dense alone on API specs

- Expected: hybrid retrieval beats dense alone, as it does in most published RAG benchmarks, and
  identifier-heavy text (paths, parameter names) favours BM25.
- Observed: hybrid against dense is inert in both analysis models (+0.34 pts model A, -0.15 model B).
  BM25 alone is 10 to 12.6 pts below dense; an identifier-aware tokenizer narrows the gap to 4.4-7.1.
- Scope: workload-dependent. On W-SOC, bm25-default alone scores 0.831, above both the dense lead
  (0.691) and the old hybrid lead (0.777). multi-view.none.hybrid is unmeasured there.
- Source: experiments/phase_1/P1-retrieval/VERDICT.md (Level effects, retriever);
  experiments/phase_1/P1-embed-followup/DECISION.md (W-SOC limit).
- Later (2026-12-06): the shipped hybrid ranking (bge-base, 0.75 dense and 0.25 bm25-ident) gains over dense beyond the margin only on W-SOC, 0.755 against 0.708 over 550 queries, where direct search with no embedder scores 0.763. On W-GURU and W-BIG it is flat to dense (0.927 against 0.929 and 0.728 against 0.722, the targets the recall parity file holds within 0.5 points), and on Postman hybrid stayed below dense (0.9125 against 0.9175 on the derived mapping, 0.9175 against 0.9275 on the hand mapping). The W-SOC and Postman figures were measured again on 2026-12-06 and are the same. Source: docs/research/jsonrag/core-benchmark.md (W-SOC: direct search beside default matching); tests/retriever/test_recall_parity.py; docs/research/generalization/transfer-report.md (Postman); docs/research/jsonrag/measurements.md.

## F4. Breadcrumbs (the unit's path in the document) do not help retrieval

- Expected: prefixing a unit with its location (contextual chunking) improves retrieval.
- Observed: a long breadcrumb against none is inert (-0.52 pts model A, +0.02 model B). On W-REST the
  hybrid lead with a long breadcrumb (0.594) loses to the same cell without one (0.661). The breadcrumb
  survives only in the BM25 text.
- Scope: OpenAPI operation units, which already carry method and path in their own text, so the
  breadcrumb may be redundant. It may matter for families whose units lack self-identifying fields;
  the generalization phase should re-test it.
- Source: experiments/phase_1/P1-retrieval/VERDICT.md (Level effects, breadcrumb; Breadcrumb fallback).
- Later (2026-12-06): on Postman, a format derive was tuned on, the breadcrumb result is inconclusive: against none it is +2.50 points on hybrid (interval -0.50 to +5.50) and +1.00 on dense (-2.00 to +4.00), so a gain above 3 points is not excluded and no gain is not excluded. Measured again on 2026-12-06 with the same figures. Source: docs/research/generalization/transfer-report.md (the findings table, F4 row); docs/research/jsonrag/measurements.md.

## F5. Filtering on structured fields before retrieval lowers recall

- Expected: a filter-first planner (narrow by method, tag or other filterable fields, then rank) is
  a free precision gain; the survey document (docs/research/jsonrag/survey-2026-11-07.md) §11.9 plans one.
- Observed: filter on against off costs 5.9 pts (model A) and 4.4 pts (model B). On the filtered
  cells, 8.8% of decision-set queries lose a gold operation to the filter, against a 2% disqualification line.
- Scope: rule-extracted filters on P1's queries. A model-tier planner (deferred) is untested.
- Source: experiments/phase_1/P1-retrieval/VERDICT.md (Level effects, filter; "Filter false-negative rate").

## F6. The embedding model reorders which retrieval configuration wins

- Expected: a configuration chosen on a cheap embedder transfers to a stronger one.
- Observed: under bge-small the decision rule ranked operation.terse.long.hybrid first (0.877). Under
  text-embedding-3-large it loses to operation.full.none.dense on W-GURU (0.917 against 0.962), while
  multi-view.none.dense holds (0.965). 3-large is 16.2 pts above bge-small on W-BIG pooled.
- Scope: an E x M interaction (embedded text by model). It is why the lead moved in the P1 follow-up.
  Screening on a cheap model needs a re-check on the shipping model.
- Source: experiments/phase_1/P1-retrieval/VERDICT.md ("Embedding re-check");
  experiments/phase_1/P1-embed-followup/DECISION.md.

## F7. Serialization format does not matter; how references are handled does

- Expected: the format the context is rendered in (pretty JSON, minified, unquoted, YAML) changes
  accuracy, and YAML or pretty JSON reads better for models.
- Observed: pretty, unquoted and YAML are equivalent or within about 2 pts of minified JSON on all
  three models. Leaving each reference as a bare pointer, instead of writing its target in place, costs 24 to 53 pts
  of factual accuracy (Gemma -53.3, gpt-oss-20b -26.0, DeepSeek -24.0).
- Scope: P2 assembly, no tool loop: the model cannot follow a pointer, so a pointer is lost content.
  Compare F11, where an agent that can resolve pointers gains from them.
- Source: experiments/phase_2/P2-assembly/results/VERDICT.md (Decision table).

## F8. Giving the agent tools makes it worse than injecting the context

- Expected: an agent that can search, fetch and expand references on demand beats one handed a
  retrieved context once.
- Observed: primary success, pooled over both screen models: implicit (context injected, no tools)
  53.3%, retriever-tool 48.7%, hybrid 48.3%, card+tools 31.7%, explicit (tools only) 26.0%. Explicit
  is 31.3 pts below implicit on DeepSeek and 23.3 on gpt-oss-20b.
- Scope: strict reading of the final reply. Under the repair parser hybrid moves ahead (F9). Explicit
  and card+tools are out under both readings.
- Source: experiments/phase_3/P3-agent/results/VERDICT.md (Decision).
- Later (2026-12-06): under the repaired reading explicit is still eliminated on both screen models, but card+tools is not (DeepSeek -6.0 points against the repaired lead, interval -13.3 to +1.3, unresolved; gpt-oss-20b -36.0, clearly worse), and the pre-registered hypotheses that retriever-tool is the weakest tool cell on multi-operation tasks and that gpt-oss-20b gains less from tools than DeepSeek were not supported. Source: experiments/phase_3/P3-agent/results/VERDICT.md (Second reading; Pre-registered hypotheses 5 and 6).
- Later (2026-12-13): on questions about a document, rather than request plans, the context plus tools beat the context alone: 68.1% against 59.2% right by the judge grade, over 365 questions in six formats. The gain is mostly DeepSeek's (+16.1 points; gpt-oss-20b +1.6). Source: experiments/phase_4/final-comparison/VERDICT.md.

## F9. The reply parser decides which agent design wins

- Expected: the best agent design is a property of the design, not of how its output is read.
- Observed: read strictly, implicit wins; read through a repair parser (extract the JSON from
  surrounding text, close an open bracket, quote a bare placeholder), hybrid wins. Of 2,480 rows that
  fail the strict reading, 359 pass once only their JSON syntax is repaired and 230 more once two
  grader artefacts are fixed. Cells that need no tool loop write clean JSON; tool-calling cells mostly do not.
- Scope: the second reading was written down after the run's results were seen (post hoc on the run's
  rows, fixed in advance for the follow-up's rows). The product has to state which reader it assumes.
- Source: experiments/phase_3/P3-agent/results/VERDICT.md ("Dual verdict"; "Second reading").

## F10. On small specs, retrieval ties pasting the whole spec into the prompt

- Expected: pre-registered hypothesis 8 expected whole-spec to score at least as well as implicit
  under 30k tokens. The broader prior is that retrieval should beat stuffing.
- Observed: whole-spec against implicit is +0.0 pts on DeepSeek (62 tasks) and -9.7 on gpt-oss-20b
  (unresolved, interval [-22.6, +3.2]). Hypothesis 8 is unresolved.
- Scope: specs under 30k tokens only, where whole-spec fits. The case for retrieval rests on large
  specs, where whole-spec does not fit at all. The write-up has to show that regime.
- Source: experiments/phase_3/P3-agent/results/VERDICT.md (Decision table; Pre-registered hypotheses, 8).

## F11. Pointers hurt a reader but help an agent

- Expected: from F7, pointers in place of inlined content lose accuracy.
- Observed: in P3's explicit (tool) arm, explicit-pointers beats explicit by 10.0 pts on DeepSeek
  (interval [+1.3, +18.7]) at slightly fewer tokens per task (12,163 against 12,455). It is unresolved
  on gpt-oss-20b (-2.0).
- Scope: reported, decides nothing; the explicit arm is out (F8). Whether pointers help depends on
  whether the consumer can follow them.
- Source: experiments/phase_3/P3-agent/results/VERDICT.md ("explicit-pointers against explicit").

## F12. Claude's tokenizer counts about 1.58x o200k_base on spec content

- Expected: cost estimates made with o200k_base transfer across providers.
- Observed: the frontier screen cost USD 1.116 against a USD 0.80 estimate, because Claude's tokenizer
  counts about 1.58x o200k_base on this content.
- Scope: practical, for budgeting. Later frontier estimates scale by the ratio.
- Source: experiments/phase_0/P0-llm-frontier/DECISION.md (Notes).

## F13. The library's full dereference renders nothing for any Stripe operation

- Expected: P2's pre-registered hypothesis ("I. Hypotheses" of the card's addendum): "deref-control exceeds 16k tokens at p95
  on Stripe. inline-stub is smaller than deref-control there." That is, the control, a general-purpose library's full
  dereference, would produce renders to measure, and the project's inline policy would be the smaller.
- Observed: all 612 Stripe operations' deref-control renders are over the cap, a render past 2,000,000 nodes that has no text,
  so the hypothesis could not be judged (unresolved: no p95 exists). The inline-stub renders of the same operations are all over
  the 131,072-token line, with a median of 330,599 tokens and a p95 of 365,843 on pretty JSON.
- Scope: Stripe's description, 120 of whose 1,538 component schemas lie on reference cycles. On GitHub and Kubernetes the
  control does render, and inline-stub is the smaller there (p95 15,591 against 24,878 and 46,856 against 118,583 tokens).
  The control also failed on 21 operations of W-BIG and W-GURU. It was a baseline only.
- Source: experiments/phase_2/P2-assembly/results/VERDICT.md (hypothesis 1, the per-document size table, "Baseline defect");
  eval/corpus/README.md (w-big: the 120 of 1,538 schemas on cycles);
  the hypothesis text is in docs/research/jsonrag/experiments.md (the P2 card's addendum, "I. Hypotheses").

## F14. Once both are tuned, schema-aware retrieval ties a text splitter on answers across six formats

- Expected: cutting by the format's own units, which wins on retrieval recall (F2), gives more right answers than a tuned splitter at
  the same token budget.
- Observed: jsonrag tuned 59.2% right, standard tuned 57.9%, +1.2 points, 95% interval -3.9 to +4.9 (judge grade, 365 questions, 82
  documents, two models). Untuned, jsonrag leads by 11.4 points (+3.0 to +19.2).
- Scope: on the four both sides were tuned on (OpenAPI small and large, CRD, CycloneDX) it does win, by 5.9 points (+1.4 to +10.5), reported apart after the results were seen. The
  tie comes from a loss of 15 points on another shipped format; the verdict names it, and its cause has not been traced. With
  tools the lead over all six is 10.1 points (+3.8 to +15.1), most of all on counting and listing.
- Source: experiments/phase_4/final-comparison/VERDICT.md.

## F15. In a CRD, a unit for each described field shows the right field far more often than one unit per CRD version

- Expected: F2 says finer schema units retrieve worse than schema-blind chunking, so one unit per described field should not
  beat chunks.
- Observed: 200 questions over 10 CRDs, each about one field: the field was visible in the assembled context for 72.5% with a
  unit per described field, 57.0% with 224-token chunks, 32.5% with a unit per top-level property and 26.5% with one unit per CRD
  version (8,000 tokens; at 2,000 tokens 71.0%, 54.0%, 19.5% and 3.5%). Described units cannot show a field of a schema with no
  descriptions: 0 of 20 on ApplicationSet.
- Scope: this measures whether the right field is shown, not whether a model's answer is right; no model was called. The
  questions were written by a language model from each field's description, which favours units that embed it. One embedder,
  three projects' CRDs. F2's units were OpenAPI leaves; here the unit is a described field with its children's names.
- Source: docs/research/generalization/transfer-report.md, "Kubernetes CRDs: which unit shows the right field".
