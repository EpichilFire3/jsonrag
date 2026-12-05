# Verdict: Does a frontier model respond to assembly choices the way the carried open models do?

Status: inconclusive
Recommend: none (the card recommends no design). Rule outcome "neither": C1 agrees in sign with both carried arms, but the frontier's C2 is -2.5 points (one task of 40) against carried C2 effects of exactly 0, outside the A/A floor of 0 and inside the 3-point margin, so neither "agree" nor "diverge" holds as written; the carry decision goes to the user.
Stopped by: completion (about 13 of 30 minutes; USD 1.116 of the USD 1.50 cap).
Measured under: harness tag harness-lock-2 (one amendment, below). Main repo 9c3106a2ee1482eefb542685fd2fd45836006a8c, dirty only by untracked docs/CONTEXT.md. Control: no code; carried rows read from /home/sahil/projects/jsonrag/.experiment/P0-llm-screen/runs/control.tsv (DeepSeek) and runs/medium.tsv (Gemma), P0-llm-screen commit 3cc526c7; harness copied from P0-llm-screen tag harness-lock (b83e8c8d).

This is the second run of this subrepo. The first (verdict at commit f60ff38) returned card rejected because OpenRouter makes reasoning mandatory for anthropic/claude-sonnet-5.5; the card was revised to anthropic/claude-sonnet-5 with reasoning effort "none" and re-approved (tag `card`, commit 9584594, verified intact).

## Results

Validity per render, 40 tasks, rep1, in percent. C1 = stub-minified - pointers-minified; C2 = stub-compact - stub-pretty; points, paired bootstrap 95 percent interval (10,000 resamples) and paired sign-flip p (10,000 permutations).

| Arm | Gate | pointers-min | stub-min | stub-pretty | stub-compact | C1 [CI] p | C2 [CI] p | A/A (discordant) |
|---|---|---|---|---|---|---|---|---|
| frontier: anthropic/claude-sonnet-5 | pass (selftest 391/0, tasks.json sha match, dry run 25/25 graded) | 95.0 | 100.0 | 97.5 | 95.0 | +5.0 [+0.0,+12.5] 0.495 | -2.5 [-7.5,+0.0] 1.000 | 0.0 (0/40) |
| carried: deepseek/deepseek-v4.1-flash (read) | P0-llm-screen | 90.0 | 95.0 | 97.5 | 97.5 | +5.0 [+0.0,+12.5] 0.503 | 0.0 [0,0] 1.000 | 0.0 (0/40) |
| carried: google/gemma-4-31b-it (read) | P0-llm-screen | 85.0 | 95.0 | 95.0 | 95.0 | +10.0 [+2.5,+20.0] 0.125 | 0.0 [0,0] 1.000 | 0.0 (0/40) |

Frontier effect minus carried effect, paired by task (n = 40):

| | C1 delta [CI] p | C2 delta [CI] p |
|---|---|---|
| frontier - DeepSeek | 0.0 [-10.0,+10.0] 1.000 (~) | -2.5 [-7.5,+0.0] 1.000 (~) |
| frontier - Gemma | -5.0 [-15.0,+5.0] 0.625 (~) | -2.5 [-7.5,+0.0] 1.000 (~) |

Decision rule (card), on point estimates:

- C1: frontier +5.0, DeepSeek +5.0, Gemma +10.0 -> same sign -> agree.
- C2: frontier -2.5, DeepSeek 0, Gemma 0. Same sign fails (carried have no sign); |-2.5| > floor 0, so the floor clause fails -> not agree. Diverge needs carried effects with a sign and |effect| > 3 -> not diverge.
- Outcome: neither (see the ruling on this case, made before the run).

The C2 difference is one task: guru-27-04, where the stub-compact reply sent NextToken "" (fails the schema pattern ^[A-Za-z0-9+/=]{1,2048}$) and the stub-pretty, stub-minified (both reps) and pointers replies were valid. guru-09-03 failed stub-pretty, stub-compact and pointers-minified alike by hitting the 1,024-token cap (unparseable), and cancels out of C2; the carried arms also failed guru-09-03 (unparseable on every render).

Hypothesis check: validity near the ceiling holds (95.0 to 100.0); C1 positive holds; C2 "flat" holds within the margin (-2.5, one task) but is not exactly 0 as the carried arms' are.

