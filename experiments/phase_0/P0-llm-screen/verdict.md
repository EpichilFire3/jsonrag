# Verdict: Do LLMs of different capability respond to assembly choices the same way?

Status: recommended
Recommend: carry two models into phases 2 and 3: the control, DeepSeek (deepseek/deepseek-v4.1-flash), plus Kimi (moonshotai/kimi-k2.6). The reason: the C1 effect (inline-stub minus pointers) ranges from +5.0 points (DeepSeek) to +12.5 (Kimi) across the finished arms. That spread of 7.5 points is more than the card's 3-point margin, so the card's rule calls the result unstable. Kimi diverges most from the control. A replay reproduced every C1 point estimate exactly. Caution: the Kimi-minus-control difference is not significant across task sampling (+7.5 points, 95% bootstrap CI [0.0, +17.5], sign-flip p = 0.25). So stability is not shown, but instability is not proven either, and carrying two models is the cautious branch of the rule.
Stopped by: completion, partial for the small arm. Groq's free-tier limit of 200,000 tokens per day stopped gpt-oss-20b after 31 of 40 task blocks, and the card's partial clause was applied.
Measured under: harness tag harness-lock (no amendments). Main repo e3c9f60e018b9406b0df92bcc7a04e57814f3594, clean. No control code was copied, because the repo has no code. The control is the card's DeepSeek arm, and the corpus was read from eval/corpus/data/w-guru.

## Results

Validity is the share of the 40 tasks whose reply grades schema-valid, per render: pointers-minified / stub-minified / stub-pretty / stub-compact.
C1 = stub-minified minus pointers-minified. C2 = stub-compact minus stub-pretty. Both are in points, from paired bootstrap 95% intervals over tasks (10,000 resamples), tested with a two-sided sign-flip permutation test (10,000 permutations).
"vs control" = the arm's effect minus the control's effect, paired by task. `~` means the difference fails the test.

| Arm | Gate | Performance: validity, C1, C2, vs control | Complexity | Support | Feel |
|---|---|---|---|---|---|
| control (DeepSeek v4.1 Flash) | pass (25/25 dry-run replies) | 90.0 / 95.0 / 97.5 / 97.5. C1 +5.0 [0.0, +12.5] p=0.50. C2 0.0 [0.0, 0.0] p=1.00 | none on card | Relace fp4 under deny on every call; MIT; no 429s; USD 0.000062 per call | none on card |
| kimi (Kimi K2.6) | pass (25/25) | 82.5 / 95.0 / 90.0 / 92.5. C1 +12.5 [+2.5, +22.5] p=0.068. C2 +2.5 [0.0, +7.5] p=1.00. vs control: C1 +7.5 [0.0, +17.5] p=0.25 `~`; C2 +2.5 [0.0, +7.5] p=1.00 `~` | none on card | Chutes int4 under deny on every call; modified-MIT; no 429s; USD 0.000589 per call (9.6x control) | none on card |
| medium (Gemma 4 31B) | free endpoint failed (persistent upstream 429); paid endpoint pass (25/25) | 85.0 / 95.0 / 95.0 / 95.0. C1 +10.0 [+2.5, +20.0] p=0.125. C2 0.0 [0.0, 0.0] p=1.00. vs control: C1 +5.0 [0.0, +12.5] p=0.50 `~`; C2 0.0 `~` | none on card | ":free" unusable (Google AI Studio rate-limited upstream); paid via CoreWeave fp4 under deny; Apache-2.0; USD 0.000190 per call | none on card |
| small (gpt-oss-20b, Groq), PARTIAL: 31 of 40 tasks | pass (25/25) | 71.0 / 77.4 / 77.4 / 71.0. C1 +6.5 [-9.7, +25.8] p=0.73. C2 -6.5 [-16.1, 0.0] p=0.50. vs control (31 shared tasks): C1 +3.2 [-12.9, +19.4] p=1.00 `~`; C2 -6.5 [-16.1, 0.0] p=0.51 `~` | none on card | Groq free tier: 1,000 requests per day, 8,000 tokens per minute, 200,000 tokens per day (the last stopped the arm); Apache-2.0; free | none on card |

