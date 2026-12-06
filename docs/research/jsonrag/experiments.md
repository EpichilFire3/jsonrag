# Experiment plan: schema-aware retrieval over OpenAPI and Postman

> **Status, 2026-12-06: frozen as the pre-registered plan.** The plan is kept as it was written, because it is the proof that
> each experiment's rules were set before its results. On 2026-12-06 only this header and one status line under each card were
> added. The newest dated entry in the text is the correction of 2026-12-04 in section 5; the cards carry their own dates. In this
> document "paper" and "paper section N" mean the survey document, [survey-2026-11-07.md](survey-2026-11-07.md), not the current
> [paper.md](paper.md). Six cards ran, each as an experiment record under `experiments/` with a summary page under
> `docs/experiments/`; three never ran (their status lines say so). P1-embed-followup ran without a card of its own: it is recorded
> inside the P1-retrieval card's addendum of 2026-11-27 ("P1 follow-up for #51 and #52"), and its record is
> `experiments/phase_1/P1-embed-followup/` with the page `docs/experiments/p1-embed-followup.md`.

Companion to [paper.md](paper.md). Drafted 2026-11-07 by the research run as ten single-question
cards; restructured 2026-11-09 into a screen-then-converge plan. Phase 0 ran on 2026-11-09 (outcomes
in section 2.2, code as it ran in experiments/phase_0/). Every later card still needs Gate 1 (user
approval) before it runs. From phase 1 on, an approved card is built through the ticket pipeline as
research code in experiments/phase_<n>/<card>/, not in a throwaway subrepo (see each card's
Execution section).

There is no code in this repository yet, so every "control" arm is the strongest existing baseline
named in the paper, not current repo code. Reference numbers in square brackets point to the
paper's reference list.

The ten design questions keep the slugs the paper cites (chunk-unit, embed-fields, ref-render,
hybrid-filter, render-format, injection-mode, path-header, enum-guard, postman-normalise,
mvp-store). They are now answered by nine phase cards rather than by ten cards run one after
another. The mapping is in "Questions and cards" below.

---

## 1. Strategy: screen, then converge

### 1.1 Why not one question at a time

The first draft ran each question alone and passed its winner to the next card (chunk unit, then
embedded text, then retriever, then breadcrumb). That is a one-factor-at-a-time chain. It finds the
best design only if the factors do not interact, and the most likely interactions here are
first-order:

- chunk unit x embedding model: a 512-token model truncates long operation units but not leaf
  records, so the model can decide which unit "wins";
- embedded text x retriever and breadcrumb x retriever: identifier-heavy text helps BM25 and may
  dilute dense vectors (paper section 5, [135]);
- reference policy x serialisation x LLM: inlined schemas multiply the overhead of a verbose
  format, and small models lose accuracy on compact notations [53][54][55];
- injection mode x LLM: weaker models decide worse when to call a tool.

### 1.2 Why not the full Cartesian product

Crossing every factor and every level gives tens of thousands of cells, most of them LLM-bound.
Most of those cells cannot change a decision.

### 1.3 The approach

Divergent, then convergent, under a value-of-information rule: run a measurement only when its
outcome could change a decision, and stop widening a dimension when its next level could not.

1. Classify every dimension (section 2): a design factor we choose, an environment factor we do not
   choose but must be robust to, a blocking factor we stratify by, or a separable decision that
   cannot plausibly interact with quality.
2. Split by cost. Retrieval quality needs no LLM: only index-time factors cost anything (each
   combination is re-embedded), and query-time factors are free once embeddings are cached. LLM-bound
   factors (assembly accuracy, agent behaviour) cost per cell.
3. Screen environment factors cheaply first (phase 0). A screen asks whether the factor changes the
   ranking of contrasting design choices, not whether it changes absolute scores. If the ranking is
   stable across buckets, collapse the factor to one level and re-check the final design on a second
   level at the end. If it is unstable, carry the two most divergent levels, never more.
4. Choose levels by maximal marginal relevance. A level stays only if it is expected to behave
   differently from levels already kept, with a stated theoretical reason. A level judged redundant
   is dropped and listed with the reason. A conditional level (for example a short breadcrumb)
   enters only if the extremes around it differ.
5. Where cells are cheap (phase 1, retrieval), cross the design factors fully and estimate main
   effects and two-way interactions. Where cells are expensive (phases 2 and 3), first prune for free
   on token measurements, then spend LLM calls only on the survivors.
6. Converge: carry at most two configurations out of each phase. Confirm on workloads that were not
   used to choose (externally authored benchmarks).
7. Decide separable questions last, one at a time, which is legitimate because they do not interact
   with retrieval quality.

Classical fractional designs (Plackett-Burman, orthogonal arrays) were considered and not used: the
retrieval block is cheap enough to cross fully, the LLM blocks have two or three factors after
screening, fractional designs confound exactly the two-way interactions suspected above, and
conditional factors (embedded text exists only for operation-level units) break their structure.

### 1.4 Questions and cards

| question (slug cited by the paper) | answered by | phase |
|---|---|---|
| (environment) embedding model | P0-embed-screen | 0 |
| (environment) LLM | P0-llm-screen, then P0-llm-frontier | 0 |
| chunk-unit | P1-retrieval | 1 |
| embed-fields | P1-retrieval (non-LLM views); LLM views gated | 1 |
| path-header | P1-retrieval | 1 |
| hybrid-filter | P1-retrieval | 1 |
| ref-render | P2-assembly (pointer+tool variant in P3-agent) | 2 |
| render-format | P2-assembly | 2 |
| injection-mode | P3-agent | 3 |
| enum-guard | P4-enum-guard | 4 |
| postman-normalise | P4-postman-normalise | 4 |
| mvp-store | P4-mvp-store | 4 |

Phases run in order. Within phase 4 the three cards may run in parallel.

---

## 2. Dimensions

### 2.1 Design factors (we choose)

| stage | factor | levels, and why each is there | dropped, and why |
|---|---|---|---|
| index | P partition unit | window-512: fixed 512-token windows over minified JSON (naive floor); recursive-json: LangChain RecursiveJsonSplitter, max_chunk_size 2000, convert_lists True (what practitioners use [90]); operation: one unit per method + path, $refs as pointers, path-level parameters copied in (Pesl endpoint split [21]); operation+component: operation units plus one unit per component schema with typed ref edges, a component hit returns its referencing operations; leaf: one record per JSON leaf with its RFC 9535 Normalized Path, grouped to the owning operation at assembly. The levels span unit granularity from coarse to fine and cover the coherent and incoherent cuts. | llamaindex-leaf ("path words value" lines [96]): same granularity and mechanism as leaf, so it adds no new behaviour |
| index | E embedded text (only for P in operation, operation+component) | terse: method + path + summary; descriptive: service title + method + path + summary + description + parameter names (Pesl relevant fields plus names [21]); full: whole operation minus examples and requestBody (Pesl best single key [21]); multi-view: max score over terse, descriptive and full (Maninger [23]). An ordinal information axis plus the test of whether one key must be chosen. | augmented (LLM questions appended [32]) and summary-key (LLM summary [21]): gated; enter only if an LLM budget exists and the non-LLM views plateau; description augmentation is risky [62] |
| index | H breadcrumb in embedded and BM25 text | none; long (method + path + full pointer + parent titles). Extremes first. | short (method + path): conditional, enters only if none and long differ |
| query | R retriever | bm25-default (naive floor); bm25-ident (identifier-aware tokenizer splitting camelCase, snake_case, kebab-case and path segments [126]); dense (exact cosine); hybrid (dense + bm25-ident by reciprocal rank fusion, constant 60) | none |
| query | F structured pre-filter | off; on (rule-based extraction from the query: HTTP method words, tag names, enum values present in the index, path fragments) | none |
| assembly | X reference policy | deref-control: langchain-core dereference_refs, cycles become {} (known defect, baseline only [90]); pointers: no expansion; inline-stub: full inline, revisits as {"$circular": pointer} [101]; budgeted: one ref level per pass, deepest pass under budget, $circular and $omitted markers [126] | pointer+tool: needs a tool loop, so it is tested in P3-agent as part of the explicit modes |
| assembly | B budget (only for X = budgeted) | 1k, 4k, 16k tokens (log scale) | none |
| assembly | T serialisation | pretty JSON (indent 2); minified JSON; YAML block style (ruamel, YAML 1.2); ts-like (Maninger format [23]); flat-paths ("pointer: value" per leaf); compact (TSCG [63]). All six enter the free token screen; only survivors get accuracy runs. | none at screen time |
| agent | I injection mode | whole-spec (reduce_openapi_spec style [93], specs up to about 30k tokens only); retriever-tool (LangChain create_retriever_tool, one free-text query [90], the practitioner baseline); implicit (before_model middleware injects a spec card plus top-k operations); explicit (typed tools find_operations, get_operation, expand_ref, search_text); hybrid (spec card injected plus the explicit tools) | none |
| agent | G enum guard | none (plain str argument); validate (Literal enum in args_schema, validation error returned to the model [91]); strict (provider grammar-constrained tool use [74]) | retry-mw (ToolRetryMiddleware): same mechanism as validate with a retry wrapper |

### 2.2 Environment factors (we do not choose; screened in phase 0)

| factor | buckets and candidate per bucket | screen |
|---|---|---|
| M embedding model | small open: BAAI/bge-small-en-v1.5 (384 dims, 512-token input); long-context open: nomic-ai/nomic-embed-text-v1.5 (8192-token input; bge-m3 as fallback); code-aware open: jinaai/jina-embeddings-v2-base-code (8192-token input); frontier API: OpenAI text-embedding-3-large via OpenRouter (paid, approved, capped) | P0-embed-screen |
| L LLM | small open: openai/gpt-oss-20b on Groq's free tier (21B MoE, about 3.6B active; Groq has no 7-8B Llama any more); medium open: google/gemma-4-31b-it (dense 31B; OpenRouter, free variant first); large open: DeepSeek and Kimi (cheapest OpenRouter provider that accepts data_collection "deny"; no free variant exists); frontier: a GPT or Claude model, paid, chosen by the user from cost estimates built on the open arms' measured token usage, and run only after approval | P0-llm-screen |

Exact model versions are pinned in each run's record, not here, because hosted catalogues change.

Phase 0 outcome, M (P0-embed-screen, decided 2026-11-09): phase 1 carries BAAI/bge-small-en-v1.5
only, and openai/text-embedding-3-large re-checks the final configuration. Ordered by recall@10,
all four models (bge-small, nomic-embed-text-v1.5, jina-embeddings-v2-base-code,
text-embedding-3-large) rank operation > window-512 > leaf on W-GURU and W-REST (Kendall tau 1.0).
Under MRR, window-512 versus leaf flips on W-REST, but operation is first under every model and
both metrics. Spend: USD 0.63.
Re-scored 2026-11-11 from the cached per-query scores, no new embeddings, on the 200 W-GURU queries
whose document has more than 10 operations (the others score recall@10 = 1.0 under operation for any
ranking; see the P1 card's Addendum 1): the decision stands. operation - leaf and window-512 - leaf
keep their sign under every model; operation - window-512 is inside the margin for bge-small
(-0.7 points), +0.5 to +1.3 for the open long-context and code-aware models and +3.0 for
text-embedding-3-large, so no pair flips beyond the margin. bge-small's operation lead over
window-512 is smaller on large documents than the full-set result suggested, which is consistent with
it truncating two thirds of operation segments; the P1 embedding re-check covers that.

Phase 0 outcome, L (P0-llm-screen, decided 2026-11-09, amended 2026-11-17): phases 2 and 3 carry
three models: deepseek/deepseek-v4.1-flash, google/gemma-4-31b-it and openai/gpt-oss-20b. The C1 effect (inline-stub minus pointers)
had the same sign for every model (+5.0 to +12.5 points) and C2 (compact minus pretty) was flat for the large and
medium models, which sat at 90-97.5 percent validity. gpt-oss-20b did not: its C2 was -7.5 points
(95% CI [-17.5, 0.0], signs conflict across models) and its validity was 70.0 to 82.5 percent. So the spread between models (7.5
points, Kimi versus DeepSeek, p = 0.25) is not a demonstrated difference. The user carried one model
per size class rather than the rule's literal pair (DeepSeek + Kimi). gpt-oss-20b first ran 31 of 40
tasks before Groq's 200,000 tokens per day stopped it. Card addendum 1 completed that arm (40 of 40,
no OpenRouter spend). The addendum rule's outcome is a swap: small diverges from the control by 7.5
points against medium's 5.0 (one task of margin, neither difference significant), which replaces
medium with small. The user decided on 2026-11-17 to keep all three models. Spend: USD 0.29. P0-llm-frontier (Claude Sonnet 5,
reasoning off) agreed on C1 (+5.0) and differed on C2 by one task of 40 (-2.5, under the margin).
The card's rule, set before the run, returned "neither": the carried pair's C2 effects (DeepSeek and
Gemma) were exactly 0, which have no sign to agree with, and the A/A floor was 0, so neither "agree"
nor "diverge" held as written. The user decided it as agreement: the frontier model re-checks only
the final configuration. Spend: USD 1.12; Claude's tokenizer counts about 1.58x o200k_base on this
content. Both runs, as they ran, are in experiments/phase_0/.

### 2.3 Blocking factors (stratified, never screened away)

- Q query style: llm-style versus human-persona style (LLM-authored with the HumanMCP persona method
  [61], not human-validated). Always reported separately, because writers who see the target
  inflate lexical overlap [159], synthetic test collections score systems higher than
  human-written ones [160], and they favour systems built on the model that wrote them [161].
- Z workload and spec size: per workload and per operation-count quartile of W-GURU.

### 2.4 Separable decisions (decided last, one at a time)

- Store (mvp-store): with exact search every store returns the same ids, so the store cannot change
  quality; only latency, size and operational burden differ.
- Postman adapter (postman-normalise): a separate input branch, measured with the winning retrieval
  configuration.
- Enum guard (enum-guard): acts after retrieval on tool arguments; measured with the winning agent
  configuration.

---

## 3. Invariants (every card)

- Corpus: the pinned corpus (section 4), rebuilt by `eval/corpus/` scripts, read-only, verified by
  `verify.py` before and after each run. Corpus files are never committed or redistributed.