Noise floor: frontier A/A (stub-minified rep2 - rep1) = 0.0 points, 0/40 discordant, both reps at 100 percent validity, at the model's default temperature. Runs per arm: one pass, 40 tasks x 5 calls (200 calls; 195 fresh, 5 cache hits where the pointers render equals the stub render). Test: paired bootstrap 95 percent interval and paired sign-flip test. Every delta between frontier and carried arms is `~` (all intervals span 0, p >= 0.62).

Token usage per call (OpenRouter-reported Claude tokens; o200k in brackets):

| render | input mean | input p90 | output mean | output p90 | cap hits |
|---|---|---|---|---|---|
| pointers-minified | 1,229 (735) | 1,833 | 171.5 | 242 | 1/40 |
| stub-minified (both reps) | 2,038 (1,264) | 3,721 | 160.4 | 252 | 0/80 |
| stub-pretty | 2,542 (1,716) | 4,924 | 202.8 | 334 | 1/40 |
| stub-compact | 1,879 (1,194) | 3,371 | 191.9 | 330 | 1/40 |
| all | 1,945 (1,235) | 3,690 | 177.4 | 303 | 3/200 |

Reasoning tokens: 0 on all 200 replies.

Complexity: none (card). Feel: none (card).

Support: OpenRouter routed 199 calls to Claude Platform on AWS and 1 to Amazon Bedrock, all under provider data_collection "deny", all resolving to anthropic/claude-sonnet-5 (catalogue version claude-sonnet-5-20260630). Rate limits: no call failed; 28 of 200 calls needed retries (2 to 5 attempts) after transport, 429 or 5xx responses that the copied llm.py does not log by kind.

Cost: USD 1.116094 logged (usage.cost) over 195 fresh calls, below the USD 1.50 cap. Credit balance total_usage 0.915561772 before (11:15:04 UTC) -> 2.031655772 after (11:25:28 UTC); the delta, 1.116094, equals the logged sum. total_credits 10 throughout; remaining about USD 7.97. Cost exceeded the card's USD 0.80 estimate because Claude's tokenizer counts about 1.58x o200k on this content (1,945 vs 1,235 input tokens per call); the 5-task dry run projected 0.855.

## Eliminated

- None. There is one measured arm; the carried arms are read, not run. Nothing was disqualified or dominated.

## Trade-off

Not applicable (no design is chosen). For the user's carry decision: the frontier model sits at or above the carried pair's validity on every render (95 to 100 percent), shows the same C1 sign, and its C2 differs from theirs by one task in 40 with p = 1.0. If that is read as agreement, phases 2 and 3 proceed with the carried pair and the frontier re-checks only the final configuration; if the rule is read literally, the result is unresolved on C2 and the decision is yours.

## Feel

None on the card.

## Support sources

- OpenRouter model catalogue, Claude Sonnet 5 endpoints (providers, prices, supported parameters; read 2026-11-09): https://openrouter.ai/api/v1/models/anthropic/claude-sonnet-5/endpoints
- OpenRouter model list (reasoning: mandatory false, default_enabled true, efforts include none, default high): https://openrouter.ai/api/v1/models
- OpenRouter reasoning tokens docs (effort "none" disables reasoning; rejected by models with mandatory reasoning): https://openrouter.ai/docs/use-cases/reasoning-tokens
- OpenRouter provider routing docs (data_collection "deny"; providers ignore unknown parameters unless require_parameters is set): https://openrouter.ai/docs/features/provider-routing

## Invalid conclusions checked

- One run, or one workload, proves it: one pass on 40 W-GURU tasks, as the card approved. Nothing here generalises beyond W-GURU request construction; the A/A cell is a single repeat.
- A statistically detectable difference is automatically worth adopting: no frontier effect or frontier-minus-carried delta is statistically detectable; nothing is adopted.
- A microbenchmark win proves an application win: no win is claimed; validity of single-operation request construction is not task success in an agent loop.
- A win on the tuning workload proves a win everywhere: no tuning was done; W-REST and W-SOC were not run.
- A difference inside the noise floor is a trend: the C2 -2.5 is outside the A/A floor of 0, but that floor comes from a cell at 100 percent validity with 0 discordant tasks and understates sampling noise at default temperature; it is reported as one task, not a trend, and every between-arm delta is `~`.
- Fewer lines means less complexity: not applicable (no code arms).

## Rulings

