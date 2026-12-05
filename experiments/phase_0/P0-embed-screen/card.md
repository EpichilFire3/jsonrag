# Experiment: Does the embedding model change which chunk unit wins?

Slug: P0-embed-screen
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

## Credentials (operational, revised at dispatch 2026-11-09)

API keys are in /home/sahil/.config/jsonrag/keys.env (mode 600, shell KEY=value lines): GROQ_API_KEY,
KAGGLE_API_TOKEN, OPENROUTER_API_KEY. There is no GEMINI_API_KEY and no kaggle.json. Load a key into
the environment of the one process that needs it; never print, log, copy or commit a value, never
put one on a command line (use curl -H @file or a library reading the environment), and never write
one into the subrepo. If a key an arm needs is absent or rejected when that arm runs, report the arm
as not runnable for that reason, apply the decision rule to the arms that ran, mark the verdict
partial, and say what the missing arm would add.

## Context from docs/research/jsonrag/experiments.md (verbatim; sections the card refers to)

### 2.2 Environment factors (we do not choose; screened in phase 0)

| factor | buckets and candidate per bucket | screen |
|---|---|---|
| M embedding model | small open: BAAI/bge-small-en-v1.5 (384 dims, 512-token input); long-context open: nomic-ai/nomic-embed-text-v1.5 (8192-token input; bge-m3 as fallback); code-aware open: jinaai/jina-embeddings-v2-base-code (8192-token input); frontier API: OpenAI text-embedding-3-large via OpenRouter (paid, approved, capped) | P0-embed-screen |
| L LLM | small open: openai/gpt-oss-20b on Groq's free tier (21B MoE, about 3.6B active; Groq has no 7-8B Llama any more); medium open: google/gemma-4-31b-it (dense 31B; OpenRouter, free variant first); large open: DeepSeek and Kimi (cheapest OpenRouter provider that accepts data_collection "deny"; no free variant exists); frontier: a GPT or Claude model, paid, chosen by the user from cost estimates built on the open arms' measured token usage, and run only after approval | P0-llm-screen |

Exact model versions are pinned in each run's record, not here, because hosted catalogues change.

### 2.3 Blocking factors (stratified, never screened away)

- Q query style: llm-style versus human-persona style (LLM-authored with the HumanMCP persona method
  [61], not human-validated). Always reported separately, because synthetic queries overstate
  retrieval quality [61].
- Z workload and spec size: per workload and per operation-count quartile of W-GURU.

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
  `usage.cost` OpenRouter returns) is logged to `costs.tsv` in the subrepo; the OpenRouter credit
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
  once.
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
| W-GURU | 50 OpenAPI documents from APIs.guru [138], commit f04b8d0b, rank-based operation-count quartiles 13/13/12/12, seed 20261109 | open licences only, recorded per document (APIs.guru's CC0 covers only its own contributions, not provider specs) | 50 | 1,004 | 500 (250 llm-style, 250 human-persona style; 100 field-level with a gold pointer; 42 need two operations) |
| W-BIG | Stripe spec3.json (commit 6360907c), GitHub api.github.com.json (2f8f80e4), Kubernetes swagger.json (324e2833) [137] | MIT; MIT; Apache-2.0 | 3 | 3,056 | none (documents only) |
| W-PM | 20 public Postman Collection v2.1 files with nested folders, collection variables and inherited auth; plus effective-auth fixtures for every request | MIT, Apache-2.0, BSD-3-Clause, UPL-1.0, per collection (all vendor- or author-owned repositories) | 20 | 1,762 requests | 200 (100 llm-style, 100 human-persona style) |

Notes that bear on validity:

- W-GURU and W-PM queries and gold labels were written by an AI agent (Claude, no LLM API), with
  target operations drawn by seeded random choice before any query text was written. "Human-persona
  style" queries are LLM-authored with the HumanMCP persona method [61] and have not been validated
  by people; they must not be described as human-written. To guard against authoring bias, phase 1
  tunes on W-GURU and confirms on W-REST and W-SOC, which other authors wrote, and the model that
  wrote the queries is not the only LLM under test.
- Licence screening: 20 of the first 50 W-GURU documents carried no licence (19) or a copyleft
  licence (1) and were replaced by openly licensed documents from the same size quartiles, drawn by a
  recorded seeded rule, with 200 new queries written the same way.
- Stripe has 120 component schemas on reference cycles, GitHub none, Kubernetes 5.
- Six RestBench gold calls that did not match the spec were corrected and logged.
- In W-SOC a query spans the five services of one domain, so its document is the domain directory;
  116 gold operations share a method and path across services of the same domain.
- No collection in W-PM uses folder-level variables (none found in about 640 candidates).
- Eight W-GURU documents have a single operation, so their queries share one gold operation.
- Task sets for P0-llm-screen, P2-assembly and P3-agent (request construction and factual
  questions) are derived from W-GURU queries whose gold operation has required parameters or a
  request body. The 200 enum queries of P4-enum-guard are built from spec enum sets before that run.

---

## 5. Resources

Local machine: 12 CPU cores, about 7 GB RAM (about 3 GB free), no GPU, no Docker. Hosted services
for the rest (check current limits and prices before each run; they change often). Credentials are
in /home/sahil/.config/jsonrag/keys.env (mode 600): GROQ_API_KEY, KAGGLE_API_TOKEN,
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

Edit: `json-rag -> jsonrag for consistency`
