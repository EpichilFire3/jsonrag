# Verdict: Does the embedding model change which chunk unit wins?

Status: recommended
Recommend: carry bge-small-en-v1.5 only into phase 1, and re-check the final configuration on text-embedding-3-large. Under the pre-specified order key (recall@10), all four models put the probe partitions in the same order on both workloads: operation > window-512 > leaf. Kendall tau is 1.0 for every model pair, so no pair flips sign.
Stopped by: completion. About 150 of 240 minutes used (15:41:33 to about 18:12 IST, including a 3-minute machine shutdown at 18:05 after all measurement and the replay were done). 99 of those minutes went to waiting in Kaggle's GPU queue for the smoke kernel.
Measured under: harness tag harness-lock-2 (amendment 1, see Rulings). Main repo e3c9f60 at the start, dirty: untracked docs/CONTEXT.md (later also docs/mvp-brainstorm.md), not created by this run. Others committed during the run, so the main repo HEAD was 3934876 at the end. The corpus verified with 0 failures before and after. Control from: nothing copied. The main repo has no embedding code, so arms/control/arm.json pins the fastembed 0.9.1 files for BAAI/bge-small-en-v1.5.

Read this before acting on it: the result depends on which metric orders the partitions. The card does not say
which metric defines "the order of the three partitions". The harness has fixed recall@10 as the key since run 1,
before any data existed. Ordered by MRR instead, window-512 versus leaf flips on W-REST. long-context ranks leaf above
window-512 by 7.1 MRR points. frontier ranks window-512 above leaf by 5.6 points. Both differences are beyond the
3-point margin. Under that reading the rule says unstable and carries bge-small-en-v1.5 plus text-embedding-3-large.
The winning unit, operation, ranks first under every model, both metrics and both workloads. Only second place
(window-512 versus leaf) depends on the metric. See Trade-off.

## Results

Recall@10, mean over queries, with paired bootstrap 95% CI (10,000 resamples). Workload level (the decision strata).

| Arm | Gate | W-GURU (n=500) window / operation / leaf | W-REST (n=157) window / operation / leaf | Order (r@10), both workloads | Complexity | Support | Feel |
|---|---|---|---|---|---|---|---|
| control: bge-small-en-v1.5 | pass (a, b, c) | 0.963 [.946,.978] / 0.965 [.948,.980] / 0.924 [.901,.945] | 0.594 [.541,.649] / 0.619 [.573,.665] / 0.438 [.389,.489] | operation > window > leaf | n/a (card) | pinned Qdrant/bge-small-en-v1.5-onnx-Q @ aa8f8b06 | n/a (card) |
| long-context: nomic-embed-text-v1.5 | pass (a, b, c) | 0.953 / 0.963 / 0.902 | 0.535 / 0.631 / 0.505 | operation > window > leaf | n/a | pinned @ e9b67630; ran (bge-m3 fallback not needed) | n/a |
| code-aware: jina-embeddings-v2-base-code | pass (a, b, c) | 0.956 / 0.965 / 0.899 | 0.540 / 0.546 / 0.468 | operation > window > leaf | n/a | pinned @ 516f4baf | n/a |
| frontier: openai/text-embedding-3-large | pass (a, c) | 0.974 / 0.992 / 0.957 | 0.613 / 0.734 / 0.484 | operation > window > leaf | n/a | OpenRouter -> OpenAI on all 738 requests under data_collection deny; no request failed | n/a |

Model versus control, recall@10 delta [95% CI] (permutation p):

| Arm | W-GURU window | W-GURU operation | W-GURU leaf | W-REST window | W-REST operation | W-REST leaf |
|---|---|---|---|---|---|---|
| long-context | ~ -0.010 | ~ -0.002 | ~ -0.022 | -0.059 [-.105,-.014] p=.013 | ~ +0.012 | +0.066 [+.019,+.115] p=.008 |
| code-aware | ~ -0.007 | ~ +0.000 | -0.025 [-.049,-.001] p=.051 | ~ -0.054 | -0.073 [-.114,-.033] p=.0006 | ~ +0.029 |
| frontier | ~ +0.011 | +0.027 [+.014,+.042] p=.0001 | +0.033 [+.011,+.056] p=.004 | ~ +0.019 | +0.115 [+.073,+.158] p=.0001 | ~ +0.045 |

Partition-pair differences in recall@10 per model (the quantity the decision rule tests). Margin 3 points:

| Workload | Pair | control | long-context | code-aware | frontier | Same sign? |
|---|---|---|---|---|---|---|
| W-GURU | window - operation | -0.002 | -0.010 | -0.009 | -0.018 | yes (none beyond margin) |
| W-GURU | window - leaf | +0.039 | +0.051 | +0.057 | +0.017 | yes |
| W-GURU | operation - leaf | +0.041 | +0.061 | +0.066 | +0.035 | yes |
| W-REST | window - operation | -0.024 | -0.096 | -0.005 | -0.120 | yes |
| W-REST | window - leaf | +0.156 | +0.030 | +0.073 | +0.130 | yes |
| W-REST | operation - leaf | +0.180 | +0.126 | +0.078 | +0.250 | yes |

Decisive reading (any model beyond the margin, then every model has the same sign): stable, 0 flips. Robust reading
(flip only if two models are beyond the margin with opposite signs): stable, 0 flips. Kendall tau versus the control on
recall@10 orders: 1.0 for every model on both workloads. The decision rule picks no second model because the result
is stable. If it were unstable, the candidate order on W-GURU would be frontier, then code-aware, then long-context.
All three have Kendall distance 0, so the tie would go to mean recall@10.

MRR (reported, not decisive), workload level:

| Arm | W-GURU window / operation / leaf | W-REST window / operation / leaf | MRR order W-GURU ; W-REST |
|---|---|---|---|
| control | 0.749 / 0.801 / 0.744 | 0.499 / 0.628 / 0.499 | op > win > leaf ; op > leaf > win (win - leaf -0.001) |
| long-context | 0.703 / 0.790 / 0.718 | 0.505 / 0.666 / 0.576 | op > leaf > win ; op > leaf > win |
| code-aware | 0.775 / 0.814 / 0.772 | 0.541 / 0.638 / 0.525 | op > win > leaf ; op > win > leaf |
| frontier | 0.783 / 0.894 / 0.810 | 0.621 / 0.745 / 0.564 | op > leaf > win ; op > win > leaf |

Per-query hit@10 agreement with the control (workload level): W-GURU 0.93-0.97 (Cohen kappa 0.24-0.49), W-REST
0.76-0.94 (kappa 0.32-0.47). The models agree on the order, but much less on which individual queries they get right.

Per query style (reported separately, not decisive). On W-GURU llm-style, recall@10 sits at 0.97-1.00 in every cell,
so its orders reflect ties at the ceiling. frontier window and operation are both 1.000. On W-GURU human-persona style,
the control puts window above operation (+0.008, inside the margin). The other three models put operation first. No
difference beyond the margin changes sign within either style.

Truncation rate per (model, partition), share of units over 512 / over 2,048 tokens in the model's own tokenizer
(prefix and special tokens included). The cap actually applied is 512 for bge-small and 2,048 for the others:

| Model | W-GURU window | W-GURU operation | W-GURU leaf | W-REST window | W-REST operation | W-REST leaf |
|---|---|---|---|---|---|---|
| control (cap 512) | 0.02% / 0% | 66.6% / 2.3% | 0.14% / 0.01% | 0% / 0% | 38.3% / 2.1% | 0.01% / 0% |
| long-context | 0.02% / 0% | 66.9% / 2.3% | 0.14% / 0.01% | 0% / 0% | 38.3% / 2.1% | 0.01% / 0% |
| code-aware | 0% / 0% | 29.3% / 1.4% | 0.11% / 0.01% | 0% / 0% | 10.6% / 1.1% | 0.01% / 0% |
| frontier (cl100k) | 0% / 0% | 25.4% / 1.3% | 0.10% / 0.01% | 0% / 0% | 6.4% / 0% | 0.01% / 0% |

Noise floor: A/A rebuild of the control is a separate build with a different batch budget (6144 against 16384 tokens),
on the Kaggle T4 for W-GURU and on local CPU for W-REST. The delta was 0.0000 recall@10 and 0.0000 MRR in every
(workload, partition) cell, and 0 queries changed. Rebuild noise is therefore nil. What remains is query-sampling
uncertainty, reported as the paired bootstrap CIs above. Runs per arm: one deterministic scoring run over 500 + 157
queries (retrieval has no run-to-run variance). Test: paired bootstrap 95% CI over queries (10,000 resamples, seed
20261109) and paired sign-flip permutation test (10,000), as experiments.md section 3 prescribes. "~" marks a delta
whose CI includes 0.