- Ruling: Two files are added to the copied harness (harness/cap_launch.py, harness/compare.py) plus harness/README.frontier.md; no copied file is changed - the card holds the copied harness fixed and asks for a USD 1.50 cap the copied llm.py (USD 2.00) does not enforce, and for frontier-minus-carried comparisons analyze.py does not compute (it compares only with an arm named control in its own runs/) - if "only arms/frontier/arm.json is new" was meant to forbid any added file, the cap would rest on the 5-task projection alone and the comparison would be done by hand.
- Ruling: The copied harness/README.md stays verbatim and this experiment's commands are in harness/README.frontier.md - editing the copied README would break the byte-for-byte copy - none.
- Ruling: arms/frontier/arm.json carries provider {"data_collection": "deny"} exactly as the card states, without the "sort": "price" the P0-llm-screen arms used - the card spells the provider object out; every global endpoint has the same price, so sorting would change little - routing may spread across Anthropic, Vertex, Bedrock and Azure deployments of the same pinned version.
- Ruling: The harness dry-run before the lock is done on the read-only carried data (compare.py run with Kimi's P0-llm-screen rows standing in for the frontier; it reproduces P0-llm-screen's published validity, C1, C2 and Kimi-minus-control numbers exactly) plus a zero-task launcher run (key read, no call); the paid 5-task frontier dry run happens after the lock, as the card's gate and spend projection - the request-building, calling and grading code is the already-locked P0-llm-screen code, and running paid calls before the lock would mean re-grading pre-lock replies - none.
- Ruling: All commands run with PYTHONDONTWRITEBYTECODE=1, so importing corpuslib and verify from the main repo writes no bytecode into eval/corpus/__pycache__ - the main repo is read-only - none.
- Ruling: The A/A floor in the decision rule is the frontier arm's own |rep2 - rep1| validity difference on stub-minified, in points (as analyze.py defines aa_floor_points); the discordant count is reported beside it - the card says "the A/A floor" and the frontier is the only arm sampled without temperature 0 - a floor of 0 with discordant tasks in both directions understates sampling noise.
- Ruling: The decision rule is applied to point estimates; a carried effect of exactly 0 has no sign that the frontier can oppose, so "diverge" on such a contrast is impossible; if neither agree nor diverge holds the outcome is reported as "neither" and goes to the user - the carried C2 effects are both exactly 0, and the card's two branches do not cover a nonzero frontier C2 outside its floor - a reader may prefer to treat a nonzero C2 against a zero carried C2 as a divergence when it exceeds 3 points; the numbers are reported so either reading can be applied.
- Ruling: The OpenRouter credit balance is shared with the parallel P0-embed-screen run, which is making paid embedding calls at the same time, so the before/after balance difference includes its spend; the logged usage.cost sum is this run's cost - none for the result; the balance delta is reported as an upper bound.
- Ruling: The measurement lock is taken for the 40-task measured run even though nothing is timed - the metric is validity, which CPU contention cannot move; taking it keeps the protocol - none. For the same reason the load average is recorded but no row is rerun for load.
- Ruling: The run stops at the frontier arm's first call and the status is card rejected, not a disqualified arm and not a fix attempt - OpenRouter answered the first dry-run request with 400 "Reasoning is mandatory for this endpoint and cannot be disabled." (provider_name null, so the rejection is OpenRouter's, before any provider), and the public catalogue lists anthropic/claude-sonnet-5.5 with reasoning.mandatory = true, supported efforts max/xhigh/high/medium/low and no "none"; the card fixes "reasoning disabled", and its approved costed design (USD 0.80 expected, USD 1.50 cap, 1,024 output tokens) assumes no reasoning, so enabling reasoning would be running a reinterpreted card with a different cost shape and a new confound (the carried arms ran with reasoning off) - if the user would have accepted reasoning at "low", about 25 minutes of budget are left unused; the frontier comparison is not made either way until the card is revised.
- Ruling: The harness is amended once (tag harness-lock-2): compare.py's --frontier-model default changes from anthropic/claude-sonnet-5.5 to anthropic/claude-sonnet-5 and README.frontier.md records the amendment; the harness-lock gate rows are voided and rerun - the README's compare command must select the revised arm without a hand-typed flag so a reader can rerun the row; no frontier measurement existed to void - none; passing --frontier-model by hand would have given the same numbers.
- Ruling: The card's "reasoning effort none" is sent as OpenRouter's unified parameter reasoning {"effort": "none"} (replacing {"enabled": false}) - the catalogue lists "none" among Sonnet 5's supported efforts and reasoning is on by default, so leaving it out would enable reasoning - if OpenRouter mapped "none" to something other than reasoning off, reasoning tokens would show it; every reply reports 0 reasoning tokens.
- Ruling: Cells whose pointers-minified render is byte-identical to stub-minified (operations with no $ref) reuse the cached stub-minified rep1 reply, as the copied harness does for every arm - the cache key is the request body, unchanged from P0-llm-screen, so the carried arms were treated the same way - for those tasks C1 is 0 by construction, which pulls every arm's C1 toward 0 equally.
- Ruling: The temperature 0 and seed the copied harness sends are dropped by OpenRouter for this model (no endpoint supports them; require_parameters is not set), so the frontier samples at its default temperature; this is the departure from section 3 the card names, and the A/A cell measures it - approved on the card - C1 and C2 for the frontier carry sampling noise the carried arms (temperature 0) have less of.
- Ruling: Status is inconclusive with rule outcome "neither", not "agree" and not "no difference" - C1 agrees (+5.0, same sign as +5.0 and +10.0), but the frontier's C2 is -2.5 against carried effects of exactly 0, and the A/A floor the rule allows is 0 (0/40 discordant at 100 percent validity), so "agree" fails on C2 by one task; "diverge" cannot hold (carried C2 has no sign, and 2.5 < 3-point margin); reading the result as agree would be reinterpreting the rule - if the user reads a one-task, p = 1.0, sub-margin C2 as agreement, the carry decision is simply "proceed with the carried pair".