- Data routing: the Spotify and TMDB specs and the W-PM Twitter API v2 collection never go to a
  hosted endpoint that may log or train on inputs (section 5). Allowed: this machine, Groq, and
  OpenRouter only with provider routing `{"data_collection": "deny"}` on the request (most ":free"
  endpoints and some cheap providers are excluded by that). W-GURU, W-SOC, W-BIG and the other W-PM
  collections may go anywhere, including free endpoints that log inputs; a card that sends any data
  through OpenRouter without "deny" names the endpoint and states that only openly licensed data
  goes there. Every hosted open-weights model is cited with its model
  licence and follows that licence's naming and attribution rules.
- Spend: free first (Groq free tier, OpenRouter ":free" variants where the data allows); cheap
  open-weights providers only where no free variant exists; paid frontier models only for the
  frontier bucket, and only after the user approves a costed design. Every paid call's cost (the
  `usage.cost` OpenRouter returns) is logged to `costs.tsv` in the experiment's directory; the OpenRouter credit
  balance (`GET /api/v1/credits`) is read before and after each run and both numbers go in the
  verdict. A card states a hard spend cap; the run stops when the logged total reaches it.
- Token accounting: o200k_base via tiktoken for budgets and injected tokens; each LLM's own counter
  additionally where reported per model.
- Exact (brute-force) vector search in every quality run, so approximate-search noise cannot enter
  quality results. Approximate indexes appear only in P4-mvp-store.
- LLM calls at temperature 0, fixed seeds where offered, pinned model versions, a fixed tool-call
  limit of 8.
- Embeddings and LLM responses cached on disk keyed by (model version, input hash) and reused across
  cells and runs.
- One operation-attribution rule for all retrieval cells: a retrieved unit counts for operation X if
  its source span overlaps X's subtree (/paths/<path>/<method>); for window-512 and recursive-json
  the span comes from the chunk's JSON content or character offsets in the minified text; component
  units count for the operations that reference them (transitively); duplicates in the top k count
  once. From P1 on, the transitive clause is replaced for every card by the P1-retrieval card's
  Addendum 1, item B: component content credits no operation.
- Deterministic graders only: schema validators for requests, exact match for ids and pointers.
- Statistics: retrieval is deterministic, so its noise is query sampling; use paired bootstrap
  confidence intervals over queries (10,000 resamples) and paired permutation tests, and report
  effect sizes. LLM cells add an A/A floor by re-running one reference cell. Report per workload and
  per query style, not only means.
- Margins: 3 points recall or MRR; 3 points task success or request validity; 2 percent tokens.
- Budgets default to 5 minutes per run and 60 minutes wall clock unless a card says otherwise; one
  fix attempt per failing arm.
- Out of bounds for every card: production services, printing, logging or copying any secret, paid
  API calls beyond what the card names and caps, any frontier-model call before the user approves
  it, HTTP calls to the real APIs described by the specs, and network access other than package and
  model downloads, the pinned corpora and the endpoints the card names.

---

## 4. Workloads

The corpus is not stored in git. `eval/corpus/` holds the tooling: a README with every source link,
pinned commit, licence and copyright holder; `sources.lock.json` with the raw URL and sha256 of every
fetched file; `SHA256SUMS` for the built data; and our own annotations (queries, gold labels,
effective-auth fixtures, gold corrections). `uv run eval/corpus/fetch.py`, then `build.py`, then
`verify.py` rebuild the corpus into the gitignored `eval/corpus/data/` and check every hash, that
every document parses, that every gold operation exists and that every gold pointer resolves.

| workload | source and pin | licence | docs | operations | queries |
|---|---|---|---|---|---|
| W-REST | RestBench via RestGPT, commit d9901286, as used by Pesl et al. [21] | queries and gold: MIT (RestGPT). Specs: Spotify's and TMDB's own, under their developer terms; fetch-only, never redistributed | 2 | 94 | 157 (benchmark) |
| W-SOC | SOCBench-D [22] via the authors' repository IAAS/SOCBench, commit 88ad5a94 (the DOI copy 10.21227/vdm4-k186 on IEEE DataPort needs a subscription) | MIT | 275 specs in 55 domain directories | 2,750 | 550 (benchmark) |
| W-GURU | 70 OpenAPI documents from APIs.guru [138], commit f04b8d0b: 50 drawn by rank-based operation-count quartiles 13/13/12/12 (seed 20261109) and 20 with 21 to 400 operations added 2026-11-11 (seed 202611113) | open licences only, recorded per document (APIs.guru's CC0 covers only its own contributions, not provider specs) | 70 | 3,823 | 900 (450 llm-style, 450 human-persona style; 180 field-level with a gold pointer; 82 need two operations; the 600 on documents with more than 10 operations are P1's decision set; 176 written by a second author) |
| W-BIG | Stripe spec3.json (commit 6360907c), GitHub api.github.com.json (2f8f80e4), Kubernetes swagger.json (324e2833) [137] | MIT; MIT; Apache-2.0 | 3 | 3,056 | 300 (100 per specification; 150 llm-style, 150 human-persona style; a scale stratum, never decisive) |
| W-PM | 20 public Postman Collection v2.1 files with nested folders, collection variables and inherited auth; plus effective-auth fixtures for every request | MIT, Apache-2.0, BSD-3-Clause, UPL-1.0, per collection (all vendor- or author-owned repositories) | 20 | 1,762 requests | 200 (100 llm-style, 100 human-persona style) |

Notes that bear on validity:

- W-GURU and W-PM queries and gold labels were written by an AI agent (Claude, no LLM API), with
  target operations drawn by seeded random choice before any query text was written. The 2026-11-11
  expansion (ticket #12) added 400 W-GURU and 300 W-BIG queries by the same method; in each W-GURU
  document half of the new slots went to a second author (Qwen3 235B, open weights), gold
  equivalence sets were added for large documents, and every new query as first written went
  through a near-duplicate check and an answerability check by a third model family; flagged
  queries were reviewed by Claude and kept, rewritten or dropped, and dropped slots were refilled by
  Claude. The 35 refills and rewrites had the near-duplicate check again but not the third-family
  check: by the user's ruling an agent review (Claude, not human) stands in for it, and passed 32
  of 35, the 3 failures fixed; a second agent review passed 94 of a stratified 100
  (eval/corpus/README.md, "Expansion 2026-11-11"). "Human-persona
  style" queries are LLM-authored with the HumanMCP persona method [61] and have not been validated
  by people; they must not be described as human-written. To guard against authoring bias, phase 1
  tunes on W-GURU and confirms on W-REST and W-SOC, which other authors wrote, and the model that
  wrote the queries is not the only LLM under test.
- Human-persona queries avoid the specification's vocabulary by design: they test vocabulary
  mismatch between how people ask and how specs name things. Measured 2026-11-11 as the mean share of
  a query's content words that appear in the gold operation's path, operationId or summary:
  human-persona 0.11 (91 of 250 share no content word), llm-style 0.45 (9 percent name an identifier
  outright), and the externally written W-REST 0.35 and W-SOC 0.39. Only the human-persona
  avoidance is by design; as measured, the two styles bracket the external benchmarks. Results are
  reported per style (section 2.3), never pooled into one number that hides this.
- Licence screening: 20 of the first 50 W-GURU documents carried no licence (19) or a copyleft
  licence (1) and were replaced by openly licensed documents from the same size quartiles, drawn by a
  recorded seeded rule, with 200 new queries written the same way.
- Stripe has 120 component schemas on reference cycles, GitHub none, Kubernetes 5.
- Six RestBench gold calls that did not match the spec were corrected and logged.
- In W-SOC a query spans the five services of one domain, so its document is the domain directory;
  116 gold operations share a method and path across services of the same domain.
- No collection in W-PM uses folder-level variables (none found in about 640 candidates).
- Eight W-GURU documents have a single operation, so their queries share one gold operation.
- Task sets for P0-llm-screen and P2-assembly, and for P3-agent (request construction and factual
  questions) are derived from W-GURU queries whose gold operation has required parameters or a
  request body; P3-agent's redesigned card draws its tasks from W-GURU and W-BIG, including about 80 new W-BIG tasks. The 200 enum queries of P4-enum-guard are built from spec enum sets before that run.

---

## 5. Resources

Local machine: 12 CPU cores, about 7 GB RAM (about 3 GB free), no GPU, no Docker. Hosted services
for the rest (check current limits and prices before each run; they change often). Credentials are
in ~/.config/jsonrag/keys.env (mode 600): GROQ_API_KEY, KAGGLE_API_TOKEN,
OPENROUTER_API_KEY. There is no Gemini key.

- Public does not mean licensed, and many hosted endpoints log or train on inputs. So the Spotify
  and TMDB specs (their terms restrict copying and AI ingestion) and the Twitter API v2 collection in
  W-PM (it contains real tweets, which are personal data) go only to this machine, to Groq, or to
  OpenRouter with data_collection "deny" (section 3).
- Groq free tier: the small open floor (gpt-oss-20b) and other free open-weights models.
- OpenRouter: about USD 10 of credit for the whole plan. Open-weights models with no free variant
  (DeepSeek, Kimi) at the cheapest provider that accepts data_collection "deny"; ":free" variants
  where the data allows; paid frontier models only after the user approves a costed design (the
  frontier embedding arm of P0-embed-screen is approved; frontier LLM calls are not yet).
- Kaggle notebooks (GPU), driven from this machine with the Kaggle CLI (auth: the KAGGLE_API_TOKEN
  environment variable), for open embedding models. GPU and internet in a kernel need a
  phone-verified account; an unverified account's kernel runs silently on CPU with no network.
  Only openly licensed W-GURU content is uploaded; W-REST and W-PM content never leaves the machine.
  (Correction, 2026-12-04: the first experiment, the phase 0 embedding screen (P0-embed-screen, 2026-11-09), cut the
  text of both the Spotify and the TMDB files into pieces and embedded it through a hosted service with data collection
  turned off.)

---

## 6. Cards

# Experiment: Does the embedding model change which chunk unit wins?

Slug: P0-embed-screen
Status: ran. Record `experiments/phase_0/P0-embed-screen/`; summary page `docs/experiments/p0-embed-screen.md`.
Mode: implementation
Caller: research, paper.md section 13; experiments.md section 1
Drafted: 2026-11-09

## Question

Decide whether phase 1 runs with one embedding model or two. If the ranking of contrasting chunk
units is the same under every model bucket, phase 1 uses the small open model and the final
configuration is re-checked on the frontier model. Otherwise phase 1 carries two models.

## What varies

The environment factor M (section 2.2), crossed with three probe partitions that span unit size.

## Arms

- control: bge-small-en-v1.5 (fastembed, ONNX, CPU).
- naive: none separate; the control is the cheapest model.
- long-context: nomic-embed-text-v1.5 with its search_document / search_query prefixes (bge-m3 if
  it fails to run).
- code-aware: jina-embeddings-v2-base-code.
- frontier: openai/text-embedding-3-large through OpenRouter with `provider: {"data_collection":
  "deny"}` (it routes to OpenAI; checked 2026-11-09), full 3072 dimensions, on both workloads.

Each model indexes three probe partitions: window-512, operation (E = full), leaf, on both
workloads. 12 (model, partition) indexes per workload.

## Held fixed

Dense exact cosine; H = none; k in {5, 10, 20}; workloads W-REST and W-GURU for every arm (both
query styles reported separately). The partitioner output is byte-identical across models (hash
checked).

Window size: window-512 is cut in o200k_base tokens at the largest size W, in steps of 32, for which
at most 5 percent of W-GURU windows exceed 512 tokens in the bge-small-en-v1.5 tokenizer. W is
measured once before any embedding and recorded; the partition keeps its name.

Input cap: every model truncates at its own limit or 2,048 tokens, whichever is lower. Truncation
rates are reported at 512 and 2,048 tokens per (model, partition).

## Compute

- W-GURU: embedded on a Kaggle notebook GPU driven from this machine with the Kaggle CLI, run as
  `uvx --from kaggle==2.2.5 --with six kaggle` (2.2.5 imports six without declaring it). Auth is the
  KAGGLE_API_TOKEN environment variable, exported from keys.env into the CLI's environment only;
  there is no kaggle.json and none is written. Unit texts go up as a private Kaggle dataset; a
  private kernel (metadata `enable_gpu: true`, `enable_internet: true`) embeds them with pinned model
  revisions; the vectors come back as kernel output and are cached in the subrepo. The dataset and
  kernel are deleted once the vectors are verified (one vector of the right dimension per unit id).
- GPU precondition: before uploading anything, push a smoke kernel that prints
  `torch.cuda.is_available()` and fetches one Hugging Face model card. Kaggle runs an unverified
  account's kernel on CPU with no network and says nothing, so if either check fails, stop and report
  it; do not fall back to CPU for W-GURU.
- W-REST: embedded locally on CPU, because the Spotify and TMDB specs never leave this machine
  (94 operations; about 97 minutes for the three models at the measured throughput). This may run in
  parallel with the Kaggle job.
  (Correction, 2026-12-04: the first experiment, the phase 0 embedding screen (P0-embed-screen, 2026-11-09), cut the
  text of both files into pieces and embedded it through a hosted service with data collection turned off.)
- Equivalence check: a 200-unit W-GURU sample is embedded both locally and on Kaggle with the same
  model revision and pooling; per-unit cosine similarity must be at least 0.999 (fp16 versus fp32
  tolerance), or the run stops and reports it.
- Frontier arm: embedded from this machine through the OpenRouter embeddings endpoint, batched,
  responses cached. If a request returns no eligible provider under "deny", the arm runs on W-GURU
  only (no "deny" needed there) and the verdict says so; W-REST never goes without "deny".

## Measured

Performance: recall@10 and MRR per (model, partition); the order of the three partitions per model;
Kendall tau between models' orders; per-query hit agreement between models; truncation rate per
(model, partition).
Support: none for the open arms (pinned revisions); for the frontier arm, the provider OpenRouter
routed to and any rate limit met.
Cost: frontier arm tokens and USD from the logged `usage.cost`; credit balance before and after.
Complexity: none (no design code varies).
Feel, judged, tiebreak only: none.

## Correctness

Every pointer resolves; the union of units covers every operation; identical unit sets across
models.

## Hypothesis

bge-small penalises operation units relative to long-context models because of truncation; the
order of window-512 and leaf is stable; the frontier model has higher absolute recall but the same
order.

## Decision rule

- Stable means: on W-GURU and on W-REST, under every model that ran on that workload, every pair of
  probe partitions whose difference exceeds the margin keeps the same sign.
- Stable: carry bge-small-en-v1.5 only.
- Unstable: carry bge-small-en-v1.5 plus the model whose order disagrees most with it (largest
  Kendall distance on W-GURU; tie goes to higher absolute recall@10). Never more than two.

## Spend

Frontier arm only. Estimate: about 4.1M tokens for W-GURU and 1.1M for W-REST (the open models'
tokenizer counts scaled by the BPE-to-WordPiece ratio measured on jina, about 0.6), so about
USD 0.70 at USD 0.13 per million tokens. Hard cap: USD 1.50 of logged cost. Embed W-GURU's
window-512 and operation units first and project the total from their logged cost; if the
projection exceeds the cap, stop the arm and report it.

## Budget

Index builds are one-time and are not runs; each must finish within 45 minutes, on Kaggle, locally
or through the API. Scoring runs: 5 minutes each. Total: 240 minutes wall clock, at most 4 hours of
Kaggle GPU quota, spend cap above.

## Out of bounds

Default (section 3). Kaggle datasets and kernels are private and contain only W-GURU unit texts; no
W-REST or W-PM content is uploaded to Kaggle. No LLM call.

## Addendum 1 (2026-11-09, after the run)

The card measured recall@10 and MRR but did not say which metric orders the partitions. The
harness ordered by recall@10 from run 1 onward, and the Gate 2 decision accepted that: recall@10
is the order key, as run. MRR is reported, not decisive.

---

# Experiment: Do LLMs of different capability respond to assembly choices the same way?

Slug: P0-llm-screen
Status: ran. Record `experiments/phase_0/P0-llm-screen/`; summary page `docs/experiments/p0-llm-screen.md`.
Mode: implementation
Caller: research, paper.md section 13; experiments.md section 1
Drafted: 2026-11-09

## Question

Decide whether phases 2 and 3 run with one LLM or two. If the effect of the reference policy and of
the serialisation has the same sign and similar size across the open buckets, one model is carried,
and the frontier model re-checks the final configuration later (frontier arm, below).

## What varies

The environment factor L (section 2.2), crossed with two contrasts: C1 reference policy (pointers
versus inline-stub, both minified JSON) and C2 serialisation (pretty JSON versus compact, both
inline-stub).

## Arms

Model ids are those current on 2026-11-09; the run pins the exact id and provider it used.

- control: large, DeepSeek, deepseek/deepseek-v4.1-flash on OpenRouter.
- naive: none separate.
- kimi: large, moonshotai/kimi-k2.6 on OpenRouter (kimi-k3 excluded: USD 16 per million output
  tokens).
- medium: google/gemma-4-31b-it on OpenRouter. The ":free" variant if it sustains the 5-task dry
  run without a persistent 429 (its pool was rate-limited upstream on 2026-11-09); otherwise the paid
  variant with "deny" for the whole arm. One endpoint per arm, never mixed; if the free variant fails
  mid-arm, the arm restarts on the paid one.
- small: openai/gpt-oss-20b on Groq's free tier, reasoning_effort "low". The capability floor:
  without it the screen cannot see an effect that only weaker models show (the C2 hypothesis below).
- frontier: not run in this dispatch (see "Frontier arm, after this verdict").

Routing: OpenRouter requests to paid endpoints carry `provider: {"data_collection": "deny", "sort":
"price"}`; the gemma ":free" endpoint is used without "deny", which is allowed because only W-GURU
content is sent. Every OpenRouter request carries `usage: {"include": true}`. Reasoning is disabled,
or set to the lowest effort the model allows, for every arm; max output 1,024 tokens; reasoning
tokens count toward cost.

Cells: 4 models x 4 renders (pointers-minified, stub-minified, stub-pretty, stub-compact) x 40
request-construction tasks = 640 calls, plus an A/A floor per model (the stub-minified cell re-run
with the response cache bypassed, 40 calls per model): 800 calls in all.

## Held fixed

The 40 tasks (W-GURU only, drawn by seed from the 172 single-operation llm-style queries whose gold
operation has required parameters or a request body, restricted to those whose largest render,
stub-pretty, is at most 6,000 o200k_base tokens: Groq's free tier allows 8,000 tokens per minute, so
a larger request cannot run on the small arm) and their rendered operations; the prompt template;
temperature 0. The size restriction is reported as a caveat: the screen says nothing about very
large operations.

## Measured

Performance: schema-valid request rate (the planned request validates against the operation and
hits the gold method and path); the C1 and C2 effects per model with paired bootstrap intervals.
Support: rate limits met, provider chosen under data_collection "deny", model availability.
Cost: USD per arm from the logged `usage.cost`, and the credit balance before and after.
Token usage, for pricing the frontier arm: per arm and per render, mean and p90 input, output and
reasoning tokens per call, and the share of calls that hit the 1,024-token output cap.
Complexity: none.
Feel, judged, tiebreak only: none.

## Correctness

The grader validates against the source operation schema; renders are those of P2-assembly's
definitions. An unparseable response counts as invalid and is not retried.

## Hypothesis

C1 favours inline-stub for every model; C2 costs the small model accuracy, the medium model less,
and the large ones none (Notation Matters [55]); DeepSeek and Kimi agree with each other.

## Decision rule

- Stable means: the C1 and C2 effects have the same sign in every bucket that ran and differ by no
  more than the margin.
- Stable: carry one model, the cheapest per task among the large open models, and re-check the final
  configuration on the frontier bucket once it is approved.
- Unstable: carry the control plus the bucket that diverges most from it (largest absolute
  difference in the C1 or C2 effect). Never more than two.
- If the Groq daily limit stops the small arm, report it as partial, apply the rule to the arms that
  finished, and say what the small arm would add.

## Spend

Estimate from the corpus (o200k_base): rendered operations average 495 tokens as pointers, 1,856
as stub-minified and 2,683 as stub-pretty, so about 2,100 input tokens per call with the prompt.
Per model (200 calls, about 0.42M input and at most 0.12M output tokens): DeepSeek about
USD 0.06-0.15, Kimi about USD 0.60-0.75, Gemma free (paid fallback about USD 0.13), small (Groq)
free. Total about USD 1.00 (an upper bound: the size restriction lowers the averages). Hard cap:
USD 2.00 of logged cost. A 5-task dry run per model comes first; if it projects more than the cap,
stop and report.

## Frontier arm, after this verdict

Not run here. The user chooses the frontier model (a GPT or Claude model) from cost estimates built
on the token usage this run measures, and approves it before a follow-up card runs the same 200
calls on it. Drafting estimate, to be replaced by the measured one: openai/gpt-6.1-sol or
anthropic/claude-sonnet-5.5 (USD 2 in / USD 10 out per million) about USD 2-3; batch variants about
USD 1; openai/gpt-6.1-terra about USD 1.

## Budget

120 minutes wall clock (the small arm is throttled to 8,000 tokens per minute, about 60 minutes for
its 200 calls; the other arms run alongside it); spend cap above.

## Out of bounds

Default (section 3). No frontier call. Only W-GURU content is sent anywhere.

---

# Experiment: Does a frontier model respond to assembly choices the way the carried open models do?

Slug: P0-llm-frontier
Status: ran. Record `experiments/phase_0/P0-llm-frontier/`; summary page `docs/experiments/p0-llm-frontier.md`.
Mode: implementation
Caller: follow-up of P0-llm-screen (record experiments/phase_0/P0-llm-screen/verdict.md)
Drafted: 2026-11-09

## Question

Check the frontier bucket against the two models carried from P0-llm-screen (DeepSeek V4.1 Flash,
Gemma 4 31B). If its C1 and C2 effects agree in sign with theirs, phases 2 and 3 proceed with the
carried pair and the frontier model re-checks only the final configuration. If a sign flips beyond
the noise floor, the user decides whether the frontier model joins phases 2 and 3.

## What varies

The environment factor L, frontier bucket only, on the same two contrasts as P0-llm-screen.

## Arms

- control: the carried pair's P0-llm-screen measurements, read (not re-run) from
  experiments/phase_0/P0-llm-screen/runs/control.tsv (DeepSeek) and
  runs/medium.tsv (Gemma).
- naive: none separate.
- frontier: anthropic/claude-sonnet-5 through OpenRouter, `provider: {"data_collection": "deny"}`,
  `usage: {"include": true}`, reasoning effort "none", max output 1,024 tokens. (claude-sonnet-5.5
  was the first choice; OpenRouter makes reasoning mandatory for it, which the 2026-11-09 run hit on
  its first call, so the card moved to the newest Sonnet whose reasoning can be off.) No endpoint of this model
  accepts a temperature, so OpenRouter drops the harness's temperature 0 and the model samples at its
  default; the A/A cell measures that noise, and the verdict states the departure from section 3.

Cells: 40 tasks x 5 calls (4 renders + the stub-minified A/A repeat) = 200 calls, one pass.

## Held fixed

The harness, copied verbatim from experiments/phase_0/P0-llm-screen/harness at its tag
`harness-lock` (recorded in that experiment's PROVENANCE.md; `git archive harness-lock harness/` in its own repository), including tasks.json (sha256 must match the
source), the prompt template, the renders and the grader. New files may be added beside the copy
(arms/frontier/arm.json, a spend-cap launcher, the agree/diverge comparison) but no copied file
changes.

## Measured

Performance: validity per render; C1 and C2 with paired bootstrap intervals (10,000 resamples) and
the sign-flip test; the frontier's C1 and C2 minus each carried arm's, paired by task.
Support: the provider OpenRouter routed to; rate limits met.
Cost: USD from the logged `usage.cost`; credit balance before and after.
Token usage: mean and p90 input and output tokens per call, per render.
Complexity: none.
Feel, judged, tiebreak only: none.

## Correctness

The copied harness's selftest passes; tasks.json matches the source byte for byte.

## Hypothesis

Validity near the ceiling (95 percent or more); C1 positive, C2 flat, the same signs as the carried
pair.

## Decision rule

- Agree: for C1 and for C2, the frontier's effect has the sign of both carried arms' effects, or lies
  within the A/A floor of zero.
- Diverge: the frontier's effect is opposite in sign to both carried arms' and larger than the
  3-point margin. Report it; the carry decision goes back to the user.
- This run recommends no design; it reports agree or diverge. No replay (one pass, as approved).

## Spend

200 calls x about 1,235 input and 150 output tokens at USD 2 / 10 per million: about USD 0.80. Hard
cap: USD 1.50 of logged cost. A 5-task dry run first; if it projects more than the cap, stop and
report.

## Budget

30 minutes wall clock; spend cap above.

## Out of bounds

Default (section 3). Only W-GURU content is sent. No model other than the frontier arm is called.

---

# Experiment: Which retrieval configuration gives the best operation recall per injected token?

Slug: P1-retrieval
Status: ran. Record `experiments/phase_1/P1-retrieval/`; summary page `docs/experiments/p1-retrieval.md`.
Mode: implementation
Caller: research, paper.md sections 5, 11.2 and 11.3; answers chunk-unit, embed-fields,
path-header and hybrid-filter
Drafted: 2026-11-07 as four cards; merged 2026-11-09

## Question

Decide the partition unit, the embedded text, the breadcrumb and the retriever of the MVP together,
and learn which of them matter and which interact. The answer fixes what the partitioner emits,
which fields the dense index reads, whether a BM25 index and a filter planner are needed, and
whether units carry a breadcrumb.

## What varies

Design factors P, E, H, R and F (section 2.1). The components are five partitioners, four
embedded-text builders, a breadcrumb toggle, four retrievers and a filter toggle; a cell is one
combination of components inside one harness.

## Arms

Index builds: 22, under the one carried embedding model (bge-small-en-v1.5).
- window-512, recursive-json, leaf, each with H in {none, long}: 6.
- operation and operation+component, each with E in {terse, descriptive, full, multi-view} and H in
  {none, long}: 16.
Query configurations per index: 7 (bm25-default with F off; bm25-ident, dense and hybrid, each with
F off and on).
Cells: 154.
Conditional: if H none and long differ outside the margin, add H = short for the affected cells.
Control cell: recursive-json + dense + F off + H none. Naive cell: window-512 + dense.

## Held fixed

Embedding model: BAAI/bge-small-en-v1.5 (512-token input), carried from P0-embed-screen; exact
search; the attribution rule; k in {5, 10, 20}; injected tokens counted at k = 10. Tuning workload:
W-GURU (both styles separately). Confirmation workloads: W-REST and W-SOC, used only to confirm.

Window size: as in P0-embed-screen, window-512 is cut in o200k_base tokens at the largest size W, in
steps of 32, for which at most 5 percent of W-GURU windows exceed 512 tokens in the bge-small-en-v1.5
tokenizer; the partition keeps its name. P0 measured W = 224 (a 512-token o200k_base window is 525
to 1,101 bge tokens, and bge-small truncated 98-100 percent of them). recursive-json uses the same W
as its maximum chunk size, so neither baseline is cut off by the model.

Size bound: off. Segments are embedded raw and the model truncates at 512 tokens; P0 measured that
bge-small truncates 66.6 percent of W-GURU and 38.3 percent of W-REST operation segments (E = full,
H = none) and found no penalty to operation against long-context models. The size bound becomes a
later sweep on the P1 winner. The embedding re-check (Decision rule) covers what P0 did not test:
embedded text and breadcrumb compete for the same 512 tokens.

## Measured

Performance: operation-level recall@k and MRR; tokens injected at k = 10; recall@10 per 1k injected
tokens; pointer recall on the 100 W-GURU field-level queries; p50 and p95 query latency per
retriever; filter false-negative rate; truncation rate per (partition, embedded text, breadcrumb),
counted in the embedding model's own tokenizer with special tokens and any prefix included (o200k_base
counts cannot show it).
Analysis: mixed-effects logistic regression of hit@10 on the factors and all two-way interactions,
with query (and document) as random effects. A factor or level is inert when its effect interval
lies inside the margin.
Support: maintenance of the BM25 library and splitters (matrix.md).
Complexity: lines of code per component; new dependencies; number of indexes required.
Feel, judged, tiebreak only: maintainability.

## Correctness