## Eliminated

- None disqualified. Every arm passed (a) it builds (ortembed reproduces fastembed 0.9.1, min cosine 0.99999988), (b)
  local-versus-Kaggle equivalence on the 200-unit W-GURU sample (min cosine 0.9999983 / 0.99999988 / 0.99999988, all
  at or above 0.999), and (c) identical, hash-checked unit sets in which every pointer resolves and every operation is
  covered. The frontier arm took (a) as one finite unit-norm 3,072-d vector per unit and query. Step (b) does not
  apply to it.
- Dominance is not the decision here. The card asks whether the partition order is stable, not which model is best.
  For the record: code-aware ties or loses to the control in every quality cell. It beats the control in none at
  p < 0.05 and loses on W-REST operation recall@10 by 7.3 points. As a second phase-1 model it would add nothing
  over the control. long-context is not dominated (it is better on W-REST leaf). frontier is not dominated, because it
  costs money and the control is free.

## Trade-off

The rule's answer depends on the metric. Here is what each reading buys:

- recall@10 key (pre-specified, decisive): stable, so carry bge-small-en-v1.5 only. Phase 1 runs on one free local
  model, at a third to a sixth of the CPU cost of the 768-d models, with no spend.
- MRR key (sensitivity, not decisive): window-512 versus leaf flips on W-REST, between long-context (-7.1) and
  frontier (+5.6). That makes the order unstable, so the rule would carry bge-small-en-v1.5 plus a second model. On
  W-GURU MRR orders, long-context and frontier both sit at Kendall distance 1 from the control. The tie goes to higher
  recall@10, which is frontier. So the second model would be text-embedding-3-large, at about USD 0.63 per full
  re-embed of both workloads.
- What does not change under either reading: operation is the top unit everywhere. Window-512 versus leaf is the only
  pair whose sign depends on the metric. If phase 1 only needs to know which unit is best, one model is enough. If it
  needs a reliable second place, the MRR result argues for keeping the frontier model in the loop.

## Response curve

Not applicable (implementation mode).

## Hypothesis, checked

- "bge-small penalises operation units relative to long-context models because of truncation": not supported.
  bge-small truncates 66.6% of W-GURU and 38.3% of W-REST operation units at 512 tokens. Even so, long-context's
  operation recall@10 is within noise of the control's on both workloads (-0.002 and +0.012), and so is its MRR
  (-0.011 and +0.038). On W-REST the operation-over-window gap is larger under long-context (9.6 points) than under
  the control (2.4). That comes from long-context doing worse on windows (-5.9), not better on operations.
- "the order of window-512 and leaf is stable": yes by recall@10 (window above leaf under every model, both workloads).
  No by MRR on W-REST (see the warning at the top).
- "the frontier model has higher absolute recall but the same order": mostly. Recall@10 is significantly higher in
  3 of 6 workload cells and within noise in the other 3. The order is the same by recall@10.

## Feel

None on the card.

## Support sources

- OpenRouter endpoint list for openai/text-embedding-3-large, read 2026-11-09 16:2x IST (public, no key): providers
  Azure and OpenAI, both USD 0.13 per million prompt tokens, context 8,192:
  https://openrouter.ai/api/v1/models/openai/text-embedding-3-large/endpoints
- OpenRouter embeddings API (request fields, provider routing with data_collection):
  https://openrouter.ai/docs/api/reference/embeddings
- Kaggle kernel metadata (enable_gpu, enable_internet, machine_shape): https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md
- Model pages at the pinned revisions: https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q ,
  https://huggingface.co/nomic-ai/nomic-embed-text-v1.5 , https://huggingface.co/jinaai/jina-embeddings-v2-base-code
- Support observed in the run: all 738 paid requests answered by provider OpenAI under data_collection deny, so W-REST
  ran with deny as the card requires. No request failed. The client retries HTTP 429 with backoff and does not log
  retries, so a rate limit met and silently retried cannot be excluded. Wall times (W-GURU leaf, 526 batches in about
  9 minutes with 6 workers) suggest no heavy throttling.

## Invalid conclusions checked

- One run or one workload proves it: two workloads by different authors (W-GURU by an AI agent, W-REST by RestBench),
  two query styles reported separately, and four models. Retrieval is deterministic, so one scoring run per arm is
  the full measurement. The uncertainty is query sampling, shown as CIs. The stable verdict holds on both workloads
  and does not rest on either alone.