Amendment: harness-lock-2 (commit 8f94284) changed only compare.py's --frontier-model default and added a note to harness/README.frontier.md. It voided the four harness gate rows at harness-lock (tasks sha, selftest, verify before, verify after), all rerun at harness-lock-2; the sonnet-5.5 builds row belongs to the superseded card. No measurement was voided.

## Replay

None. The card fixes one pass with no replay.

## Environment

- OS: Linux 5.15.167.4-microsoft-standard-WSL2 (WSL2), x86_64. CPU: AMD Ryzen 5 5500U, 12 logical cores; no scaling_governor file.
- Python 3.12.16 (uv venv in the subrepo); tiktoken 0.14.0, jsonschema 4.26.0, referencing 0.37.0, httpx 0.28.1, numpy 2.5.4, ruamel.yaml 0.19.1, jsonpointer 3.10, exrex 0.12.0.
- Main repo /home/sahil/projects/jsonrag at 9c3106a2ee1482eefb542685fd2fd45836006a8c, dirty only by untracked docs/CONTEXT.md.
- Harness copied from /home/sahil/projects/jsonrag/.experiment/P0-llm-screen tag harness-lock (b83e8c8d), 11 files byte-identical; tasks.json sha256 feb42aaeb24dae3c60048075f614828501bd56c4e5086d8f035927ecf5791ab1.
- Corpus eval/corpus/data/w-guru: verify 421/421 SHA256SUMS, 0 failures before and after.
- Load average 12 to 14.6 on 12 cores during the run (parallel P0-embed-screen). The metric is validity, which CPU load cannot move; the measurement lock was held 11:15:17 -> 11:24:41 UTC.

## Caveats

- The frontier samples at its default temperature (no endpoint accepts temperature or seed); the carried arms ran at temperature 0. The A/A floor of 0 comes from a cell at 100 percent validity, so it says little about sampling noise elsewhere; a second full pass would measure it.
- 40 tasks, near-ceiling validity: one task moves any effect by 2.5 points, and the intervals are wide (C1 frontier minus Gemma spans -15 to +5).
- W-GURU only, llm-style and human-persona queries pooled as in P0-llm-screen; W-REST, W-SOC, W-PM, retrieval and agent loops not covered.
- One frontier model (Claude Sonnet 5, reasoning off); no GPT model, no reasoning-on setting.
- 199 of 200 calls went to one provider deployment; a different deployment of the same version was not compared.

## Cost

- Wall clock: 11:13:47 -> about 11:28 UTC, about 14 minutes of the 30-minute budget (the first, rejected run took a further 6 minutes earlier).
- Calls: 200 rows, of which the first 25 are the 5-task dry run (kept and reused by the measured run, which added 175); 195 fresh paid calls and 5 cache hits. Paid spend USD 1.116094 logged, equal to the balance delta.

Edit: `json-rag -> jsonrag for consistency`
