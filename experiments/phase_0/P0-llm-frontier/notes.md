# Notes: P0-llm-frontier

Started 2026-11-09 16:35 IST (11:05:44 UTC). Budget 30 minutes wall clock; spend cap USD 1.50 logged.

## Environment

- OS: Linux 5.15.167.4-microsoft-standard-WSL2 (WSL2), x86_64.
- CPU: AMD Ryzen 5 5500U with Radeon Graphics, 12 logical cores; no scaling_governor file (WSL2).
- Python 3.12.16 (uv 0.13.7 venv in the subrepo); tiktoken 0.14.0, jsonschema 4.26.0, referencing 0.37.0,
  httpx 0.28.1, numpy 2.5.4, ruamel.yaml 0.19.1, jsonpointer 3.10, exrex 0.12.0 (same set as P0-llm-screen).
- Main repo: /home/sahil/projects/jsonrag at 62fb1b484e86684db428dd3d12c2ea9e31d8d22c, dirty
  only by the untracked docs/CONTEXT.md (no tracked change).
- Harness copied from /home/sahil/projects/jsonrag/.experiment/P0-llm-screen at tag harness-lock
  (P0-llm-screen commit b83e8c8d932a79b883c276b141a99154456a189e); every
  copied file checked byte-identical to the tag; tasks.json sha256 feb42aae...91ab1 matches.
- Control: not code. The carried arms' rows are read from P0-llm-screen/runs/control.tsv (DeepSeek
  deepseek/deepseek-v4.1-flash) and runs/medium.tsv (Gemma google/gemma-4-31b-it), at P0-llm-screen commit
  3cc526c7b0b592af089df121a17596e287b1a87d.