Noise floor (A/A: the stub-minified cell sampled a second time, bypassing the cache, inside each task block) was rep2 minus rep1 per model:

- control: 0.0 (0 of 40 tasks discordant)
- kimi: -2.5 (1 of 40)
- medium: 0.0 (0 of 40)
- small: 0.0 (0 of 31)

The largest floor is 2.5 points, which is under the 3-point margin. Runs per arm: 1 measured run of 40 tasks x 5 calls, plus 1 replay run for the three OpenRouter arms. Test: paired bootstrap CI and sign-flip permutation test over tasks.

Decision rule on the finished arms (control, kimi, medium), using point estimates as the card states it:

- C1 values were +5.0, +12.5 and +10.0. They share a sign, but the spread is 7.5, which is more than 3, so C1 is unstable.
- C2 values were 0.0, +2.5 and 0.0. The spread is 2.5, which is within 3, so C2 is stable.
- The overall result is unstable. Divergence from the control is 7.5 points for Kimi and 5.0 for medium, so the carried pair is control + Kimi.
- Adding the small arm's partial numbers would not change the pair. It adds a C2 sign conflict (-6.5 against +2.5), and its divergence is 6.5, which is still below Kimi's 7.5.

Token usage, for pricing the frontier arm. Per call, over all 5 cells. Input is the provider's prompt-token count, and o200k is the same prompt counted with o200k_base. Reasoning tokens were 0 for every OpenRouter arm, because reasoning was disabled.

| Arm | input mean / p90 | o200k mean | output mean / p90 | reasoning mean / p90 | cap-hit share |
|---|---|---|---|---|---|
| control | 1,301 / 2,447 | 1,235 | 108 / 142 | 0 / 0 | 0.025 |
| kimi | 1,237 / 2,373 | 1,235 | 133 / 168 | 0 / 0 | 0.025 |
| medium | 1,377 / 2,670 | 1,235 | 153 / 189 | 0 / 0 | 0.025 |
| small (partial) | 1,168 / 2,251 | 1,094 | 138 / 220 | 34 / 70 | 0.013 |

Input by render (control, provider count, mean / p90):

- pointers-minified: 792 / 1,205
- stub-minified: 1,340 / 2,436
- stub-pretty: 1,768 / 3,433
- stub-compact: 1,263 / 2,307

Per-render tables for every arm are in analysis.json and analysis.with-small-partial.json.

The 2.5% cap-hit share is a single task, guru-09-03, in which every model writes a base64 certificate until it reaches the 1,024-token cap. That reply counts as unparseable.

Frontier estimate from these numbers, for 200 calls:

- Volume: about 0.25 to 0.28M input tokens and 0.022 to 0.031M output tokens.
- At USD 2 in / 10 out per million, that is about USD 0.7 to 0.9 with reasoning off.
- If the frontier model must reason and every reply runs to the 1,024-token cap, the ceiling is about USD 2.6.
- A tokenizer other than o200k_base scales the input side.

## Eliminated

- No arm was disqualified, and no arm was dominated. This is a screen of environment levels, not a contest between candidates.
- Not carried, by the decision rule: medium. It diverges 5.0 points from the control, less than Kimi's 7.5.
- Not carried: small. It is partial, so the card's clause keeps it out of the rule. Its partial divergence of 6.5 would not have changed the pair.

## Trade-off

Two models are carried, as a pair and not as alternatives.

- DeepSeek v4.1 Flash is the cheap workhorse: USD 0.000062 per call, the highest or tied-highest validity on every stub render, and the smallest C1 effect.
- Kimi K2.6 is the model on which the reference policy matters most. Pointers-minified validity was 82.5 against 95.0 for stub-minified, and the extra pointers failures were mostly invalid bodies (4) and missing parameters (2), the fields a model cannot see when their schemas stay behind $refs.
- Kimi costs about 9.6 times as much per call.

If the user reads "bucket" as size class rather than arm (see Rulings), the pair becomes control + medium. Gemma 4 31B costs USD 0.000190 per call and has C1 +10.0.

## Response curve

Not applicable (implementation mode).

## Feel

