# Experiment: Do LLMs of different capability respond to assembly choices the same way?

Slug: P0-llm-screen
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

## Addendum 1 (2026-11-17, completing the small arm)

Approved by the user on 2026-11-17, after the verdict at commit 3cc526c. Where this addendum and the
text above differ, this addendum wins.

What: run the small arm's remaining 9 of 40 task blocks (openai/gpt-oss-20b on Groq's free tier,
reasoning_effort "low") under the locked harness (tag harness-lock, unchanged), so the small arm is
complete. The 31 finished blocks are kept as they ran: their cached replies are reused and not
re-sampled (the user declined a drift re-check of old blocks). No other arm runs. No OpenRouter
call: zero spend.

Rule (the user's reading, fixed before the run; replaces "Unstable" above): a bucket is a size
class: large (the control, DeepSeek v4.1 Flash), medium (Gemma 4 31B), small (gpt-oss-20b). Kimi is
a large-class model, not a bucket of its own. With the small arm complete, compute its divergence
from the control as above: the largest absolute difference in the C1 or C2 effect, on point
estimates, paired over the 40 tasks. If it exceeds the medium arm's divergence (5.0 points), carry
the control plus small into phases 2 and 3; otherwise carry the control plus medium (the current
carry). A tie keeps medium. The Stable branch cannot apply: C1 is already unstable across the
finished arms.

Report: an addendum section at the end of verdict.md with the full-40 small arm (validity per
render, C1 and C2 with paired bootstrap intervals and sign-flip p, A/A, small minus control), the
rule's outcome under this addendum, the dates on which the 31 and the 9 blocks ran, and token usage.
The verdict text above that section stays as it is.

Budget: 60 minutes wall clock. Groq free tier: 1,000 requests per day, 8,000 tokens per minute,
200,000 tokens per day. If Groq stops the arm again, report it partial as before.

Out of bounds: as above, plus no CPU-heavy work (no test suites, builds or benchmarks beyond the
harness selftest and corpus verify): the machine is hosting a recorded run that measures retrieval
latency.

Edit: `json-rag -> jsonrag for consistency`