Every emitted pointer resolves (RFC 6901) and the union of units covers every operation; for
window-512 and recursive-json the hit carries the minimal set of pointers the chunk's content covers
(not the deepest node containing the chunk, which for a window straddling two operations is /paths
and would credit every operation);
breadcrumbs match the unit pointer exactly; every returned id exists; the filter excludes the gold
operation on under 2 percent of queries that contain no filterable term.

## Hypothesis

- operation+component wins recall per token on W-GURU; operation ties it on W-REST, where specs are
  small; leaf wins pointer recall on field-level questions but loses operation recall;
  window-512 and recursive-json are last on precision, as Pesl et al. found for naive chunking [21].
- multi-view beats full by 3-10 points on human-style queries; terse loses on long operations.
- bm25-ident is competitive on queries naming paths or identifiers; hybrid with filters wins on
  human-style queries; bm25-default loses.
- breadcrumbs help BM25 and are neutral to slightly negative for dense on short units.
- the strongest interactions are P x E and H x R.

## Decision rule

- Disqualified: correctness failures, including a filter false-negative rate above 2 percent; any
  retriever with p95 latency above 200 ms.
- Primary: recall@10 per 1k injected tokens among cells whose recall@10 is within the margin of the
  best cell; then recall@5 on human-style queries; then complexity (fewer indexes, no breadcrumb,
  one view, dense-only, in that order of preference).
- Carry at most two configurations into phases 2 and 3.
- Confirmation: on W-REST and W-SOC the carried configurations must beat or tie the control cell
  and operation + full + dense. If the order flips on confirmation, report it and carry both.
- Breadcrumb fallback: if no H value beats or ties none on confirmation, use none for the dense text
  and keep the breadcrumb only in the BM25 field.
- Embedding re-check: P0-embed-screen screened partitions under one embedded text, so the decision to
  carry one model does not cover E or H. Re-embed on W-GURU and W-REST under
  openai/text-embedding-3-large: the carried configurations, the best cell with E = full and the best
  cell with H = long (dense retrieval, F as carried). If under text-embedding-3-large a carried E or H
  level loses to the alternative beyond the margin, the verdict reports an E x M or H x M interaction
  and Gate 2 decides whether the affected factor is rerun with a second model.

## Spend

Everything except the embedding re-check is free: bge-small runs on this machine and on a Kaggle GPU.
The re-check calls text-embedding-3-large through OpenRouter with data_collection "deny" on every
request (W-REST is restricted). Hard cap USD 2.00. A dry run on the first configuration projects the
total before the rest; every call's cost goes to costs.tsv and the credit balance is read before and
after. Frontier embeddings are released by the user under their cap (P0: USD 0.63 for three
partitions of both workloads).

## Execution

Gate 1: the user approves this card. The build goes through the ticket pipeline (/to-tickets,
/implement, /ship) as research code in experiments/phase_1/P1-retrieval/, against the base package's
provisional Protocols. A recorded run starts from a clean tree at a commit reachable from
development and writes its results and VERDICT.md there; a --scratch run writes neither. Gate 2: the
user rules on VERDICT.md.

## Budget

240 minutes wall clock; embedding builds may run on a Kaggle or Colab GPU (open data class workloads
only); one fix per failing component.

## Out of bounds

Default (section 3). This card exceeds the `experiment` skill's usual two to five arms: its arms
are components, and its cells are combinations evaluated by one harness.

## Addendum 1 (2026-11-11, before Gate 1)

Changes the user accepted on 2026-11-11 after reviewing the card against phase 0's data. Each states
what changes and why. Where this addendum and the text above differ, this addendum wins.

### A. Retrieval scope

What: a query searches only the segments and chunks of its own `doc`: one file, or for W-SOC the
domain directory whose five service files are searched together. An operation is identified by
(document file, method, path); W-SOC gold comes from `gold_ops_resolved.jsonl`, and a hit counts
when its file is one of the gold operation's candidate files (110 of 2,484 W-SOC gold operations name
two or three, because the benchmark labels method and path only).
Why: the card never stated the scope. Phase 0 searched within the query's document and the paper's
MVP indexes one document at a time; in W-SOC, 116 gold operations repeat a method and path across
services of one domain, so method and path alone cannot attribute a hit.

### B. Operation attribution (replaces section 3's transitive component clause from P1 on)

What: section 3's overlap rule stands: a hit counts for operation X when its covered pointers
overlap X's own subtree (/paths/<path>/<method>), so a window or chunk straddling two operations
counts for both. What changes is the transitive clause: content under /components (or 2.0's
definitions, parameters and responses) credits no operation, for every partition; it still counts
for pointer recall on the field-level queries. The operation+component partition implements what section 2.1 says it
does: when its ranked list reaches a component segment, the operations that reference that
component enter the result list, ordered by their own score and skipping operations already
listed; they take rank slots up to k, and their tokens count as injected tokens.
Why: under the transitive rule a hit on a widely referenced schema credits every operation that uses
it, while only the schema's tokens are counted. Measured on the 200 W-GURU queries whose document has
more than 10 operations: a ranker that ignores the query and returns the 10 most-referenced
components scores recall@10 0.985 under operation+component, against 0.383 for an arbitrary list of
10 operations; 38 of 50 W-GURU documents have a component referenced by at least 80 percent of their
operations. The credit goes only to partitions that emit component-only content, so it does not
cancel between cells, and it would favour this card's predicted winner without retrieving anything.
Phase 0 used the transitive rule but had no component units, so its results are unaffected. A
with-and-without comparison is not reported: there is no earlier component result to compare with.

### C. Analysis (replaces "Analysis" under Measured)

What:
- Two pre-registered models, each estimable by construction. Model A: all cells, hit@10 ~ (P + H +
  R + F)^2 + style + author + (1 | query) + (1 | document), embedded text excluded. Model B: the
  operation and operation+component cells only, hit@10 ~ (P + E + H + R + F)^2 + style + author +
  (1 | query) + (1 | document). style (llm, human) and author (Claude, second author) are
  main-effect covariates only; results are still reported per style, as section 2.3 requires.
- Data: the decision query set (item D).
- Effects reported on the recall scale: the average marginal effect of each level against its
  reference, with a 95 percent interval, from emmeans. A factor or level is inert when that interval
  lies within the margin (3 points).
- Fit procedure, fixed in advance, each step and its outcome reported: (1) lme4::glmer with the
  bobyqa optimizer and maxfun = 100,000; (2) on any convergence or singularity warning, refit with
  lme4::allFit across the available optimizers and accept when the fixed effects agree to within
  0.01 on the log-odds scale; (3) otherwise drop the document random effect and repeat (1)-(2);
  (4) otherwise the paired bootstrap over queries the invariants require (10,000 resamples) gives
  each factor's marginal contrast, and no interaction is claimed. VERDICT.md names the step that
  produced every factor claim.
- The analysis reads only the committed result tables and can be rerun on its own; R, lme4 and
  emmeans versions go in the run manifest.
- The decision rule does not use the regression, so a failed fit never blocks the verdict; it limits
  what the verdict may claim about which factors matter and interact.
Why: as first written, "all two-way interactions" was not estimable, because embedded text exists
only for two of the five partitions; a timing run on synthetic data at the card's size (77,000 rows)
dropped 20 coefficients, and which ones depends on column order. Near the recall ceiling the logistic
fit separates, and the inert criterion compared a log-odds interval with a margin in recall points.
The fit took 18 minutes and warned that bobyqa's default evaluation limit was too low for 57
coefficients.

### D. Decision query set, scale stratum and pooled scope