None on the card ("Feel, judged, tiebreak only: none"). No judgement was applied.

## Support sources

- OpenRouter model catalogue, used for ids, prices and supported parameters: https://openrouter.ai/api/v1/models
- OpenRouter endpoints per model, used for providers and prices:
  - https://openrouter.ai/api/v1/models/deepseek/deepseek-v4.1-flash/endpoints
  - https://openrouter.ai/api/v1/models/moonshotai/kimi-k2.6/endpoints
  - https://openrouter.ai/api/v1/models/google/gemma-4-31b-it/endpoints
  - https://openrouter.ai/api/v1/models/google/gemma-4-31b-it:free/endpoints
- The provider actually used comes from each response's `provider` field (runs/*.tsv).
- OpenRouter credits: https://openrouter.ai/api/v1/credits. Before: total_usage USD 0.00000065. After: USD 0.286347. Total credit USD 10.
- Model licences from Hugging Face model metadata:
  - DeepSeek-V4.1-Flash, MIT: https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash
  - Kimi-K2.6, modified-MIT: https://huggingface.co/moonshotai/Kimi-K2.6
  - gemma-4-31B-it, Apache-2.0, licence page https://ai.google.dev/gemma/docs/gemma_4_license: https://huggingface.co/google/gemma-4-31B-it
  - gpt-oss-20b, Apache-2.0: https://huggingface.co/openai/gpt-oss-20b
- Groq limits come from the x-ratelimit-* response headers (1,000 requests per day, 8,000 tokens per minute) and from the 429 body that stopped the run (tokens per day, limit 200,000). Endpoint: https://api.groq.com/openai/v1/chat/completions
- TSCG package metadata (npm search), used for the compact ruling: https://www.npmjs.com/package/@tscg/core. The paper, as cited in paper.md and not fetched: https://arxiv.org/abs/2605.04107

No wider docs crawl was done. The card allows network access only for packages, models, the pinned corpora and the named endpoints.

## Invalid conclusions checked

- One run, or one workload, proves it. One workload: W-GURU, llm-style queries only, 40 tasks. A replay run reproduced the effects, but no second workload was run, so the result says nothing about W-REST, W-SOC or human-persona queries.
- A statistically detectable difference is automatically worth adopting. Nothing between arms is statistically detectable here. The decision follows the card's point-estimate rule, and the cautious branch (two models) was taken.
- A microbenchmark win proves an application win. The task gives the model its gold operation and asks for one request. It does not show retrieval, multi-operation planning or agent behaviour (phase 3).
- A win on the tuning workload proves a win everywhere. There was no tuning here. However, the task draw excludes operations whose stub-pretty render exceeds 6,000 tokens, so nothing is shown about large operations.
- A difference inside the noise floor is a trend. The C2 differences between the finished arms (0.0, +2.5, 0.0) sit at or inside the 2.5-point A/A floor and are read as no difference. The C1 spread of 7.5 is three times the floor, but it fails the permutation test, so it is reported as a point-estimate result, not a trend.
- Fewer lines means less complexity. Not applicable, because the card measures no complexity.

Hypothesis, against the data:

- "C1 favours inline-stub for every model." The direction holds in all four arms (+5.0 to +12.5), but no single arm is significant (p from 0.068 to 0.73).
- "C2 costs the small model accuracy, the medium model less, the large ones none." The direction is consistent: small -6.5 (partial, p=0.50), medium 0.0, large 0.0 and +2.5. None of it is significant.
- "DeepSeek and Kimi agree." Same sign on both effects, but C1 differs by 7.5 points.

## Rulings

Copied from notes.md:

- Task population = single-op llm-style W-GURU queries whose gold operation has a required parameter other than a path parameter, or a request body. Why: this reading reproduces the card's "172" exactly. Counting path parameters too gives 215, and counting only required bodies gives 190. Cost if wrong: if the card meant path parameters to count, 43 eligible tasks were excluded and the draw differs.
- The 40 tasks are drawn with random.Random(20261109).sample over the eligible ids, sorted (153 remain after the 6,000-token stub-pretty limit). Why: the card says "drawn by seed" without naming the seed, and 20261109 is the corpus seed. Cost if wrong: a different seed draws different tasks, nothing else.
- The rendered operation unit is method + path + the operation object, with path-level parameters copied in (the "operation" unit of experiments.md 2.1) and vendor extensions kept. Why: P2-assembly has no code yet, so its textual definitions are implemented here. Cost if wrong: if P2 later strips extensions or drops responses, its renders are smaller than these.
- inline-stub inlines every local $ref in full, every time it occurs. Only a ref already on the current expansion path becomes {"$circular": pointer}. Sibling keys of a $ref are kept where the target lacks them. Why: this is the plain reading of "full inline, revisits as $circular". Cost if wrong: if "revisit" meant any repeated ref, stub renders here are larger than P2's.
- compact is a lossless notation in the spirit of TSCG (JSON structure without quotes where unambiguous), not the @tscg/core package. Why: P2-assembly requires every serialisation to round-trip to the same data, and @tscg/core (npm, v1.4.3) is a lossy compressor that takes tool definitions, not OpenAPI operations. Cost if wrong: if P2 adopts real TSCG output, the C2 contrast here understates how aggressive compact can be, and the small model's C2 effect may be larger in P2.
- The card's token averages (495 / 1,856 / 2,683) are not reproduced. The 172-task population averages 595 / 2,164 / 3,157 o200k tokens here (pointers-minified / stub-minified / stub-pretty), and the drawn 40 average 556 / 1,084 / 1,537. Why it is accepted: the spend estimate is an upper bound either way, and only spend depends on these numbers. Cost if wrong: none for the result.
- The prompt template is written here (run.py, SYSTEM and USER). It is identical for every render and gives no hint about the serialisation. Why: the card holds "the prompt template" fixed without giving one, and a format hint would differ between renders and confound C2. Cost if wrong: a template that explains the compact notation might shrink a compact penalty.
- The grader strips one surrounding Markdown code fence and repairs nothing else. It also:
  - ignores extra undeclared query or header parameters;
  - coerces string values of typed path, query and header parameters before validation;
  - does not assert formats;
  - does not require readOnly properties in requests.

  Why: these mirror how a lenient OpenAPI request validator treats a request. Cost if wrong: a stricter grader would lower every validity rate, roughly equally across renders.
- The correctness gate per LLM arm has three steps:
  1. Builds: the endpoint is reachable, the key is accepted and the model id resolves.
  2. Tests: the 5-task dry run returns a reply for every call, with usage logged (and, on OpenRouter, a provider), inside the spend projection.
  3. Output equals the control: not applicable, because the arms are different models whose outputs are measured, not required to match.

  The harness itself is gated instead, by selftest.py (render round-trips, plus grader positive and negative cases on all 40 tasks) and by the corpus verify. A model that fails the dry run on parse errors alone is not disqualified, because parse failures are part of what is measured.