- A statistically detectable difference is automatically worth adopting: the decision does not adopt a model. Where
  frontier beats the control significantly (W-REST operation +11.5 recall@10), that is an absolute-quality fact, not a
  reason to change the phase-1 model. The card's rule only asks about order.
- A microbenchmark win proves an application win: this is retrieval of the gold operation inside the query's own
  document, not end-to-end task success. Phase 1 has to confirm the unit choice end to end.
- A win on the tuning workload proves a win everywhere: W-SOC, W-PM and W-BIG were not part of this card. With
  cross-document retrieval scope or larger specs (W-BIG), the order could differ.
- A difference inside the noise floor is a trend: the A/A floor is zero, but several decision-relevant pair
  differences beyond the 3-point margin still have CIs that include zero. Examples: long-context W-REST window - leaf
  +0.030 [-0.024,+0.083]; frontier W-GURU window - leaf +0.017. The rule uses point estimates against the margin, as
  the card states. Its stability conclusion does not depend on any of those cells changing sign, because all of them
  agree in sign anyway.
- Fewer lines means less complexity: not applicable (no design code varies).
- One more, specific to this run: W-GURU recall@10 is near its ceiling for structural reasons. 300 of 500 W-GURU
  queries ask about a document with 10 or fewer operations, so operation recall@10 is 1.0 for them by construction.
  The same holds for 110 of 500 queries under window-512. This favours operation and compresses every difference on
  W-GURU recall@10. The effect is the same for all models, so it cannot create a flip, but it can hide one. MRR is the
  more sensitive W-GURU metric, and there no pair difference exceeds the margin except operation's lead.

## Rulings

Run 3 (this run), from notes.md:

- Ruling: started the local W-REST builds for code-aware and long-context while the smoke kernel sat in Kaggle's queue, before the GPU precondition resolved - unlike run 2 (CPU image, ran at once), this push queued for 20+ minutes, which is what a GPU queue looks like, and the W-REST CPU work (about an hour) is on the critical path of a 240-minute budget; the card allows W-REST to run in parallel with the Kaggle job and nothing leaves the machine - if the precondition fails anyway, about an hour of local CPU is wasted and nothing else.
- Ruling: embedding vectors built before the harness lock are reused after it only if the code that built them (harness/ortembed.py, harness/embed_local.py, arms/*/arm.json) is byte-identical at the lock - index builds are one-time and not runs (card: Budget); every gate and measure row is computed after the lock - if the lock changes that code, the builds are redone.
- Ruling: the long-context W-REST leaf build was rerun with --tok-budget 4096 --threads 10 (the harness's own flags) after the first attempt was OOM-killed beside the frontier job and the second filled RAM and swap (4.6 GB RSS, swap 2047/2048 MB) and was stopped by me - the batch budget only changes batch composition and padding, which the A/A rebuild (control-aa, budget 6144) shows to be numerically negligible - if batch composition mattered, long-context's W-REST leaf vectors would differ slightly from a 16384-budget build; nothing in the code changed, so no amendment.
- Ruling: amendment 1 (harness-lock-2): harness/check_fastembed.py runs the fastembed reference with batch_size 2 instead of 16 - with nomic at the 2,048-token cap a batch of 16 needs about 3.2 GB for one attention tensor and the check was OOM-killed twice (exit 137) on this 7.6 GB machine; the batch size of the reference side does not change any vector beyond float noise and changes nothing in any arm - voids the harness-lock gate rows for control, code-aware and frontier (logged 16:51-16:53 and 17:22), which are rerun under harness-lock-2; no measure row existed yet.
- Ruling: the frontier arm was embedded (16:25-16:41, USD 0.629) while the smoke kernel was still queued, before the GPU precondition resolved - the card's precondition gates Kaggle uploads, not OpenRouter; the spend was inside the approved cap, followed the card's order (W-GURU window-512 + operation first, projection USD 0.629 < 1.50), and the request cache would make the vectors reusable by a rerun if the GPU had never come - had the GPU failed, USD 0.63 would have bought a result the verdict could only report as partial.
- Ruling: the decision is taken at workload level (W-GURU all 500 queries, W-REST 157), with query styles reported separately and not decisive - the card's rule names workloads ("on W-GURU and on W-REST"), and section 2.3 asks for styles to be reported separately - a per-style rule would add W-GURU strata with near-ceiling recall@10 whose orders are ties; no difference beyond the margin changes sign within a style either.
- Ruling: the partition order and the rule's differences use recall@10 (the key fixed in analyze.py since run 1, before any data); MRR orders and differences are reported beside it - the card lists recall@10 first and does not name the order metric - under MRR, window-512 vs leaf flips on W-REST (long-context -0.071, frontier +0.056) and the rule would carry bge-small plus text-embedding-3-large; the verdict states this at the top.
- Ruling: decisive reading of "every pair whose difference exceeds the margin keeps the same sign" is literal (if any model's difference exceeds the margin, every model's difference must have the same sign; an exact 0 is not a flip); the robust reading (two models beyond the margin with opposite signs) is reported - both readings give stable here, so the choice does not matter for this result.
- Ruling: the second-model tiebreak "higher absolute recall@10" is the mean recall@10 over the three partitions on W-GURU - the card does not say which partition - not exercised (stable).
- Ruling: the A/A floor is a rebuild of the control with a different batch budget (6144 vs 16384 tokens), on the Kaggle T4 for W-GURU (same kernel session, fresh InferenceSession) and on local CPU for W-REST, scored against the control's query vectors - retrieval is deterministic, so rebuild noise is the only measurement noise besides query sampling - result: zero change in every cell; a cross-session GPU rebuild was not tried.
- Ruling: the 200-unit equivalence sample is stratified 80 leaf / 60 window-512 / 60 operation, drawn with seed 20261109 - the card names the size, not the composition; operations carry the longest inputs where fp16/fp32 or CUDA/CPU differences would show - none.
- Ruling: the measurement lock was held only for the scoring stages (A/A, measure, replay), each a few minutes; the CPU-heavy index builds ran without it - builds are not runs (card: Budget), retrieval quality is unaffected by load, and the lock protects timed work - an experiment timing wall-clock beside our builds would have measured our load; the lock was free at every take, and P0-llm-screen's own lock note said it did no wall-clock timing.
- Ruling: the W-REST A/A rebuild was paused with SIGSTOP for about 20 minutes so the long-context W-REST leaf build could finish inside the 45-minute build cap (it finished at 34 minutes) - pausing changes no output - none.
- Ruling: the frontier request body passes dimensions 3072 (the model default) and encoding_format float, and uses provider {"data_collection": "deny"} on W-GURU too - the card says full 3,072 dimensions and gives the provider object for the arm - none; every vector came back 3,072-d.
- Ruling: HTTP 429/5xx are retried with backoff and not logged - none failed - a rate limit met and silently retried cannot be excluded from the Support record.
- Ruling: deleted both p0-embed-gpu-smoke (after it passed; it held no data) and, once the 12 W-GURU files passed import and equivalence, the dataset epichilfire3/p0-embed-guru-units and kernel epichilfire3/p0-embed-guru, as the card requires; left epichilfire3/jsonrag-gpu-smoke alone (not from this run) - none.
- Ruling: the replay reuses the verified W-GURU Kaggle vectors and rebuilds only the control's W-REST vectors from scratch in the clone - a second Kaggle round could have queued for another hour or more (the smoke queued 99 minutes) - the replay does not re-test GPU build reproducibility; the A/A rebuild on Kaggle covers that within one session.
- Ruling: OpenRouter balance at the end (18:03:32) shows total_usage 2.031656, 1.117 above the reading taken right after the frontier arm; this card made no paid call after 16:41 (costs.tsv) - P0-llm-screen and P0-llm-frontier share the account and were spending - the balance delta overstates this card's spend; costs.tsv (USD 0.629215) is the number.
- Ruling: ledger rows written after the amendment by my row helper (8 gate rows at 17:46:50, 4 at 17:51:00, the replay row at 18:03:30) carry harness_tag harness-lock instead of harness-lock-2, because the sed edit meant to update the helper's tag did not match; they ran on harness-lock-2 code (the tag and commit b538229 came first, 17:41:59) - the ledger is append-only, so a correction row (stage amend, status ok, no harness change) was appended instead of editing them - a reader who trusts the tag column alone would think those gates predate the amendment.
- Ruling: the machine shut down at about 18:05 IST after the replay row and before the verdict was committed; resumed at 18:08 from disk (HEAD 793be28, tags intact, uncommitted notes.md, results.tsv and verdict.md checked complete, no processes or lock left); replay/ and cache/kaggle/{out,push} were already gone after the restart; no measurement was rerun because none was in flight - none.

Carried from run 2 (card 1496f9b, verdict blocked) and still in force:

- Ruling: the embedding runtime is harness/ortembed.py on the fastembed model files, not fastembed itself - the same code has to run on Kaggle's CUDA provider and on local CPU so the 200-unit equivalence check compares like with like, and fastembed does not pin Hugging Face revisions - none for the control (checked equal to fastembed, min cosine 0.99999988); nomic and jina are not yet checked.
- Ruling: window bge token counts include [CLS] and [SEP] - that is what the model receives against its 512 limit - at W = 256 the rate is 5.19% either way within a few windows; counting without specials could move W to 256.
- Ruling: W-GURU queries are to be embedded locally, not on Kaggle - the card says Kaggle holds only W-GURU unit texts; the equivalence check covers local-versus-Kaggle vectors - none (not exercised in this run).
- Ruling: verify.py is run through a wrapper that redirects its VALIDATION.json write into the subrepo - invariant 2 keeps the main repo read-only - none; main repo git status stayed clean.

Carried from run 1 (card a03db29, verdict card rejected); unit-text and scope rulings still in force:

- Ruling: the control is a model choice, not code copied from the main repo - the main repo has no retrieval or embedding code to copy (only eval/corpus/ tooling) - none; nothing in the main repo was improved.
- Ruling: partitions are built from the JSON view of each document (json round trip with default=str, so YAML int keys such as 200 become "200" and dates become strings); all pointers resolve against that view - pointers into the raw YAML with non-string keys would not resolve with jsonpointer - a reader resolving pointers against the raw ruamel parse could miss int-keyed nodes.
- Ruling: operation unit text (E = full, H = none) is "METHOD path" on the first line, then the minified operation object minus requestBody and minus keys named example/examples (kept when they are a schema property name), path-level parameters prepended, $refs left as pointers; Swagger 2.0 in:body parameters are kept - the card names requestBody only, and E levels in experiments.md 2.1 all carry method + path as content, not as breadcrumb - if Pesl's "full" excludes Swagger body parameters, Swagger operation units are slightly longer than intended.
- Ruling: leaf record text is "<RFC 9535 Normalized Path>: <value>" with scalars and empty containers as leaves; leaves under a path item but outside a method subtree (path-level parameters) count for no operation - the attribution rule says overlap with /paths/<path>/<method> - path-level parameter leaves never score.
- Ruling: retrieval scope is the query's own document (units of that doc only) - every W-GURU and W-REST query names its doc and the gold ops live in it - a cross-document scope would give lower absolute recall; the order question is unaffected as long as every arm uses the same scope.

Run 1's window-512 ruling (512 o200k tokens) was superseded by the revised card's window rule (W = 224). Run 1 and run 2's stop rulings no longer apply.

Amendments: one. harness-lock -> harness-lock-2 (check_fastembed reference batch size). It voided the harness-lock gate rows for control (16:51:55) and frontier (16:53), both rerun under harness-lock-2. code-aware gate a had run at 17:22 but was never logged before the amendment. No measure row existed before the amendment.

## Replay

Fresh clone of the subrepo at harness-lock-2 (b538229) in replay/. The control's W-REST vectors were rebuilt from
scratch on local CPU (queries, operation, window-512, leaf; 415 s for leaf). Every arm was rescored and the analysis
was rerun under the measurement lock at 18:02.

| Control | Original r@10 / MRR | Replay r@10 / MRR |
|---|---|---|
| W-GURU window-512 | 0.9630 / 0.7492 | 0.9630 / 0.7492 |
| W-GURU operation | 0.9650 / 0.8008 | 0.9650 / 0.8008 |
| W-GURU leaf | 0.9240 / 0.7437 | 0.9240 / 0.7437 |
| W-REST window-512 | 0.5945 / 0.4987 | 0.5945 / 0.4987 |
| W-REST operation | 0.6189 / 0.6283 | 0.6189 / 0.6283 |
| W-REST leaf | 0.4384 / 0.4992 | 0.4384 / 0.4992 |

The rebuilt W-REST vectors are bit-identical to the originals. Every cell, pair difference, order, Kendall value and
the decision (stable, carry control) are identical, so the replay lands inside the noise floor (zero). The replay
reused the verified W-GURU Kaggle vectors and did not rerun Kaggle (see Rulings).

## Environment

Ubuntu 22.04.1 on WSL2, kernel 5.15.167.4-microsoft-standard-WSL2, AMD Ryzen 5 5500U (6 cores, 12 threads), no
cpufreq governor exposed, 7.6 GB RAM (0.3-5.5 GB available during the run), 2 GB swap. Python 3.12, uv 0.13.7,
onnxruntime 1.31.1, fastembed 0.9.1, tokenizers 0.23.3, tiktoken 0.14.0, numpy 2.5.4. Kaggle CLI 2.2.5 via uvx.
Kaggle kernel: Tesla T4, torch 2.11.0+cu130, onnxruntime-gpu 1.31.1 (CUDAExecutionProvider on every item). Main repo
/home/sahil/projects/jsonrag at e3c9f60 at the start and 3934876 at the end (commits by others); no tracked file changed by
this run; untracked docs/CONTEXT.md and docs/mvp-brainstorm.md appeared during the run, not from this run. Corpus verified with eval/corpus/verify.py: 0 failures. Partitioner re-run
reproduced all six unit hashes. P0-llm-screen and P0-llm-frontier ran beside this experiment (LLM API calls). Retrieval
quality is deterministic and unaffected by machine load.

## Caveats

- Retrieval scope is the query's own document (run 1 ruling). That is easier than cross-document retrieval and
  produces the W-GURU ceiling described above. The order question was answered only at that scope.
- The order key is recall@10. The MRR reading disagrees on one pair (see the top of this file).
- Only W-GURU and W-REST. W-SOC (multi-service domains), W-PM (Postman) and W-BIG (Stripe, GitHub, Kubernetes) were
  not covered.
- H = none and dense exact cosine only. With hybrid or breadcrumb settings the order could change.
- Query styles: human-persona queries are LLM-authored with the HumanMCP persona method, not human-written.
- The window size is W = 224 o200k tokens. The card's rule (at most 5% of windows over 512 bge tokens) puts W at
  224, because W = 256 gives 5.19%. The partition is still named window-512.
- Long-context's W-REST leaf vectors were built with batch budget 4096 instead of 16384 (memory). The A/A rebuild
  shows batch budget leaves scores unchanged.
- The W-REST A/A rebuild was paused (SIGSTOP) for about 20 minutes so long-context could finish within the 45-minute
  build cap. Pausing does not change its output.

## Cost

- Wall clock: 15:41:33 to about 18:12 IST, about 150 of 240 minutes, including a machine shutdown at about 18:05 (resumed 18:08; nothing was in flight). Of that, 99 minutes went to waiting for the
  smoke kernel in Kaggle's GPU queue (pushed 15:41:58, complete about 17:25). The embed kernel waited about 5
  minutes and ran 17 minutes.
- Kaggle GPU: one smoke run and one embed run (1,018 s) on a Tesla T4, about 0.3 h of the 4 h cap. The dataset
  epichilfire3/p0-embed-guru-units and kernels epichilfire3/p0-embed-guru and p0-embed-gpu-smoke were deleted after
  the vectors were verified.
- OpenRouter: 739 requests (1 probe + 738), 4,840,113 tokens, USD 0.629215 logged usage.cost (costs.tsv), under the
  USD 1.50 cap. Projection after W-GURU window-512 + operation: USD 0.629. Credit balance before: total_usage
  0.286347 of 10 (16:25:23). After the frontier arm: 0.914904 (16:41:23). At the end: 2.031656 (18:03:32), which includes 1.117 spent by the other experiments after 16:41; this card made no call after 16:41. The account is
  shared with P0-llm-screen and P0-llm-frontier, so the balance delta is not this card's alone. costs.tsv is.
- Local CPU: index builds for W-REST (3 open models, about 12 + 22 + 47 minutes including one OOM restart), the
  W-REST A/A rebuild, a fresh control W-REST rebuild for the replay, and 200-unit equivalence samples.
- Ledger: results.tsv rows for dryrun, gate, amend, aa, measure and replay. Twelve gate rows and the replay row written
  after the amendment show harness_tag harness-lock by a helper bug. A correction row is appended; see Rulings.

Edit: `json-rag -> jsonrag for consistency`