What:
- Decision set. The decision rule and the analysis (item C) use the W-GURU queries whose document
  has more than 10 operations; the other W-GURU queries are reported, never decisive. The set grows
  rather than shrinks (ticket #12): 10 more queries on each of the 20 W-GURU documents with more than
  10 operations, and 20 new licence-screened APIs.guru documents with more than 20 operations (and at
  most 400) with 10 queries each, both drawn by recorded seeded rules before any text was written,
  in the same two styles. About 600 decision queries over 40 documents.
- Gold equivalence sets. For every query on a document with more than 10 operations, and every W-BIG
  query, the operations that answer it equally well are listed under a written rule (same action on
  the same resource, differing only in scope, variant or representation); a gold operation counts as
  retrieved when it or an equivalent is. The full-set measure for multi-operation queries (every gold
  operation, or an equivalent, in the top k) is reported beside recall.
- Second author. Half of the new W-GURU slots in each document are written by a second model family
  (open weights, neither Claude nor an LLM under test in phases 2 and 3), assigned by a seeded rule;
  the author is recorded per query and enters models A and B as the covariate item C names.
- Validation before the run. Near-duplicate queries (embedding cosine 0.8 or more) are resolved; a
  model of a third family that does not see the gold checks answerability; each flagged query is
  reviewed by the validating agent and kept, given an equivalent, rewritten (Claude-authored only)
  or dropped (second author only), every outcome logged in the corpus's validation.jsonl. A query
  rewritten or refilled after that check gets the near-duplicate check and an agent review instead of
  a second third-family pass (the user's ruling, 2026-11-11). An independent agent review (Claude,
  reading the specifications) checks a seeded,
  stratified sample of 100 queries and reports a pass rate with a 95 percent Wilson interval. No
  query is human-validated, and the paper says so.
- Overlap reporting. Every query carries its content-word overlap with the gold operation (bins 0 to
  0.2, 0.2 to 0.5, above 0.5) and an identifier flag; recall is reported per bin, so the intended
  vocabulary gap of the human-persona style stays visible.
- Scale stratum. 100 queries on each W-BIG specification (Stripe, GitHub, Kubernetes), written by the
  same method. The confirmation configurations (the carried ones, the control cell and operation +
  full + dense) run on W-BIG and are reported per specification; W-BIG is not decisive, because
  the same author wrote it.
- Pooled scope, a secondary condition. The confirmation configurations also retrieve over the union
  of all W-GURU documents and over the union of the three W-BIG specifications, and over seeded pools
  of 1, 10 and 30 W-GURU documents that include the query's own, giving recall against pool size. A
  hit from another document never counts. Not decisive.
- Spend: the embedding re-check also covers W-BIG for the carried configurations when the dry run
  projects the total within the cap; otherwise the W-BIG part is skipped and reported. Hard cap
  USD 2.50 (was 2.00). The corpus-side calls under ticket #12 (second author, answerability) spent
  USD 0.31 without the user's explicit permission; from 2026-11-11 the OpenRouter credit is for
  experiment runs only, and setup work uses free tiers or in-session agents.
Why: Phase 0's intervals on the 200 decision queries put the smallest detectable paired difference at
about 6 points; the card's claims of inertness within 3 points need far more. Queries cluster within
documents, so new documents buy more power than more queries per document; at about 600 queries the
detectable difference is about 3.7 points, ignoring clustering. The user wants results that hold at
large scale, which no W-GURU document shows; W-BIG and the pooled scope do. Equivalence sets stop
large documents from penalising a correct but undrawn operation. A second author and the validation
steps answer the objection that one model wrote the test set.

## Addendum 2 (2026-11-18, before the recorded run)

Changes the user accepted on 2026-11-17 and 2026-11-18, after Gate 1 and before the recorded run. Each
states what changes and why. Where this addendum and the text above differ, this addendum wins.

### A. Run budget

What: 720 minutes wall clock (was 240).
Why: the budget sets only the analysis timeout, the lesser of 4 hours and what remains of the budget.
At 240 minutes a slow run would reach the analysis with too little time left and record no verdict.
The user's instruction of 2026-11-17: "raise the budget minutes please, don't fail a slow task right
at the end".

### B. Re-check hard cap

What: USD 4.00 (was USD 2.50, Addendum 1 D).
Why: a re-check that carries a leaf configuration projects about USD 3.2, over the old cap, and the run
would stop before its analysis. The user approved the raise on 2026-11-17 ("credit: approve upto $4").
It stays a hard cap.

### C. Latency limit

What: a retriever whose worst p95 query latency is above 250 ms is disqualified (was 200 ms, Decision
rule).
Why: the user's decision of 2026-11-18: latency should not be a bar, especially not at p95.
Disclosure: this value was set after seeing data. The void first attempt (item E) measured hybrid at
212 ms in its slowest cell, leaf + H none + F off, and the 200 ms limit disqualified hybrid in every
cell. Before that attempt the user had allowed 350 ms if the latency proved genuine; a scratch run of
sampled cells, none of them on the leaf partition, found no genuine cause and the limit stayed at
200 ms. The attempt wrote no recall figures, but its log showed which configurations the grid carried
without hybrid (item E).

### D. Filter false-negative rate

What: the rate that decides is taken over the decision-set queries: the share for which, after the
rerun rule, some gold operation is outside the candidate set and none of its listed equivalents remains
in it. A filter-on cell above 2 percent is disqualified. The literal reading of Correctness, queries
that contain no filterable term, is reported beside it; it is zero by construction, because a query
with no extracted term is never filtered.
Why: under the literal reading the disqualifier could never fire. The user ruled on 2026-11-18, before
the recorded run and after seeing rates of 7.3 to 8.8 percent in the void first attempt (item E). This
card's filter does not change. A filter that extracts terms differently is a follow-up experiment after
this card's Gate 2.

### E. Void first attempt

What: a recorded run started on 2026-11-18 at commit 81d3582 stalled in the embedding re-check's dry run
and was stopped by hand after nearly 8 hours. It recorded no results and spent nothing. It is void; the
run after this addendum is the recorded run.
Why void: the re-check's clip did not return for a text over the model's 8,191-token input limit
(ticket #43).
Interim figures seen in its log, none of them a result: 89 of the 157 grid cells disqualified, 67 on the
filter false-negative rate (7.3 percent for window-512, 8.5 for recursive-json, 8.8 for the other
partitions), 44 on hybrid's 212 ms, 22 of them on both; the grid carried operation + multi-view + H none +
dense + F off and operation + full + H none + dense + F off.

### F. Analysis time limit

What: the analysis may use what remains of the 720-minute budget (item A); it was at most 4 hours (item A's
sentence). The limit only stops the process: it enters no fit and no decision, so no result depends on it.
Why: the full-size timing of 36 min 45 s used a table with no short-breadcrumb cells, so the real run's
analysis time is unknown, and a recorded run should not lose its verdict to a cap chosen from that timing. The
user's decision of 2026-11-18.

## Addendum (2026-11-27, P1 follow-up for #51 and #52)

The two follow-ups approved at Gate 2 (2026-11-19) ran as one card, P1-embed-followup, with nomic-embed-text-v1.5
as the second embedding model and text-embedding-3-large as a candidate for #52. The user decided it on
2026-11-27 and took the recommendation on both. Everything below is quoted from the record
(experiments/phase_1/P1-embed-followup/RECORD.md); the archive holds the card, verdict, decision, harness, arms,
per-query results and PROVENANCE.md. Measured against main repo b3c0a45; the reproduction gate matched 30 of 30
recorded P1 rows exactly.

### A. #51 (PRB-18): the lead

What: `operation.multi-view.none.dense.off` takes the lead from `operation.terse.long.hybrid.off`, as the
pre-registered rule says.
Why: under nomic on W-GURU the best E = full cell (cell 5, 0.891) beats the lead (0.847) by 4.4 points of
recall@10; the rule fires above 3 points on W-GURU or W-REST. On W-REST the gap is 1.8. The 95 percent interval on
the W-GURU gap is [+1.7, +7.2]: the rule acts on the point estimate, and the interval includes 3. The same gap was
1.0 (W-GURU) and 2.4 (W-REST) under bge-small, 5.3 and 2.5 under 3-large.
Interaction: no E level's E x M interaction holds on both W-GURU and W-REST under nomic (a ruling in the record:
"holds" needs both workloads). Terse holds on W-GURU only.
Fallback form: the breadcrumb-fallback form of the lead is no worse than the recorded form on any of six rows
(W-GURU, W-REST, W-SOC under bge-small and nomic).
Recall@10 of the new lead (cell 7), bge-small / nomic / 3-large: W-GURU 0.904 / 0.904 / 0.965; W-REST 0.643 /
0.615 / 0.713; W-BIG 0.652 / 0.638 / 0.813.

### B. #52 (PRB-19): the embedding model for P3

What: P3 uses openai/text-embedding-3-large through OpenRouter (revision name "openrouter-api", data_collection
"deny"); bge-small stays the offline fallback.
Why: on the lead cell 3-large passes all three conditions of the rule: +16.2 points over bge-small on W-BIG pooled
(paired 95 percent interval [+11.5, +21.0]), ahead on 3 of 3 specifications, +6.1 on the W-GURU decision set
([+4.0, +8.3]). Nomic fails: -1.3 pooled, ahead on 1 of 3, level on W-GURU; 3-large beats nomic by 17.5 points.
One model for every specification, no routing by size.
Spend: USD 0.1634 (3,056 W-BIG texts, 1,257,055 tokens; cap USD 3.00).

### C. Limit

The lead change is not free on W-SOC: cell 7 scores 0.691 against the old lead's 0.777 under bge-small (-8.6
points, interval [-10.2, -7.1]), and bm25-default alone scores 0.831. The rule reads W-GURU and W-REST only, so it
did not see this. 3-large has no W-SOC rows (the card's matrix excluded them). Not decided here;
multi-view.none.hybrid is the unmeasured candidate if W-SOC matters later.

### D. Archive

experiments/phase_1/P1-embed-followup/ (RECORD.md, card.md, verdict.md, DECISION.md, PROVENANCE.md). Subrepo
final commit 87de284.

---

# Experiment: Which reference policy and serialisation should assembly use?

Slug: P2-assembly
Status: ran. Record `experiments/phase_2/P2-assembly/`; summary page `docs/experiments/p2-assembly.md`.
Mode: implementation
Caller: research, paper.md sections 6, 10 and 11.5; answers ref-render and render-format
Drafted: 2026-11-07 as two cards; merged 2026-11-09

## Question

Decide the result-assembly reference policy, its budget, and the default serialisation. This fixes
token cost per result and whether agents need an expand_ref tool.

## What varies

Design factors X, B and T (section 2.1).

## Arms

Stage 2a, free (no LLM): X in {deref-control, pointers, inline-stub, budgeted-1k, budgeted-4k,
budgeted-16k} x T in {pretty, minified, yaml, ts-like, flat-paths, compact} = 36 cells.
Stage 2b, LLM: the cells that survive 2a (at most six) x the LLM(s) carried from P0-llm-screen x 100
tasks.
Control cell: deref-control + pretty. Naive cell: pointers + minified.

## Held fixed

Workload for 2a: every operation of W-BIG plus every W-GURU gold operation. Workload for 2b: 100
tasks, half request construction (graded by schema validation) and half factual questions about the
operation (graded by exact match against the value at a gold pointer). Retrieval is not involved:
each task receives its gold operation.

## Measured

Performance (2a): tokens per rendered operation (median, p95, max) under o200k_base and the
Qwen2.5 tokenizer; fraction fitting 1k, 4k and 16k (the Qwen2.5 tokenizer is the one shipped with
Qwen2.5-7B-Instruct, Apache-2.0; other Qwen2.5 sizes carry different licences); inlined coverage (of the distinct schema nodes
reachable from parameters, request body and 2xx responses, each cycle traversed once, the fraction
present inline); round-trip fidelity.
Performance (2b): request validity and factual accuracy per cell and model.
Support: none.
Complexity: lines of code; new dependencies.
Feel, judged, tiebreak only: maintainability; readability of traces for humans.

## Correctness

No policy other than deref-control may emit {} or an unconstrained schema in place of a recursive
reference (the control's defect is measured and reported). Every rendered pointer resolves. Every
serialisation round-trips to the same data (flat-paths and compact: to the same set of (pointer,
value) pairs).

## Hypothesis

deref-control and inline-stub exceed 16k tokens at p95 on Stripe; budgeted fits every operation
under 4k with small accuracy loss; minified JSON and ts-like save 25-45 percent against pretty JSON
with no accuracy loss on the larger model; compact saves most but loses accuracy on the smaller
model; yaml is dominated on tokens by minified JSON.

## Decision rule

- Disqualified: silently weakened schemas (other than the control) and round-trip failures.
- 2a pruning: keep the cells on the Pareto frontier of p95 tokens (o200k_base) versus inlined
  coverage; if more than six, pick six spread along the frontier by maximal marginal relevance
  (greedy, maximising the minimum distance in normalised tokens and coverage); always include the
  chosen policy rendered as pretty JSON as a reference.
- 2b: priority request validity, then factual accuracy, then p95 tokens, then complexity. An
  accuracy difference counts above the margin. A cell losing accuracy is eliminated unless it saves
  more than 40 percent tokens and the loss is under 2 points.

## Budget

2a: 60 minutes. 2b: 120 minutes wall clock, free tiers only.

## Out of bounds

Default (section 3).

## Addendum 1 (2026-11-19, approved at Gate 1)

Approved by the user at Gate 1 on 2026-11-19, with the rulings in section N.

Changes the user accepted on 2026-11-18, after reviewing the P2-assembly card against phase 0's results. Each states
what changes and why. Where this addendum and the card differ, this addendum wins.

### A. Question and scope

What: the card's question stands: decide the reference policy, its budget and the default serialisation. Stage 2a
measures every W-BIG operation and every W-GURU gold operation. Stage 2b measures accuracy on W-GURU operations whose
stub-pretty render is at most 6,000 o200k_base tokens.

Why: the user excluded large operations from this card, and ruled W-BIG out of 2b because operations from large
specifications prove little once large operations are excluded.

What the results can support:
- Tokens, budget fit and inlined coverage on Stripe, GitHub, Kubernetes and W-GURU.
- Request validity and factual accuracy on W-GURU operations up to the limit, for three LLMs of different size.

What they cannot support:
- Any accuracy claim above 6,000 tokens, or on W-BIG.
- Accuracy of the 4k and 16k budgets: under the limit they cut almost nothing.
- Any claim about TSCG, multi-operation tasks, retrieval, agent loops or frontier models.
- Accuracy inside a real result list. Each 2b task supplies the right operation alone, so 2b is an upper bound on what a
  ten-result list delivers.
- A list-level token budget. P2 measures budgets per result and reports what lists cost; it sets no list limit.

### B. Models and routing

What: three models, each pinned to one OpenRouter endpoint. Every request sends temperature 0, seed 20261109,
max_tokens 1,024, `usage: {"include": true}`, no response_format, and
`provider: {"order": [<endpoint>], "allow_fallbacks": false, "require_parameters": true, "data_collection": "deny"}`.

| size | model | endpoint | list price, USD per million in / out | reasoning |
|---|---|---|---|---|
| large | deepseek/deepseek-v4.1-flash | DeepInfra, fp8 | 0.14 / 0.42 | disabled |
| medium | google/gemma-4-31b-it | Novita, bf16 | 0.14 / 0.40 | disabled |
| small | openai/gpt-oss-20b | Groq, precision undisclosed | 0.075 / 0.30 | effort low |

Prices and endpoints were read from OpenRouter on 2026-11-18. The run pins and records what it actually used.

Why: phase 0's cheapest-provider routing landed on 4-bit deployments and could change during a run. Pinning makes the
run reproducible. `require_parameters` stops an endpoint from silently dropping temperature or seed.

Groq publishes no bit format for this deployment. Its model page says TruePoint Numerics "reduces precision only in
areas that don't affect accuracy", and OpenAI's model card says gpt-oss was post-trained and evaluated with MXFP4. The
verdict reports Groq's precision as undisclosed.

Checks before the measured run:
- Dry run: 5 tasks per model. Every request must be accepted under the routing above, including `data_collection:
  "deny"`, and must resolve to the pinned provider. If not, the run stops and the user decides.
- Bridge check: phase 0 called Groq directly, and this card goes through OpenRouter. Run phase 0's 40 tasks on its
  stub-minified render through the new route (about USD 0.006) and compare with phase 0's rep1 rows. If validity differs
  by more than 3 points, the run stops and the user decides.

### C. Renders

What: every cell renders the whole operation: method, path and the operation object with path-level parameters copied
in. Nothing is removed: `x-` keys and examples stay.

Why: the user's decision, which keeps the content the same as phase 0's. Paper section 11.5 says to strip extensions
that are not LLM-facing, so the paper must state this departure. 2a reports what the `x-` keys cost in tokens.

Reference policies:
- deref-control: as in the card.
- pointers: as in the card.
- inline-stub: inline each component the first time it occurs in an operation. A reference on the current expansion
  path renders as `{"$circular": "<pointer>"}`. Any other later occurrence renders as `{"$seen": "<pointer>"}`.
- budgeted-1k, 4k, 16k: expand one reference level per pass and keep the deepest pass under the budget, with the same
  markers, and `{"$omitted": "<pointer>"}` for cut subtrees. A budget applies to one operation (one result), and is counted
  in o200k_base on the final rendered text of that cell's serialisation.

Why per result: 2b gives each task one operation, so a per-result budget is what it can measure. Paper section 11.5 applies a budget to
a whole ranked list. P1's lists at k = 10 already average 4,025 and 4,308 tokens before any reference is expanded, so a list budget
needs a rule for dividing it across results. That rule is P3's to set, where full lists are tested.

Why the inline-stub change: phase 0 stubbed only cycles, so a component used twice was pasted twice, and size can grow
exponentially on shared schemas (paper section 6.3).

Serialisations: pretty, minified, yaml, ts-like, flat-paths and unquoted.
- unquoted replaces compact. It is phase 0's lossless notation: JSON structure with quotes left out where unambiguous.
- TSCG is not an arm. It is lossy and built for tool definitions, so it cannot meet the card's round-trip rule.

A render that passes 2,000,000 nodes is recorded as over the cap and counts as fitting no budget.

Renders carry no separate breadcrumb line. Method, path and operationId are already in the render. Paper section 11.5 puts a
one-line breadcrumb in every render, so the paper must state this departure.

### D. Stage 2a (free)

What: the card's 36 cells, with unquoted in place of compact. Measured, in addition to the card's list:
- tokens under o200k_base and under the tokenizers of DeepSeek v4.1 Flash, Gemma 4 31B and gpt-oss-20b, replacing
  Qwen2.5;
- the token share of `x-` keys per workload;
- the share of operations where once-per-operation and cycles-only inlining give identical text;
- field reachability: for each of the 240 gold field pointers (180 W-GURU, 60 W-BIG), whether the field's content is visible in
  the render of its gold operation, per reference policy and budget. A field behind a `$seen` marker counts as visible when it
  was inlined earlier in the same render. A field behind `$omitted` or an unexpanded `$ref` does not;
- list cost: the total rendered tokens of the top 5, 10 and 20 results, mean and p95, for both configurations P1 carried, under each
  2b cell's render, on P1's 600 W-GURU decision queries and the 300 W-BIG queries, with the share of lists above 4,000 and 8,000
  tokens. Retrieval reuses the cached bge-small embeddings, so this makes no paid call. The lead runs in the form P1 measured.

Why field reachability: 72 of the 120 field queries in P1's decision set have their gold field outside `/paths`, so an operation
unit could score at most 0.400 on pointer recall. Whether the model can see those fields depends on the reference policy.

Correctness check: the pointers + minified render must equal P1's hit text for the same operation, plus method and path.

The card's Pareto pruning is removed. 2a instead names the sixth cell of 2b: the cheapest of ts-like, yaml and flat-paths
by p95 o200k_base tokens among those that pass round-trip. If none passes, 2b has five cells.

Why: coverage depends on the policy and not on the format, so the cheapest format wins at every coverage level. The
card's rule would have sent only that format and pretty to the LLMs.

### E. Stage 2b cells

What: six cells around one anchor, stub-minified.

| cell | what it tests |
|---|---|
| inline-stub + minified | the anchor |
| pointers + minified | reference policy |
| budgeted-1k + minified | reference policy |
| inline-stub + pretty | serialisation |
| inline-stub + unquoted | serialisation |
| inline-stub + the format 2a names | serialisation |

The card's control cell, deref-control + pretty, is measured in 2a only. Its naive cell, pointers + minified, is in the table above.

Each task also repeats the anchor with the response cache bypassed: the A/A noise floor. That makes 7 calls per task
per model.

Convergence cell: when the winning policy and the winning serialisation are not already one tested cell, their
combination runs once on the same tasks and models. It is compared with the anchor as a single contrast per model and metric,
outside the Holm family of section H: clearly worse means a loss above 3 points with a sign-flip p below 0.05. If it is clearly
worse on DeepSeek or Gemma, the default falls back to the better single-factor winner.

Why budgeted-1k: a 6,000-token pretty render is about 4,200 to 4,500 tokens minified, so 16k never cuts a 2b task and 4k
cuts almost none.

### F. Tasks

What: 266 tasks from W-GURU, fixed with seed 20261109 before any LLM call. Phase 0's 40 tasks are excluded. Query ids are
recorded, so P3-agent can draw from the rest.

Request-construction tasks: every eligible query, 116 as counted on 2026-11-19 (the target was 150):
- single-operation queries of kind `op`, phrased as actions (not ending in a question mark);
- the gold operation has a required non-path parameter or a request body (phase 0's rule);
- at least one `$ref` on the request side;
- stub-pretty render of at most 6,000 o200k_base tokens;
- reported by the deepest `$ref` chain on the request side: 59 at depth 1, 30 at depth 2 and 27 at depth 3 or more;
- 92 llm-style and 24 human-style. Human-style is reported separately and does not decide.

The count, from 638 single-operation queries: 297 phrased as actions, 274 outside phase 0's 40, 167 with a required non-path
parameter or a body, 130 with a `$ref` on the request side, 116 within the size limit. They cover 107 operations in 35 documents. The
build recounts with its own renders and reports any difference.

Factual tasks, 150:
- generated from the specifications, with no LLM involved;
- one atomic answer each: whether a field is required, its declared type, its default, its minimum or maximum, or whether
  a named value is in its enum;
- 50 each at reference depth 0, 1, and 2 or more;
- at most 2 tasks per operation, from operations under the size limit;
- the answer is re-derived from the source document by pointer before the run.

Why: 10 of phase 0's 40 tasks were questions about a field, and all 19 of gpt-oss-20b's prose replies answered queries
ending in a question mark. The existing field queries cannot be exact-matched, because their gold pointers lead to schema
objects and not to atomic values.

Prompts: request tasks use phase 0's prompt unchanged. Factual tasks use one fixed prompt asking for `{"answer": <value>}`.
Neither explains the serialisation.

### G. Grading

What:
- Request validity: phase 0's grader, unchanged.
- Factual accuracy: exact match after JSON parsing. Numbers compare numerically and strings are case-sensitive. A fact the
  render does not show is still graded, so a wrong or missing answer counts as a miss.
- Every reply is scored twice. Strict is primary and decides. Repaired is secondary: it only appends missing closing
  brackets at the end of the reply.

Why: the 7 unparseable gpt-oss-20b replies on action-phrased tasks are all JSON with a closing bracket missing. Two scores
separate syntax slips from comprehension without extra calls. JSON mode is off because it would hide that failure, and strict
schema mode would hand the model the schema that the reference policies are compared on.

### H. Decision rule (replaces the card's 2b rule)

What: each non-anchor cell is compared with the anchor, per model and per metric (request validity, factual accuracy), paired
by task. The Holm family is the non-anchor cells that ran in the six-cell stage (five, or four if 2a names no sixth cell), within
one model and metric.
- Clearly worse: the loss is above 3 points and the Holm-corrected sign-flip test gives p below 0.05. The cell is eliminated.
- Clearly better: the gain is above 3 points and the Holm-corrected sign-flip test gives p below 0.05.
- Equivalent: the whole 95 percent paired bootstrap interval lies within 3 points.
- Unresolved: none of these. The cell stays in.

Choosing:
1. A cell clearly worse on DeepSeek or Gemma is eliminated.
2. Among the survivors, prefer a cell clearly better on request validity, then on factual accuracy, then the lowest p95
   tokens (differences under 2 percent tie), then lower complexity. This chooses the default configuration.
3. If the default is clearly worse on gpt-oss-20b alone, carry a second configuration for small models: the best surviving cell
   on gpt-oss-20b under the same order. Never more than two configurations.
4. Default budget: 1k if budgeted-1k is not clearly worse. Otherwise 4k, and the verdict states that its accuracy is untested.

Why: the card's exception could never apply: a loss counts only above 3 points, and the exception needed a loss under 2.
When 10 percent of tasks disagree, a loss of about 11 points is reliably caught on the 92 llm-style request tasks that decide and about 9
points on the 150 factual tasks, so smaller losses may stay unresolved. The verdict must say so whenever a cheaper unresolved cell wins.

### I. Hypotheses (replaces the card's)

- deref-control exceeds 16k tokens at p95 on Stripe. inline-stub is smaller than deref-control there.
- minified and the best of ts-like, yaml and flat-paths save tokens against pretty with no clearly worse result on DeepSeek or
  Gemma.
- unquoted costs gpt-oss-20b accuracy more than it costs the larger models.
- pointers is clearly worse on factual tasks at reference depth 1 or more.
- budgeted-1k loses factual accuracy as reference depth grows.

### J. Spend, budget and execution

- Estimate: USD 1.33: USD 1.16 for 266 tasks x 7 calls x 3 models, USD 0.17 for the convergence cell, and under USD 0.01 for the
  bridge check. Input sizes come from phase 0.
- Hard cap: USD 3.00 of logged cost, covering the dry run, the bridge check and the convergence cell. The run stops at the cap. If
  the dry run projects more than the cap, it stops and reports.
- The card's "free tiers only" is removed. No carried model has a usable free route for this load.
- No frontier model is called. The re-check phase 0 promised moves to the final configuration after P3.
- Wall clock: 2a 60 minutes, 2b 240 minutes.
- Every paid call is logged to costs.tsv with its model and provider. The OpenRouter balance is read before the run and again
  after billing has settled.
- Failures: transport errors are retried with backoff, as in phase 0, and a reply that arrives is never retried. If a pinned
  provider is down, the run pauses and resumes from the response cache. It never switches provider.
- No replay. The A/A cell measures repeat noise within the run.
- Execution: built through the ticket pipeline in experiments/phase_2/P2-assembly/. A recorded run starts from a clean tree at a
  commit reachable from development, and writes VERDICT.md. Gate 2 is the user's ruling on it.
- Nothing runs on this machine while a run that measures latency is in progress.
- Runner safeguards, as acceptance criteria of P2's build (from #44 to #47): every stage is bounded by what remains of the budget and
  records which stage stopped; long stages print progress and a stalled run stops itself within minutes; each stage writes its results
  when it ends; a no-spend preflight runs every per-operation step on the corpus's worst-case inputs before the recorded run.
- Before the recorded run: #32 is merged to development, #53 has landed, and the approved addendum and the glossary are committed.

### K. What P1's Gate 2 settled

| item | fill | status |
|---|---|---|
| Unit handed to assembly | one operation: the minified subtree with `$ref`s as pointers and path-level parameters copied in | settled by P1's verdict |
| k | 10, P1's operating point; list figures also report 5 and 20. P3 sets the k that is injected | settled for P2 |
| Budget scope | per result. 2a reports list cost at k = 5, 10 and 20. P3 sets any list limit and how it is divided | decided by the user, 2026-11-19 |
| Two-operation tasks | excluded from 2b; P3 tests 1 to 3 operations | decided by the user, 2026-11-19 |
| Retriever and breadcrumb | no effect on 2b, because each task is given its gold operation and P1's breadcrumb changes only indexed text | settled by P1's verdict |

### L. Follow-ups outside this card

- P3-agent's card must gain the Sonnet 5 re-check of the final configuration before its Gate 1, must draw tasks from query ids
  P2 did not use, and must set the list-level token budget and how it is divided across results.
- Paper section 11.5 must state that the measured renders keep `x-` keys and carry no separate breadcrumb line, and that P2 measured
  budgets per result.
- Compare Sonnet 5 with gpt-oss-20b from phase 0's existing rows, with no new calls. Descriptive only.

### M. Rulings made while drafting (accepted by the user, 2026-11-19)

- "Clearly worse" and "clearly better" are defined numerically as in section H, with the Holm family stated there.
- The convergence cell's single-contrast test and its fallback in section E.
- How field reachability treats `$seen` and `$omitted` in section D.
- The list-cost measure's scope in section D: both carried configurations, W-GURU's decision queries and W-BIG, and the 4,000 and
  8,000-token thresholds.
- The bridge check's stop rule of 3 points.
- Factual depth strata of 50 tasks each, and at most 2 factual tasks per operation.
- The factual answer format and the matching rules in section G.
- The revised hypotheses in section I.
- No replay.

### N. Gate 1 rulings (the user, 2026-11-19)

Where this section differs from the sections above, this section wins.

1. 2b runs with the 116 eligible request tasks. No further queries are written first.
2. Human-style tasks do not decide. Request validity is decided on the 92 llm-style tasks, and all 116 are reported.
3. A cell counts as clearly better only when it is clearly better on both DeepSeek and Gemma. When several are, the one with the fewest p95
   tokens goes forward. The default-budget rule uses the same two models, on both metrics.
4. Convergence: the winning policy and the winning serialisation are each chosen within their own factor, under the order in section H. The
   convergence cell becomes the default unless it is clearly worse, and the small-model check applies to it.
5. p95 tokens, for naming the sixth cell and for breaking ties, covers the 2b task operations.
6. An operation over the budget before any reference is expanded is sent unexpanded and flagged. It is never truncated.
7. If pretty, minified or unquoted fails round-trip, the run stops, because that failure means a harness bug.
8. A run stopped at the spend cap or the wall-clock budget keeps its rows, is marked stopped and chooses no default.
9. Retries follow phase 0: up to 8 attempts. Error statuses and error payloads are retried and are not scored as misses. A call that uses all
   8 attempts pauses the run.
10. Each hypothesis in section I is judged by the contrast it names, and is reported as unresolved when the data cannot separate the cells.
11. If a reference depth has fewer than 50 eligible factual tasks, the shortfall is filled from the other depths and the verdict reports the
    count per depth.
12. A stall is 10 minutes without progress.
13. Stage 2a: a field behind `$circular` counts as visible, over-cap renders are reported separately from the token statistics, and list-cost
    retrieval stays within each query's own document.

---

# Experiment: Implicit context injection, explicit retrieval tools, or both?

Slug: P3-agent
Status: ran. Record `experiments/phase_3/P3-agent/`; summary page `docs/experiments/p3-agent.md`.
Mode: implementation
Caller: research, paper.md section 9; answers injection-mode (and the pointer+tool variant of
ref-render)
Drafted: 2026-11-07; amended 2026-11-09; redesigned 2026-11-27 on the settled P1 retrieval core and P2 assembly default
(the card's spec, a working file that is not in the repository; requirement numbers below are that spec's)

## Question

Decide the LangChain surface: does pushing specification text into an agent's prompt, letting the agent pull it through
tools, or both, give the best plan for a single known specification, at the scale of Stripe, GitHub and Kubernetes as well
as small documents? No study compares automatic pre-model injection with agent-invoked retrieval for a single known schema
(paper section 9). Pesl's Discovery Agent cut tokens up to 88 percent but lost recall [21]. The earlier draft of this card
ran on small W-GURU documents only, assumed free tiers that cannot carry the load, had no list-level token budget, and its
"hybrid" differed from explicit only by a short summary.

## What varies

Design factor I (section 2.1) as two factors, what is injected {none, spec card, spec card + list} and whether tools exist
{none, explicit tools}, plus two practitioner baselines (retriever-tool, whole-spec) and one render contrast
(explicit-pointers). The retrieval and assembly configurations are fixed, not varied (Held fixed).

## Arms

Seven cells run in the screen (req. 8). Each cell has one fixed system prompt; no prompt explains the serialisation and no
prompt states a tool-call limit, because a stated limit changes how the model plans and would bias the count the run
observes (req. 10). The model answers with a plan `{"requests": [{"method", "path", "params", "body"}, ...]}` (req. 11).

- implicit: spec card + list injected before the model runs; no tools.
- explicit: no injection; the explicit tools.
- card+tools: spec card injected; the explicit tools.
- hybrid: spec card + list injected; the explicit tools.
- retriever-tool: one tool taking one free-text query and returning the same budgeted list implicit injects.
- whole-spec: the whole specification in the default serialisation in the system prompt; no tools. It runs only on
  specifications of at most 30,000 o200k_base tokens and is reported as n/a elsewhere, never truncated or scored as a fail
  (req. 54).
- explicit-pointers: explicit, except that get_operation returns the pointers render.

Placement: where a cell injects the spec card and the list, they go into the user message ahead of the task; only
whole-spec's specification goes into the system prompt. The verdict reports this placement beside hypothesis 8.

implicit, explicit, card+tools and hybrid are the live cells of injection {none, spec card, card + list} x tools {none,
explicit tools}; the corner with neither has nothing to answer from, so results are reported as nested contrasts (hybrid -
implicit: tools given injection; hybrid - card+tools: list given tools; card+tools - explicit: card given tools), with no
interaction term.

The explicit tools are the same in explicit, card+tools and hybrid (req. 9):
- find_operations(query, method?, tag?): up to 10 lines of id, method, path and summary, ranked by the retrieval core.
- get_operation(id): the operation's default render under the 4k per-result budget.
- expand_ref(pointer): one component rendered under 4k; it opens what a budget cut or a pointer left out.
- search_text(query): up to 10 lines from bm25-ident over operation text, the only lexical route.

A spec card holds the specification's title, version, servers, auth schemes, operation count, and tags with their operation
counts, at most 800 o200k_base tokens; beyond that, tags with the fewest operations are cut first (req. 7).

Stages:
1. Preflight (offline, no spend), then run start (the drift check and the missing 3-large embeddings are paid, inside the
   cap; see Spend below).
2. Stage 3a (no LLM): list budget and division rule per size class.
3. Screen: the seven cells on 150 screen tasks (75 W-GURU, 75 W-BIG), on DeepSeek and gpt-oss-20b. The first slice, 10 tasks
   per cell per model (5 W-GURU, 5 W-BIG), is the dry run.
4. Converge: the lead in the default serialisation (the anchor), the lead in inline-stub + minified, the runner-up when
   carried, and a repeat of the anchor on 100 of the converge tasks (50 W-GURU, 50 W-BIG, drawn by the recorded seed; the A/A
   floor), on 200 converge tasks (100 W-GURU, 100 W-BIG), on all three models: DeepSeek, Gemma and gpt-oss-20b. In the minified
   cell every rendered operation the model sees is minified: the injected list when the lead has one, and what get_operation
   and expand_ref return when it has tools. The repeat's replies are cached under their own key, never the anchor's. The
   repeat is the noise floor and is never a candidate (req. 27).
5. Posterity: after converge's decision, the default configuration chosen by converge (never the small-model configuration), in its own
   serialisation, with a 16k list budget and rank-greedy division, on 50 W-BIG converge tasks drawn by the recorded seed, on
   DeepSeek only. It decides nothing; the verdict reports it beside the same tasks at the chosen budget. It runs only when
   the default configuration builds a list (implicit, hybrid or retriever-tool); otherwise it is recorded as not applicable.
   When its projected spend exceeds the remaining cap it is skipped and recorded as skipped; at the cap or a stage limit it
   stops, keeps its rows and is recorded as cut short; a wall-clock limit or a stall cuts it short the same way. Every other stop
   condition (the pinned provider down, a call that used all 8 attempts, an off-pin reply) pauses the run here as in every
   stage (req. 46, 62, 63, 65).

There is no W-REST confirmation (req. 73, 74): under the eligibility rule of req. 15, which holds for every workload, only 2
W-REST queries are eligible, so a 40-task confirmation set cannot be drawn. The paper's claims about the chosen configuration
rest on W-GURU and W-BIG only.

## Held fixed

Retrieval (req. 1): `operation.multi-view.none.dense.off` on openai/text-embedding-3-large vectors via OpenRouter with
`data_collection: "deny"`, one embedding model for every specification, no size routing. Nothing in this card changes it.
Retrieval is exact cosine on this machine.

Render (req. 2, 4): the default reference policy and serialisation, inline-stub + unquoted, under a 4k per-result token
budget; the comparison serialisation is inline-stub + minified. An operation whose inline-stub render exceeds 4k renders as
budgeted-4k: the deepest reference pass under 4k, `$omitted` markers for cut subtrees. An operation over 4k before any
reference is expanded is sent unexpanded and flagged, never truncated. An operation whose unexpanded render is over the line
(above 131,072 o200k_base tokens, not a sendable render) is never sent: as a gold operation it makes its task ineligible, and
in a list or a tool return it appears only as its one-line stub.

Models (req. 3): deepseek/deepseek-v4.1-flash, google/gemma-4-31b-it and openai/gpt-oss-20b, each on the endpoint and request
settings P2 pinned: temperature 0, seed 20261109, `require_parameters`, `data_collection: "deny"`, no provider fallbacks,
provider order of one. max_tokens is 4,096 (P2's 1,024 cut off 41 replies). No frontier model is called.

Lists (req. 5, 57 to 61, 66): a list holds k = 10 results (P1's operating point). Rank-greedy: results in rank order, each
rendered up to the per-result budget; a result whose render does not fit what is left of the list budget, and every result
after it, appears as a one-line stub (method, path, summary), so a list never exceeds its budget. Equal split: each of k
results renders as budgeted to an equal share of the list budget; a result whose unexpanded render already exceeds its share
is a one-line stub. Inside lists an operation over 4k before any expansion is sent unexpanded and flagged only when it fits
what is left under rank-greedy; get_operation still returns it unexpanded and flagged.

Agent run (req. 17, 18, 56): the run stops an agent at 15 tool calls; each tool invocation counts once, including several in
one turn; LLM calls are counted separately. The 15th call's result goes back to the model, which gets one last turn to return a
plan with no further tool calls answered. When one turn issues calls that cross 15, the calls up to the 15th are answered, the
rest are refused with a message saying no more tool calls will be answered, and the agent gets the same last turn; when the
15th lands exactly, the same message follows its result. That message is sent only after the 15th call. If the agent issues
tool calls in its last turn, they are not answered, the loop ends and the task has no final plan. A tool call with an unknown
operation id, a pointer that does not resolve, arguments that do not parse, or a tool the cell does not have is answered with an
error message naming the problem and counts toward the limits. Every call's reply is cached and every row is appended as it
arrives, with tool calls, LLM calls, prompt and output tokens, cost, provider served and wall-clock time.

Tasks (req. 15, 16): only query ids that phase 0 (40) and P2 (116) did not use, plus about 80 new W-BIG tasks (40 needing two
operations, 40 needing three) written by the corpus method by Claude subagents with no API spend, passing the near-duplicate
and answerability checks in one subagent review pass and entering the corpus with gold labels the corpus verification accepts.
No earlier phase is re-run on them. A query is eligible when every one of its gold operations has a required non-path parameter
or a request body, and its kind is not field; there is no token size limit on the gold operation, the one exclusion being an
operation over the line. Tasks are drawn by a recorded seed into three disjoint sets before any LLM call: 150 screen tasks, 200
converge tasks. Screen and converge never share a task. The sets are written with their ids and are read-only from then on.
W-GURU decides and W-BIG can veto; no W-REST set is drawn (req. 73).

Query style (req. 24, 44): every screen and converge comparison is computed on llm-style and human-persona tasks together, and
every result is also reported per style.

Tokens: o200k_base for budgets and injected tokens, plus each model's reported counts.

Statistics: paired by task; sign-flip tests, Holm-corrected where a family is named; 95 percent paired bootstrap intervals with
10,000 resamples; margin 3 points of success, 2 percent of tokens. Clearly better, clearly worse, equivalent and unresolved mean
what the glossary says.

Data class: all LLM and embedding calls go to OpenRouter under `data_collection: "deny"`. W-REST goes only to OpenRouter under
"deny", never to a free endpoint or Kaggle (req. 55); the rule stays as a guard, though no stage now sends W-REST text.

## Measured

Performance: task success, graded as below; operation selection (the right operations, ignoring validity) beside it; tool
calls per task; LLM calls per task; prompt and output tokens; cost; provider served.
Grading (req. 19 to 22, 52, 53): a plan request is valid when phase 0's grader accepts it against the gold operation it targets
(method and path match, then parameters and body). A task succeeds when every gold operation, equivalents allowed, is covered by
one valid request; extra requests are allowed and counted. Primary grade, success at limit 8: the agent finished within 8 tool
calls and its final plan succeeds; a task that finished after 8 calls, or reached 15 without finishing, fails it. Secondary
grade, success at limit 15: the same final plan without the 8-call condition. No partial plan is graded. An agent that reaches
15 tool calls without a final plan fails both grades; a plan that does not parse as the plan shape fails both. No cell is
disqualified for tool-call counts: the verdict reports, per cell and model, success at every limit from 1 to 15 and the
distribution of tool calls per finished task.
Latency: wall-clock p50 and p95 are reported and decide nothing, because on hosted endpoints they mostly measure provider queues.
Complexity: lines of code.
Feel, judged, tiebreak only: debuggability of traces.
Stage 3a reports (req. 13, 14, 57): the visibility rates at 4k, 8k and 16k under both division rules; W-SOC recall@10 for the
retrieval core and for multi-view.none.hybrid, retrieval only (embedded under 3-large; these numbers are stated in the paper as the W-SOC limit; the retrieval core is not changed by the result); and the
core's recall@10 on the P3 tasks, including the new W-BIG tasks. None informs an earlier decision.

## Correctness

Every arm uses the same retrieval core and the same renders as P1 and P2 measured: the harness reuses P2's renders and grader
wrapper and P1's cell 7 and bm25-ident unchanged as read-only dependencies, so renders and rankings are byte-identical. Graders
are deterministic. The decision follows from rules fixed here before the run, and the verify mode reproduces it from the
recorded rows with no calls. After the run, 20 rows drawn by seed are graded by eye against the grader. Transport errors, error
statuses and error payloads are retried with backoff up to 8 attempts and never scored as misses; a reply that arrives is never
retried, even when empty or malformed (req. 49).

## Hypothesis

Pre-registered (req. 45), each judged by the contrast it names and reported as unresolved when the data cannot separate the
cells. Every contrast is on the screen rows and on primary success (success at limit 8), paired by task, under the
Statistics rule below; multi-operation means two or more gold operations. Hypotheses 1 to 5, 7 and 8 are judged on each
screen model and stand only when both models agree; otherwise they are unresolved.
1. hybrid beats implicit on multi-operation W-BIG tasks. Contrast: hybrid against implicit on those tasks. Supported when
   clearly better; not supported when clearly worse or equivalent.
2. On single-operation tasks implicit is within the margin of hybrid at fewer tokens and calls. Contrast: implicit against
   hybrid on those tasks, plus mean tokens (fewer by 2 percent or more), LLM calls and tool calls per task. Supported when
   equivalent or clearly better and fewer on all three; not supported when clearly worse or not fewer.
3. card+tools trails hybrid on W-BIG but not on W-GURU. Contrast: card+tools against hybrid, on W-BIG and on W-GURU
   separately. Supported when clearly worse on W-BIG and not clearly worse on W-GURU; not supported when equivalent or
   clearly better on W-BIG, or clearly worse on W-GURU.
4. explicit-pointers is not clearly worse than explicit and uses fewer tokens. Contrast: explicit-pointers against explicit,
   plus mean tokens. Supported when equivalent or clearly better and fewer tokens by 2 percent or more; not supported when
   clearly worse or not fewer.
5. retriever-tool is the weakest tool cell on multi-operation tasks. Contrast: retriever-tool against explicit, card+tools
   and hybrid on those tasks, one Holm family per model. explicit-pointers is left out: it is a variant of explicit and is
   judged by its own contrast (hypothesis 4; Gate 1, 2026-11-28). Supported when clearly worse than all three; not supported
   when another of them has the lower success rate, or retriever-tool is equivalent to or clearly better than any.
6. gpt-oss-20b gains less from tools than DeepSeek. Contrast: the gain from tools is hybrid's success minus implicit's on
   the same task, the nested contrast "tools given injection"; per task shared by both models, gpt-oss-20b's gain minus
   DeepSeek's, one judgement over both models. Supported when clearly worse (a smaller gain); not supported when equivalent
   or clearly better.
7. Success at limit 8 is within 3 points of success at limit 15 for every cell. Contrast: per cell, success at limit 15
   minus success at limit 8 per task. Supported when equivalent for every cell; not supported when clearly better (limit 15
   higher) for any.
8. whole-spec scores at least as well as implicit on specifications under 30k tokens. Contrast: whole-spec against implicit
   on the tasks where whole-spec runs. Supported when equivalent or clearly better; not supported when clearly worse. The
   placement differs between the two cells (Arms, Placement), and the verdict states it beside the result.

## Decision rule

Fixed before any run. Judging the hypotheses is the verdict's job, not a decision.

Stage 3a, list budget (req. 12, 57 to 60, 66; the threshold and the selectable budgets are fixed here, before stage 3a's
numbers exist). Stage 3a measures, per size class, list budget {4k, 8k, 16k} x division rule {rank-greedy, equal split} on two
rates over the P3 tasks of that class, with lists of k = 10: the share of gold operations rendered in full within the list, and
the share of gold fields visible within it. "Rendered in full" counts any non-stub render of the operation in the list: a full
render, an inline stub, a budgeted 4k render with $omitted markers, or an equal-split share render. All three budgets are reported; only 4k and 8k are selectable. The size class is
set by operation count: a specification with at most 100 operations is small, one with more is large. Within each class the
chosen pair is the smallest selectable list budget whose two rates are both within 3 points of the best selectable pair's rates
in that class; when both division rules qualify at that budget, rank-greedy is chosen. The best selectable pair always
qualifies. Every list built after stage 3a (implicit, hybrid, retriever-tool, the minified cell) uses the pair chosen for its
specification's class. A class with no P3 task falls back to 8k with rank-greedy, recorded as a fallback in the verdict.

Screen rule (req. 23 to 26). The screen runs the seven cells on the 150 screen tasks on DeepSeek and gpt-oss-20b. The lead is
the cell with the highest primary success pooled over both screen models (300 task-model results). whole-spec cannot be the lead
or the runner-up, because it cannot run on W-BIG and the W-BIG veto could never apply to it. Every other cell except
explicit-pointers (implicit, explicit, card+tools, hybrid, retriever-tool and whole-spec, less the lead) is compared with the
lead per model, paired by task, Holm-corrected within one model; whole-spec is compared on the tasks where it runs. A cell
clearly worse on both screen models is eliminated. The best surviving cell, ranked as the lead is, is the runner-up; it goes to
converge only when it is unresolved against the lead on either model. explicit-pointers is compared with explicit per screen
model on primary success and tokens; the outcome is reported and decides nothing about the arms.

Converge rule (req. 28 to 30, 32). The minified cell and the runner-up are each compared with the anchor per model on primary
success, paired by task, Holm-corrected within one model and metric, on the 100 W-GURU converge tasks. Clearly better counts
only when it holds on both DeepSeek and Gemma. The candidates are the converge cells other than the repeat: the anchor, the
minified cell and the runner-up when carried. A candidate clearly worse than the anchor on DeepSeek or Gemma is out. Among the
rest on W-GURU: a candidate clearly better on both DeepSeek and Gemma ranks first (when several are, the one with the fewest
tokens); otherwise the tie-break order ranks them, so an unresolved runner-up that is cheaper by 2 percent or more can be chosen
over the anchor. The minified cell replaces unquoted only when it is clearly better on both DeepSeek and Gemma; otherwise the
default serialisation stands (req. 29). Ties break by tokens (differences under 2 percent tie), then LLM calls per task, then
complexity (lines of code), read as the fixed cell order implicit, explicit, retriever-tool, card+tools, hybrid, whole-spec,
explicit-pointers (a minified cell follows its unquoted cell). The next-ranked candidate is the next under the same ranking.

W-BIG veto (req. 30, 69, 72). On the 100 W-BIG converge tasks, each candidate other than the chosen configuration is compared with
it per model, Holm-corrected within one model. The veto's target is the next-ranked eligible candidate. Eligible means a converge
candidate other than the chosen configuration and the minified cell (req. 29 stands everywhere: the serialisation default changes
only when minified is clearly better on both DeepSeek and Gemma, so the veto never chooses the minified cell), ranked by the
W-GURU ranking of req. 30. When the chosen configuration is clearly worse on W-BIG, on DeepSeek or Gemma, than that candidate,
that candidate is chosen. When no eligible candidate exists, the chosen configuration stands and the verdict reports the veto as
triggered with no eligible candidate. Req. 72 replaces "the runner-up" in req. 69 and "the next-ranked candidate" in req. 30;
the rest of both stands. The veto does not apply to
the second configuration for small models.

Small-model configuration rule (req. 31). When, on the 100 W-GURU converge tasks, the chosen configuration is clearly worse on
gpt-oss-20b than another candidate while it is not clearly worse than that candidate on DeepSeek or Gemma, a second
configuration for small models is carried: the candidate that ranks best on gpt-oss-20b under the same ranking. Never more than
two configurations.

Stage 3a selection rule: the list budget rule above, per size class, with 100 operations as the fixed threshold. The best pair is the
one with the highest sum of the two rates; a tie in the sum goes to the smaller budget, then to rank-greedy.

A paused run chooses nothing until it finishes (req. 48). The verdict reports what the rule chose; Gate 2, the user's ruling on
the verdict, decides P3.

## Spend

Hard cap USD 8.50 of logged cost, approved at Gate 1 before the run (req. 34; raised from 8.00 at Gate 1, 2026-11-28).
Expected spend is about USD 7.5 to 8 (about 4.5 low, about 14 unconstrained worst case), so a pause for the cap is possible
but no longer likely; the posterity stage adds about USD 0.10 to 0.35.
Expected wall clock is about 5 to 6 hours, at most about 11, posterity adding about 15 minutes (req. 64). The cap in force is
USD 8.50 unless the user raised it at a pause. The run never raises its own cap (req. 67). Every paid call's cost is logged with
model and provider; the OpenRouter balance is read before the run and after billing settles and both numbers go in the verdict
(req. 39).

Run control (req. 35 to 38, 46, 47, 67 to 70). Every stop condition is a pause, never a stop: the cap reached; a projection over
the remaining cap (after the first slice or before converge); a stage over its wall-clock limit; a stall (10 minutes without
progress); the pinned provider down; a call that used all 8 attempts; a failed drift check. A paused run records its reason and
stage and keeps every row; it resumes from the last appended row and answers already-sent requests from the response cache, so no
call is paid for twice and no finished stage is redone. The posterity stage differs only in three of these: it is skipped when
its projection is over the remaining cap, and cut short (rows kept) at the cap, a wall-clock limit or a stall; the other stop
conditions pause it as they pause every stage (req. 65).
- First slice (the dry run): when it ends the runner projects the spend and wall clock of the remaining stages from its rows,
  pricing converge at the mean per-task cost of the cells that can lead (implicit, explicit, card+tools, hybrid,
  retriever-tool), and continues on its own when the projected remaining spend is at most the remaining cap. This leaves out
  the runner-up. Its rows are kept. There is no separate dry-run stage, bridge check or ceiling estimator.
- Before converge: the runner re-projects at the actual lead, the runner-up included when carried, and continues on its own
  when at most the remaining cap.
- Each LLM stage's wall-clock limit is its projection x 1.25; the first slice, before any projection, runs under the stall rule
  only. Each stage writes its results when it ends.
- A pause at the cap, or at a projection over the remaining cap, resumes only after the user raises the cap, within the
  experiments' remaining credit; the run reports the spend so far, the projection for what is left and the stage it paused in. The
  user may instead end the run, which keeps its rows, is marked stopped and chooses nothing. A pause at a stage's wall-clock
  limit resumes with that limit recomputed from its rows so far (remaining projection x 1.25). A pause on a stall, a provider
  down or a call that used all 8 attempts resumes by sending the unanswered request again.
- A request served by any provider other than the pinned one pauses the run; the run never switches provider. That reply is
  logged with its cost but its row and cached response are discarded, so resume sends the request again (req. 50).
- A failed drift check pauses the run, reports which texts moved and by how much, and cannot be resumed past: re-embedding
  mid-run would compare cells across two retrieval states. The user ends the run (rows kept, marked stopped, chooses nothing); a
  new run on new vectors is a new decision outside this card. The run never re-embeds on its own.
- Every resume re-runs the free run-start checks (balance at least the remaining cap, the drift check) before any paid call.

Run start and preflight (req. 40, 41, 42, 51, 71). Before any paid call, an offline preflight runs every per-operation step on
the corpus's worst-case inputs with network refused and no spend. Worst-case inputs, per workload: the operation with the largest
unexpanded render, the operation with the deepest reference chain, the operation whose inline-stub render is largest, and the
specification with the most operations; plus the largest list stage 3a can build (16k). Each step below has a fixed bound; a step
over its bound fails the preflight by name and prevents the first paid call. The whole preflight takes a few minutes.

| Preflight step | Bound |
| --- | --- |
| unexpanded render of an operation (o200k_base count and over-the-line flag) | 60 s |
| inline-stub + unquoted render of an operation | 60 s |
| budgeted-4k render of an operation | 60 s |
| inline-stub + minified render of an operation | 60 s |
| pointers render of an operation (explicit-pointers) | 60 s |
| list assembly, rank-greedy, at 4k, 8k and 16k | 60 s each |
| list assembly, equal split, at 4k, 8k and 16k | 60 s each |
| spec card build | 60 s |
| whole-spec render (specifications of at most 30,000 tokens) | 60 s |
| find_operations, get_operation, expand_ref and search_text answers | 60 s each |
| grading of a plan against the gold operations | 60 s |

After the preflight: corpus verification passes; the OpenRouter balance is at least the cap; and the drift check re-embeds 50
cached 3-large texts drawn by seed across workloads and passes when every cosine to its cached vector is at least 0.9999 and the
dimension is unchanged (cost under USD 0.01, a few seconds). The check exists because the cache key carries the name
"openrouter-api", not an immutable revision. Then the 3-large vectors still missing (W-GURU documents outside P1's decision set,
W-SOC, the new tasks) are embedded, inside the cap.

## Execution

Gate 1: the user approves this card, which carries every rule above. The build goes through the ticket pipeline (/to-tickets,
/implement, /ship) as research code in experiments/phase_3/P3-agent/. The harness reuses P2's renders and grader wrapper and P1's
cell 7 and bm25-ident unchanged, read-only, and the product package's embedding cache and remote client as they are. The stage
limits and the no-spend preflight are lifted into the product package as generic safeguards with a bound per preflight step; P2's
copies stay untouched. The rest of the harness lives with the experiment. It runs the agent as its own tool-call loop over the
client factory's pinned chat client, with no LangChain, langgraph or langchain-openai dependency, so the routing guard,
`data_collection: "deny"`, the response cache and the off-pin discard apply to every agent turn (spec Addendum 3). implicit
injects before the model runs, as LangChain's before_model middleware does, and retriever-tool exposes one free-text query tool
returning the list, as create_retriever_tool does; the verdict states that P3 measured these behaviours in its own loop, not
through LangChain. The MVP keeps its LangChain integration. Tests use fixtures and a scripted fake model
only; none makes a network or paid call. A recorded run starts from a clean tree at a commit reachable from development and writes
its results and VERDICT.md there. The verdict reports, in P2's shape: the decision table per model and contrast, the A/A floor,
results per workload and per query style (both decide; the per-style split is always shown), success-at-limit curves, tool-call
distributions, tokens, providers served, spend against the balance and the outcome of each hypothesis; a verify mode reproduces the
decision from the recorded rows with no calls. Gate 2: the user rules on VERDICT.md.

## Departures the card and the paper state

1. 8 tool calls is an analysis limit; the run stops at 15.
2. No frontier model ran in an agent loop (this reverses P2's Gate 2 follow-up, by the user's decision).
3. Converge resolves about 7.5 points overall and about 11 on the W-BIG veto.
4. The list budget comes from stage 3a's measurement, per size class.
5. Both query styles decide, departing from P2's Gate 1 ruling that only llm-style tasks decide (by the user's decision, because
   llm-style tasks alone cannot fill the task sets).
6. No W-REST confirmation: only 2 W-REST queries pass the eligibility rule, so the claims rest on W-GURU and W-BIG only.
7. The agent loop is the harness's own, not LangChain's; the cells reproduce the practitioner behaviours they stand for.

## Copies of P1 and P2 code

P1 and P2 are finished and stay untouched, so where P3 needs a step they keep private it carries its own copy, and the copies
are free to drift: that is by design. At P3's build the copies match their originals in logic. What limits comparison with
P1 and P2 is listed here; a reader comparing P3's numbers with theirs should read it first.
- Contrast rule: P3 restates P2's contrast classification (margin 3 points, alpha 0.05, the sign-flip test, the paired
  bootstrap and Holm, imported from P2) for its own cells and metric. The rule is the same; the bootstrap is seeded by P3's
  own contrast names, so P3's equivalence bounds come from different resamples than P2's would on the same differences.
- Metric and tasks: P3 decides on primary success of a whole plan (every gold operation covered by a valid request within 8
  tool calls), on llm-style and human-persona tasks together; P2 decided on request validity of one request on llm-style
  tasks and on factual accuracy. P3's success rates are not P2's request validity, and the two are not compared directly.
- Reference-chain depth (the preflight's deepest-chain input): a copy of P2's measure, same logic.
- Embedding clip: a copy of P1's re-check clip (cl100k_base, the same back-off). Its limit is P1's re-check limit, passed in
  through the embedder, so texts are cut where P1 cut them and the cached vectors' keys match.
- Phase 0's grader on W-BIG: P2's loader reads W-GURU only, so P3 loads it a second time and points that copy at the W-BIG
  documents. The grading rule is P2's, applied to W-BIG documents through that repointed copy.

## Budget

USD 8.50 hard cap (Spend); about 5 to 6 hours wall clock expected, at most about 11; the machine stays usable during the run.

## Out of bounds

Default (section 3). No frontier model, no free endpoint, no Kaggle. Not decided here: the enum guard, Postman normalisation
and the store choice (phase 4); whether the product ships an API embedding model by default (the promotion brainstorm; bge-small
stays the offline fallback); promoting the P2 default into the product package; reopening the retrieval core, the assembly
default or the carried LLMs.

---

# Experiment: Strict tool schemas or validate-and-return against enum hallucination?

Slug: P4-enum-guard
Status: not run; no reason recorded.
Mode: implementation
Caller: research, paper.md section 9.4; answers enum-guard
Drafted: 2026-11-07; amended 2026-11-09

## Question

Decide how filter tools constrain enum arguments (HTTP method, tag, enum values). Anthropic strict
tool use constrains sampling to the schema [74]; LangChain validates after emission [91].

## What varies

Design factor G (section 2.1).

## Arms

- control: none (plain str argument).
- validate: Literal enum in args_schema, validation error returned to the model.
- strict: provider grammar-constrained tool use with the same Literal schema; not runnable if the
  carried LLM's provider does not offer it, which is reported as a support result.

## Held fixed

The explicit-arm agent from P3-agent with the carried LLM; 200 queries that mention enum values, 20
percent with values absent from the spec, built from spec enum sets before the run.

## Measured

Performance: invalid-argument rate, task success, extra LLM calls.
Support: provider availability of strict mode.
Complexity: lines of code.
Feel, judged, tiebreak only: none.

## Correctness

Graders check argument membership in the spec's enum sets.

## Hypothesis

strict drives invalid arguments to zero at no extra calls; validate reaches near zero at 1-2 extra
calls on the affected queries.

## Decision rule

- Priority: invalid-argument rate, then extra calls, then complexity; prefer the provider-agnostic
  arm when within 1 point.

## Budget

Default; free tiers only.

## Out of bounds

Default (section 3).

---

# Experiment: Normalise Postman collections natively or via conversion to OpenAPI-like records?

Slug: P4-postman-normalise
Status: not run; no reason recorded.
Mode: implementation
Caller: research, paper.md section 11.1; answers postman-normalise
Drafted: 2026-11-07; amended 2026-11-09

## Question

Decide the Postman adapter. No maintained Postman v2.1 to OpenAPI converter exists (paper section
7.2), so the choice is between a native adapter and a custom converter feeding the OpenAPI pipeline.

## What varies

The Postman adapter: collection file -> units.

## Arms

- control: RecursiveJsonSplitter over the raw collection.
- naive: one unit per request item, raw JSON.
- native: one unit per request with folder breadcrumb, effective auth type (inherited), variable
  names and defining scopes, body mode, url parts; {{var}} left unresolved; responses' duplicated
  originalRequest dropped.
- via-openapi: convert each request to an OpenAPI-like operation record, then run the OpenAPI
  partitioner.

## Held fixed

Workload W-PM; the retrieval configuration carried from P1-retrieval (embedded text and retriever).

## Measured

Performance: request recall@5, MRR, tokens per unit.
Support: maintenance of any converter used.
Complexity: lines of code.
Feel, judged, tiebreak only: maintainability.

## Correctness

Every request in a collection appears in exactly one unit; effective auth matches the corpus
fixtures (Postman's inheritance rule) for every request.

## Hypothesis

native and via-openapi tie on recall; native is simpler because it skips schema synthesis.

## Decision rule

- Priority: recall@5, then complexity.

## Budget

Default.

## Out of bounds

Default (section 3).

---

# Experiment: Which store for the MVP index?

Slug: P4-mvp-store
Status: not run; no reason recorded.
Mode: implementation
Caller: research, paper.md section 11.2; answers mvp-store
Drafted: 2026-11-07; amended 2026-11-09

## Question

Decide the MVP store. Qdrant has the best documented nested filters and named vectors; pgvector +
jsonb keeps everything in Postgres; an in-process index needs no service.

## What varies

The index backend behind one interface: upsert(units), query(vector, text, filters, k).

## Arms

- control: in-process (numpy cosine + a Python BM25 + dict filters).
- naive: Chroma (flat metadata; nested fields flattened to dotted keys).
- qdrant: Qdrant in local mode (qdrant-client, no service) with payload indexes and named vectors.
- pgvector: Postgres + pgvector + jsonb GIN through an embedded Postgres wheel (no Docker on the
  machine); not runnable if the wheel will not install, which is reported.

## Held fixed

The 50 W-GURU documents and query set; filters and indexes from P1-retrieval's carried
configuration.

## Measured

Performance: p50 and p95 query latency, index size on disk, ingest time.
Support: maintenance (matrix.md), licence.
Complexity: lines of adapter code, services required.
Feel, judged, tiebreak only: operational burden.

## Correctness

All arms return identical top-k ids for exact (non-approximate) queries.

## Hypothesis

control is fast enough below about 100k units; qdrant wins filtered latency at scale.

## Decision rule

- Priority: correctness, then complexity (services required), then p95 latency.

## Budget

Default.

## Out of bounds

Default (section 3).