- Corpus: eval/corpus/data/w-guru; verify before the run: 421/421 SHA256SUMS, 0 failures.
- Endpoints: OpenRouter chat completions, credits, and the model catalogue
  (https://openrouter.ai/api/v1/models/anthropic/claude-sonnet-5.5/endpoints).
- Machine load at setup: load average about 12 on 12 cores, from the parallel P0-embed-screen run (local
  embedding builds and its own OpenRouter embedding calls).
- Catalogue at setup (16:40 IST): anthropic/claude-sonnet-5.5 resolves to claude-sonnet-5.5-20260928 on 10
  endpoints (Anthropic, Google Vertex global/us/europe, Amazon Bedrock global/us-east-1/eu-west-1, Azure
  global/us, Claude Platform on AWS); USD 2 / 10 per million at global endpoints, 2.2 / 11 at regional ones;
  no endpoint lists temperature or seed among supported parameters.

## Rulings

Ruling: Two files are added to the copied harness (harness/cap_launch.py, harness/compare.py) plus harness/README.frontier.md; no copied file is changed - the card holds the copied harness fixed and asks for a USD 1.50 cap the copied llm.py (USD 2.00) does not enforce, and for frontier-minus-carried comparisons analyze.py does not compute (it compares only with an arm named control in its own runs/) - if "only arms/frontier/arm.json is new" was meant to forbid any added file, the cap would rest on the 5-task projection alone and the comparison would be done by hand.
Ruling: The copied harness/README.md stays verbatim and this experiment's commands are in harness/README.frontier.md - editing the copied README would break the byte-for-byte copy - none.
Ruling: arms/frontier/arm.json carries provider {"data_collection": "deny"} exactly as the card states, without the "sort": "price" the P0-llm-screen arms used - the card spells the provider object out; every global endpoint has the same price, so sorting would change little - routing may spread across Anthropic, Vertex, Bedrock and Azure deployments of the same pinned version.
Ruling: The harness dry-run before the lock is done on the read-only carried data (compare.py run with Kimi's P0-llm-screen rows standing in for the frontier; it reproduces P0-llm-screen's published validity, C1, C2 and Kimi-minus-control numbers exactly) plus a zero-task launcher run (key read, no call); the paid 5-task frontier dry run happens after the lock, as the card's gate and spend projection - the request-building, calling and grading code is the already-locked P0-llm-screen code, and running paid calls before the lock would mean re-grading pre-lock replies - none.
Ruling: All commands run with PYTHONDONTWRITEBYTECODE=1, so importing corpuslib and verify from the main repo writes no bytecode into eval/corpus/__pycache__ - the main repo is read-only - none.
Ruling: The A/A floor in the decision rule is the frontier arm's own |rep2 - rep1| validity difference on stub-minified, in points (as analyze.py defines aa_floor_points); the discordant count is reported beside it - the card says "the A/A floor" and the frontier is the only arm sampled without temperature 0 - a floor of 0 with discordant tasks in both directions understates sampling noise.
Ruling: The decision rule is applied to point estimates; a carried effect of exactly 0 has no sign that the frontier can oppose, so "diverge" on such a contrast is impossible; if neither agree nor diverge holds the outcome is reported as "neither" and goes to the user - the carried C2 effects are both exactly 0, and the card's two branches do not cover a nonzero frontier C2 outside its floor - a reader may prefer to treat a nonzero C2 against a zero carried C2 as a divergence when it exceeds 3 points; the numbers are reported so either reading can be applied.
Ruling: The OpenRouter credit balance is shared with the parallel P0-embed-screen run, which is making paid embedding calls at the same time, so the before/after balance difference includes its spend; the logged usage.cost sum is this run's cost - none for the result; the balance delta is reported as an upper bound.
Ruling: The measurement lock is taken for the 40-task measured run even though nothing is timed - the metric is validity, which CPU contention cannot move; taking it keeps the protocol - none. For the same reason the load average is recorded but no row is rerun for load.
Ruling: The run stops at the frontier arm's first call and the status is card rejected, not a disqualified arm and not a fix attempt - OpenRouter answered the first dry-run request with 400 "Reasoning is mandatory for this endpoint and cannot be disabled." (provider_name null, so the rejection is OpenRouter's, before any provider), and the public catalogue lists anthropic/claude-sonnet-5.5 with reasoning.mandatory = true, supported efforts max/xhigh/high/medium/low and no "none"; the card fixes "reasoning disabled", and its approved costed design (USD 0.80 expected, USD 1.50 cap, 1,024 output tokens) assumes no reasoning, so enabling reasoning would be running a reinterpreted card with a different cost shape and a new confound (the carried arms ran with reasoning off) - if the user would have accepted reasoning at "low", about 25 minutes of budget are left unused; the frontier comparison is not made either way until the card is revised.

## Spend and balance

- Logged cost: USD 0 (no reply was returned; costs.tsv was never created).
- OpenRouter balance: before total_usage 0.880993472 (11:10:03 UTC), after 0.900555092 (11:10:59 UTC). The
  USD 0.0196 difference is the parallel P0-embed-screen run's embedding spend, not this run's.

## Second run, revised card (claude-sonnet-5, reasoning effort none)

Started 2026-11-09 16:43 IST (11:13:47 UTC) against the card at tag `card` (commit 9584594, intact).
Budget 30 minutes wall clock from this start; spend cap USD 1.50 logged.

- Main repo now at 9c3106a2ee1482eefb542685fd2fd45836006a8c, dirty only by the untracked docs/CONTEXT.md.
- P0-llm-screen source unchanged: harness-lock b83e8c8d, HEAD 3cc526c7; the 11 copied harness files re-checked
  byte-identical to its `git archive harness-lock harness/`.
- Catalogue at 16:44 IST: anthropic/claude-sonnet-5 resolves to anthropic/claude-sonnet-5-20260630 on 10
  endpoints (Anthropic, Claude Platform on AWS, Google Vertex global/us/europe, Amazon Bedrock
  global/us-east-1/eu-west-1, Azure global/us); USD 2 / 10 per million at global endpoints, 2.2 / 11 regional;
  reasoning: mandatory false, default_enabled true, efforts max/xhigh/high/medium/low/none, default high;
  no endpoint lists temperature or seed.
