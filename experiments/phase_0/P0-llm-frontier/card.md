# Experiment: Does a frontier model respond to assembly choices the way the carried open models do?

Slug: P0-llm-frontier
Mode: implementation
Caller: follow-up of P0-llm-screen (record .experiment/P0-llm-screen.md)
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
  /home/sahil/projects/jsonrag/.experiment/P0-llm-screen/runs/control.tsv (DeepSeek) and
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

The harness, copied verbatim from /home/sahil/projects/jsonrag/.experiment/P0-llm-screen at its tag
`harness-lock` (`git archive harness-lock harness/`), including tasks.json (sha256 must match the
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

Phase 0 outcome, L (P0-llm-screen, decided 2026-11-09): phases 2 and 3 carry
deepseek/deepseek-v4.1-flash and google/gemma-4-31b-it. The C1 effect (inline-stub minus pointers)
had the same sign for every model (+5.0 to +12.5 points) and C2 (compact minus pretty) was flat, but
the large and medium models sat at 90-97.5 percent validity, so the spread between models (7.5
points, Kimi versus DeepSeek, p = 0.25) is not a demonstrated difference. The user carried one model
per size class rather than the rule's literal pair (DeepSeek + Kimi). gpt-oss-20b ran 31 of 40 tasks
before Groq's 200,000 tokens per day stopped it. Spend: USD 0.29. The frontier bucket runs as
P0-llm-frontier.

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