- Responses are cached by (endpoint, full request body, repeat tag) and reused, in two places. One is across renders whose text is identical: 5 of the 40 tasks have no $ref, so pointers-minified equals stub-minified. The other is from the 5-task dry run into the 40-task run. Why: the card's invariant requires caching and reuse. Cost if wrong: on those 5 tasks the C1 difference is 0 by construction, rather than coming from two independent samples.
- The A/A cell (stub-minified rep2, a second sample that bypasses the cache) runs inside each task block, shuffled with the four renders, rather than as a separate pass. Why: interleaving keeps time drift and provider changes out of the A/A comparison, and keeps blocks complete if the Groq daily limit stops the small arm. Cost if wrong: none.
- The measurement lock is taken for the measured LLM runs even though no wall-clock timing is measured. Why: the metric is accuracy, which CPU contention cannot change, but taking the lock keeps the protocol. Cost if wrong: none.
- The decision rule is applied to point estimates, as the card states it, and an effect of exactly 0 contradicts no sign. Why: with 40 tasks one task is 2.5 points, so "differ by no more than 3 points" allows at most one task of difference between arms; the bootstrap intervals are reported beside the rule. Cost if wrong: a reader who treats 0 as a sign of its own may read "same sign" more strictly.
- The medium arm runs on the paid google/gemma-4-31b-it with data_collection "deny" for the whole arm. Why: the ":free" endpoint failed the 5-task dry run with a persistent upstream 429, which is the card's condition for the switch. It returned 1 of 25 calls in about 5 minutes, and 3 of 3 later probes returned "temporarily rate-limited upstream" from Google AI Studio. Its one free reply is excluded (analyze.py filters on arms/medium/FINAL_MODEL). Cost if wrong: none; the card prescribes the switch.
- arms/medium/arm.json now holds the paid configuration; the free one is kept as arm.free.json. Why: the arm directory, not the harness, selects the endpoint, and the harness is unchanged. Cost if wrong: none.
- The dry-run control rows produced before harness-lock are kept as runs/dryrun-control.tsv, and their costs (USD 0.000786) as runs/dryrun-costs.tsv. The measured control run re-grades those 25 replies from the cache after the lock. Why: the replies came from the same request bodies the locked harness sends. Cost if wrong: the spend guard did not see the USD 0.0008 dry-run spend, which is added to the totals here.
- The replay runs the locked harness from replay/ through a scratch launcher (kept as runs/replay-launch.py). The launcher points the corpus paths at the main repo before calling harness/run.py unchanged. Why: common.py derives the main repo as two levels above the subrepo, which is wrong for a clone at <subrepo>/replay, and the first replay attempt failed on import for that reason, before any call. Changing the harness would have been an amendment voiding every row. Cost if wrong: none; the code that builds, sends and grades requests is byte-identical to harness-lock (checked with git diff).
- All three OpenRouter arms (control, kimi, medium) were replayed, starting before the decision was known. Why: the control is carried under every branch of the rule, and replaying every cheap arm avoids choosing what to replay after seeing the result. The small arm is not replayed: on Groq it needs about 50 minutes for 200 calls, and its daily limit was already spent. Cost if wrong: if the small arm is carried, its numbers rest on one run plus its in-run A/A cell.
- Model licences were read from the Hugging Face model metadata API. Why: the card's invariant asks for each hosted open-weights model to be cited with its licence, and model metadata falls under the allowed model-download access. No other docs crawl was done. Cost if wrong: support evidence beyond the run's own logs and these catalogues is thinner than a full docs crawl.
- For the decision rule each arm is a bucket, so Kimi is compared with the control like any other arm. Why: the card lists kimi as its own arm, says "in every bucket that ran", and its Stable branch chooses between DeepSeek and Kimi. Cost if wrong: if "bucket" means size class (small, medium, large, with the control standing for large), the most divergent bucket is medium (5.0 points) and the carried pair is control + medium instead of control + kimi.
- The small arm is partial. Groq's free tier stopped it on tokens per day (limit 200,000; 198,366 used at 16:09) after 31 of 40 complete task blocks. The budget refills at about 139 tokens per minute, so the remaining 9 blocks would take hours. Why it is reported this way: the card's clause applies, so the rule is applied to the arms that finished and the small arm's partial numbers are reported beside it. Cost if wrong: with 31 tasks its intervals are wide, and including it would not change the carried pair.
- Between-arm differences are judged against the sign-flip permutation test, not the percentile bootstrap interval alone. Why: with 3 to 5 discordant tasks all in one direction, the percentile interval can exclude 0 (for example Kimi's C1 [+2.5, +22.5]) while the exact test gives p = 0.068. Both are reported, as the card asks for bootstrap intervals. Cost if wrong: none for the decision, which the card fixes on point estimates.
- "sort: price" under data_collection "deny" routed every paid call to a quantised deployment: DeepSeek via Relace fp4, Kimi via Chutes int4, Gemma via CoreWeave fp4. The routing was kept because the card specifies it. Cost if wrong: full-precision deployments of the same models may score differently, so the screen measures these deployments, not the models in the abstract.

## Replay

The subrepo was cloned at 51c00c4 (the last arm commit, harness identical to harness-lock) into replay/. The three OpenRouter arms were rerun with an empty cache and 585 fresh calls, beside the control.

| Arm | original validity (ptr / stub-min / stub-pretty / stub-compact) | replay validity | original C1 / C2 | replay C1 / C2 | replay A/A |
|---|---|---|---|---|---|
| control | 90.0 / 95.0 / 97.5 / 97.5 | 90.0 / 95.0 / 97.5 / 97.5 | +5.0 / 0.0 | +5.0 / 0.0 | -2.5 |
| kimi | 82.5 / 95.0 / 90.0 / 92.5 | 80.0 / 92.5 / 90.0 / 92.5 | +12.5 / +2.5 | +12.5 / +2.5 | +2.5 |
| medium | 85.0 / 95.0 / 95.0 / 95.0 | 85.0 / 95.0 / 97.5 / 95.0 | +10.0 / 0.0 | +10.0 / -2.5 | 0.0 |

Every replayed number is within 2.5 points (one task) of the original, which is inside the noise floor. The C1 point estimates that drive the decision reproduced exactly. The replay also yields the decision rule's same outcome: C1 spread 7.5, most divergent Kimi.

## Environment

- OS: Linux 5.15.167.4-microsoft-standard-WSL2 (WSL2), x86_64.
- CPU: AMD Ryzen 5 5500U, 12 logical cores. There is no scaling_governor file under WSL2. About 7 GB RAM.
- Load average 0.2 to 0.6 during the runs.
- Python 3.12.16 in a uv 0.13.7 venv in the subrepo.
- Libraries: tiktoken 0.14.0 (o200k_base), jsonschema 4.26.0, referencing 0.37.0, httpx 0.28.1, numpy 2.5.4, ruamel.yaml 0.19.1, jsonpointer 3.10, exrex 0.12.0 (selftest only).
- Main repo /home/sahil/projects/jsonrag at e3c9f60, clean before and after. Nothing was written there: the corpus verify output was redirected into work/.
- Corpus verify passed before and after: 421/421 SHA256SUMS, 0 failures.
- Selftest: 391/391 checks pass before and after.
- Pinned models, with the provider each one actually served from:
  - deepseek/deepseek-v4.1-flash via Relace
  - moonshotai/kimi-k2.6 via Chutes
  - google/gemma-4-31b-it via CoreWeave
  - openai/gpt-oss-20b on Groq (reasoning_effort low)
- Request settings: temperature 0, seed 20261109, max output 1,024 tokens, reasoning disabled on OpenRouter (0 reasoning tokens observed).

## Caveats

- One workload only: W-GURU, llm-style queries, 40 tasks, gold operation given. Nothing here covers human-persona queries, W-REST or W-SOC, multi-operation tasks, retrieval or agent loops.
- Operations whose stub-pretty render exceeds 6,000 tokens are excluded (19 of 172), so the screen says nothing about very large operations. That is where reference policy and serialisation should matter most.
- The validity rates are near the ceiling (90 to 97.5 for the large and medium arms), so the effects rest on a few tasks. One task is 2.5 points, and the C1 effects come from 2 to 5 discordant tasks per finished arm (8 for the partial small arm, in both directions).
- The decision follows from point estimates. The between-model differences in C1 are not significant (p = 0.25 and 0.50), and 40 tasks cannot resolve a 3-point margin on a difference of effects; the interval half-width is about 9 points. Carrying two models is the cautious reading of an unresolved question, not proof that the models differ.
- The small arm is partial (31 of 40 tasks). Most of its failures are prose replies instead of JSON (unparseable 26 of 124 rep1 calls), which is about instruction following more than render comprehension.
- The small arm is what the screen is missing. It is the only bucket with a plausibly negative C2 (compact costs accuracy: -6.5, p = 0.50). A full 40-task run, or a larger task set on a paid gpt-oss-20b endpoint, would show whether C2 is unstable at the capability floor. That would matter if phases 2 and 3 might carry a small model.
- Quantised deployments (fp4, int4) were what "sort: price" with "deny" selected. Results may differ on full-precision providers.
- compact here is a lossless unquoted-JSON notation, not TSCG output (see Rulings).
- The prompt template, the grader's leniency rules and the operation-unit definition were fixed in this harness, because the card and P2-assembly do not yet define them in code.

## Cost

- Wall clock: 15:31 to about 16:16 IST, roughly 45 minutes of the 120-minute budget.
- Calls: 1,325 fresh calls in all.
  - 23 in the dry run.
  - 717 in the gates and measurement, including 154 on Groq (free) and 1 on the free Gemma endpoint.
  - 585 in the replay.
  - Further replies were reused from the cache, as the card requires.
- Logged spend (usage.cost): USD 0.28635 in all, against the USD 2.00 cap.
  - Measurement: USD 0.16479 (control 0.01133, kimi 0.11605, medium 0.03741, small 0).
  - Replay: USD 0.12077.
  - Dry run: USD 0.00079.
- OpenRouter credit: total 10. Usage went from USD 0.00000065 before to USD 0.286347 after, which matches the logged spend.
- Groq: the free tier's daily token allowance for gpt-oss-20b was used up (200,000 tokens).

## Addendum 1 (2026-11-17): the small arm completed

Run under the locked harness (tag harness-lock, unchanged; `git diff harness-lock -- harness` is empty) and card-addendum-1. Zero OpenRouter calls, zero spend. Analysis in `analysis.addendum1.json`; ledger rows stage `measure`/`aa` for arm small, dated 2026-11-17.

Dates: 159 small-arm rows (31 complete blocks plus 4 calls of the next) ran on 2026-11-09; the other 41 calls (the remaining 9 blocks) ran on 2026-11-17, 22:42 to 22:52 IST. Old cached replies were reused, not re-sampled, as approved. The small arm is therefore two sessions on two days, a drift check was declined by the user.

Small arm, 40 of 40 tasks (gpt-oss-20b on Groq, reasoning_effort low):

| Render | Valid |
|---|---|
| pointers-minified | 70.0 |
| stub-minified | 82.5 |
| stub-pretty | 82.5 |
| stub-compact | 75.0 |

| Effect (points) | Small | 95% paired bootstrap CI | sign-flip p | Discordant | Control | Small minus control (CI, p) |
|---|---|---|---|---|---|---|
| C1 (stub-minified - pointers) | +12.5 | [-2.5, +27.5] | 0.229 | 11/40 | +5.0 | +7.5 [-7.5, +22.5], p 0.519 |
| C2 (compact - pretty) | -7.5 | [-17.5, +0.0] | 0.257 | 3/40 | 0.0 | -7.5 [-17.5, +0.0], p 0.248 |
| A/A (rep2 - rep1) | 0.0 | [0.0, 0.0] | 1.000 | 0/40 | 0.0 | - |

Rule outcome (addendum rule, point estimates, paired over 40 tasks): small's divergence from the control is max(|12.5 - 5.0|, |-7.5 - 0.0|) = 7.5 points, larger than the medium arm's 5.0. **Carry the control plus small into phases 2 and 3** (this replaces the earlier carry of control plus medium). The Stable branch does not apply (C1 spread 7.5 > 3; C2 signs conflict: small -7.5 against Kimi +2.5).

Caution, in the verdict's own terms: neither small-minus-control difference is statistically distinguishable from 0 (p 0.52 and 0.25), and the 7.5 against 5.0 margin is one task (2.5 points); the rule was fixed on point estimates and is met, but it is a thin win over medium. Failures are mostly unparseable replies (small: 27 of 160 rep1 calls; C2: 8 of 10 compact failures are prose or non-JSON), so the small arm's C2 drop is partly instruction following, as flagged earlier. The 31-task partial had a divergence of 6.5 points (below Kimi's 7.5 under the per-arm rule); completing it moved the divergence to 7.5, which flips the carry.

Token usage, small arm (per call; Groq, cost 0): mean input 1,309 (p90 2,447), output 137 (p90 210), reasoning 35 (p90 70), cap hit share 0. By render, mean input: pointers 809, stub-minified 1,338, stub-pretty 1,790, stub-compact 1,268.

Groq: 200,000 tokens per day allowed the 41 calls; 959 of 1,000 daily requests remained at the end. Corpus verify: 0 failures before and after. Not replayed (the card's addendum does not ask for it; one run plus the in-block A/A cell).

Edit: `json-rag -> jsonrag for consistency`