- Load average at start about 12 on 12 cores (parallel P0-embed-screen).
- Measurement lock taken at 11:15:17 UTC (pid of the shell 6505); no other holder.

Ruling: The harness is amended once (tag harness-lock-2): compare.py's --frontier-model default changes from anthropic/claude-sonnet-5.5 to anthropic/claude-sonnet-5 and README.frontier.md records the amendment; the harness-lock gate rows are voided and rerun - the README's compare command must select the revised arm without a hand-typed flag so a reader can rerun the row; no frontier measurement existed to void - none; passing --frontier-model by hand would have given the same numbers.
Ruling: The card's "reasoning effort none" is sent as OpenRouter's unified parameter reasoning {"effort": "none"} (replacing {"enabled": false}) - the catalogue lists "none" among Sonnet 5's supported efforts and reasoning is on by default, so leaving it out would enable reasoning - if OpenRouter mapped "none" to something other than reasoning off, reasoning tokens would show it; every reply reports 0 reasoning tokens.
Ruling: Cells whose pointers-minified render is byte-identical to stub-minified (operations with no $ref) reuse the cached stub-minified rep1 reply, as the copied harness does for every arm - the cache key is the request body, unchanged from P0-llm-screen, so the carried arms were treated the same way - for those tasks C1 is 0 by construction, which pulls every arm's C1 toward 0 equally.
Ruling: The temperature 0 and seed the copied harness sends are dropped by OpenRouter for this model (no endpoint supports them; require_parameters is not set), so the frontier samples at its default temperature; this is the departure from section 3 the card names, and the A/A cell measures it - approved on the card - C1 and C2 for the frontier carry sampling noise the carried arms (temperature 0) have less of.

Outcome and spend (second run):
- Lock released 11:24:41 UTC. Measured run 11:16:41 -> 11:24:36 UTC, 3 workers, 0 retries (every reply on its first attempt; no 429 met).
- Providers: Claude Platform on AWS 199 calls, Amazon Bedrock 1; resolved model anthropic/claude-sonnet-5 on every reply; reasoning tokens 0 on every reply.
- Logged cost USD 1.116094 over 195 fresh calls (cap 1.50); dry-run projection was 0.855, the full set's renders are larger than the first five tasks'. Balance total_usage 0.915561772 (11:15:04 UTC) -> 2.031655772 (11:25:28 UTC), delta 1.116094, equal to the logged sum (the read at 11:24:41 UTC lagged at 2.015821772).
- Input tokens per call (Claude counter) mean 1,945 against the card's o200k estimate of 1,235 (o200k mean here 1,235); the Claude tokenizer counts about 1.58x o200k on this content, which is why cost ran above the card's USD 0.80 estimate.

Ruling: Status is inconclusive with rule outcome "neither", not "agree" and not "no difference" - C1 agrees (+5.0, same sign as +5.0 and +10.0), but the frontier's C2 is -2.5 against carried effects of exactly 0, and the A/A floor the rule allows is 0 (0/40 discordant at 100 percent validity), so "agree" fails on C2 by one task; "diverge" cannot hold (carried C2 has no sign, and 2.5 < 3-point margin); reading the result as agree would be reinterpreting the rule - if the user reads a one-task, p = 1.0, sub-margin C2 as agreement, the carry decision is simply "proceed with the carried pair".
- Correction to the line above on retries: the raw records show 172 replies on the first attempt and 28 after retries (2 attempts: 4, 3: 6, 4: 11, 5: 7). The copied llm.py retries transport errors, 429 and 5xx without logging which, so the rate-limit or overload responses met are not distinguishable; every call eventually returned and none was dropped.

Edit: `json-rag -> jsonrag for consistency`
