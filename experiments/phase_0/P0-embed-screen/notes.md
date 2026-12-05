# Notes: P0-embed-screen

Started 2026-11-09 13:15:31 IST. Budget 90 minutes wall clock (card).

## Environment

- OS: Ubuntu 22.04.1 LTS on WSL2, kernel 5.15.167.4-microsoft-standard-WSL2, x86_64.
- CPU: AMD Ryzen 5 5500U, 6 cores / 12 threads (nproc 12). No GPU.
- Frequency governor: /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor does not exist (WSL2).
- RAM: 7.6 GB total, about 0.3-2 GB available during the run (other sessions resident); 2 GB swap.
- Python 3.12.16 (uv 0.13.7), venv at <subrepo>/.venv (gitignored).
- fastembed 0.9.1, onnxruntime 1.31.1, tokenizers 0.23.3, tiktoken 0.14.0, numpy 2.5.4,
  ruamel.yaml 0.19.1, jsonpointer 3.10.
- Models (Hugging Face, cached in <subrepo>/cache/models): Qdrant/bge-small-en-v1.5-onnx-Q
  (model_optimized.onnx), nomic-ai/nomic-embed-text-v1.5 (onnx/model.onnx),
  jinaai/jina-embeddings-v2-base-code (onnx/model.onnx).
- Main repo: /home/sahil/projects/jsonrag at c099550b0c92188c6bce99cb23cedad03d1e0d76, clean
  (git status --porcelain empty at start).
- Control copied from: nothing to copy. The main repo has no retrieval or embedding code yet
  (only eval/corpus/ tooling). The control is a model choice (bge-small-en-v1.5), defined in
  arms/control/arm.json. Corpus read from eval/corpus/data/ (w-rest, w-guru) via
  eval/corpus/corpuslib.py (load_doc, HTTP_METHODS), imported read-only.

## Rulings

Ruling: the control is a model choice, not code copied from the main repo - the main repo has no retrieval or embedding code to copy (only eval/corpus/ tooling) - none; nothing in the main repo was improved.
Ruling: partitions are built from the JSON view of each document (json round trip with default=str, so YAML int keys such as 200 become "200" and dates become strings); all pointers resolve against that view - pointers into the raw YAML with non-string keys would not resolve with jsonpointer - a reader resolving pointers against the raw ruamel parse could miss int-keyed nodes.
Ruling: operation unit text (E = full, H = none) is "METHOD path" on the first line, then the minified operation object minus requestBody and minus keys named example/examples (kept when they are a schema property name), path-level parameters prepended, $refs left as pointers; Swagger 2.0 in:body parameters are kept - the card names requestBody only, and E levels in experiments.md 2.1 all carry method + path as content, not as breadcrumb - if Pesl's "full" excludes Swagger body parameters, Swagger operation units are slightly longer than intended.
Ruling: window-512 windows are 512 o200k_base tokens (the corpus-wide token accounting rule), no overlap - experiments.md does not name the window tokenizer - under BERT tokenizers these windows are 525-1101 model tokens, so bge-small truncates 98-100 percent of windows (measured: w-rest 429/429, w-guru 2006/2052); a revised card should say which tokenizer defines the window.
Ruling: leaf record text is "<RFC 9535 Normalized Path>: <value>" with scalars and empty containers as leaves; leaves under a path item but outside a method subtree (path-level parameters) count for no operation - the attribution rule says overlap with /paths/<path>/<method> - path-level parameter leaves never score.
Ruling: retrieval scope is the query's own document (units of that doc only) - every W-GURU and W-REST query names its doc and the gold ops live in it - a cross-document scope would give lower absolute recall; the order question is unaffected as long as every arm uses the same scope.
Ruling: the harness was not locked and no arm was gated - the dry run on the control could not fit the budget (below), and the stage 1 rule is that the control has to fit the per-run budget before lock - nothing was measured, so nothing is voided.
Ruling: card rejected, not partial - with the measured throughput the three runnable open-model arms need about 8 hours of CPU (about 4 hours even if length-sorted batching doubles the probe rate) against a 90-minute cap and the section 3 default of 5 minutes per run; even W-REST alone needs about 97 minutes; a control-only partial cannot answer a question about rank stability across models - if a faster machine had been intended, the card should say where the embeddings run.
Ruling: frontier arm not runnable - /home/sahil/.config/jsonrag/ exists but keys.env is absent, so GEMINI_API_KEY is not available (checked without reading any value) - this alone would have made the verdict partial; it would have added the frontier bucket on W-GURU only (see next).
Ruling: the frontier arm can never run on W-REST under the card as written - section 3 (the card's out-of-bounds default) forbids sending the Spotify and TMDB specs to a free hosted tier that may train on inputs, which includes the Gemini free tier - a revised card should restrict the frontier arm to W-GURU and say how the stability rule treats a model with fewer strata.

## Feasibility measurements (dry run and probe)

Unit counts from harness/partition.py (pointers resolve, every operation covered in every partition):
w-rest: 2 docs, 94 ops; window-512 429, operation 94, leaf 19,092.
w-guru: 50 docs, 1,004 ops; window-512 2,052, operation 1,004, leaf 67,289.
Total units per model: 89,960 (leaf 86,381 of them, median 56-83 model tokens because each record
carries its Normalized Path).

Model tokens per partition (sum, with no truncation): bge/nomic tokenizer: leaf 5.88M, window 2.01M,
operation 0.81M; jina tokenizer: leaf 3.42M, window 1.32M, operation 0.51M. Operation units over
512 tokens: 705 of 1,098 (bge/nomic tokenizer), 304 (jina); over 8192: 1 (w-guru max 9,114).

Probe (harness/probe_throughput.py, 6 or 12 threads, single run each, load about 6, no other heavy
process): bge-small 30.6-31.4 leaf/s, 5.1 window/s; nomic fp32 8.6 leaf/s, 0.5 window/s; nomic int8
(-Q) 11.1 leaf/s, 0.8 window/s; jina-code 13.3 leaf/s, 1.3 window/s. The first control dry run
measured 4.6 window/s on w-rest while swap-bound.

Estimated build time for all 6 indexes (both workloads) per model, operation units taken at the window
rate: bge-small about 58 min; nomic fp32 about 286 min (int8 about 205); jina-code about 154 min.
Sum for the three open arms about 500 min. W-REST only: about 12 + 54 + 31 = 97 min.

---

# Run 2: card revision 1496f9b (approved 2026-11-09)

Started 2026-11-09 15:32:50 IST. Budget 240 minutes wall clock, 4 h Kaggle GPU, USD 1.50 spend (card).
Stopped 2026-11-09 15:41 IST at the card's Kaggle GPU precondition. Card intact
(`git diff --quiet card -- card.md` exit 0).

## Environment (run 2)

- OS, kernel, CPU, governor: as run 1 (Ubuntu 22.04.1 on WSL2, 5.15.167.4-microsoft-standard-WSL2, AMD Ryzen 5
  5500U 6C/12T, no scaling_governor file). RAM 7.6 GB, 3.2-5.3 GB available during this run. Load 0.1-2.5.
- The run 1 venv and cache were gone; rebuilt: Python 3.12 (uv 0.13.7), fastembed 0.9.1, onnxruntime 1.31.1,
  tokenizers 0.23.3, huggingface_hub 1.33.0, tiktoken 0.14.0, numpy 2.5.4, ruamel.yaml 0.19.1, jsonpointer 3.10.
- Kaggle CLI: `uvx --from kaggle==2.2.5 --with six kaggle` through harness/kaggle.sh. Account epichilfire3.
  Quota before: GPU 0.00 h used of 30 h (refresh 2026-11-14), TPU 0 of 20 h.
- Kaggle kernel image seen by the smoke kernel: Python 3.13, torch 2.11.0+cpu.
- Main repo: /home/sahil/projects/jsonrag at e3c9f60e018b9406b0df92bcc7a04e57814f3594, clean at start and at end.
- Control from: nothing copied (the main repo has no embedding code); arms/control/arm.json pins the fastembed
  0.9.1 files for BAAI/bge-small-en-v1.5 (Qdrant/bge-small-en-v1.5-onnx-Q @ aa8f8b06, model_optimized.onnx).
- Pinned revisions: nomic-ai/nomic-embed-text-v1.5 @ e9b67630 (onnx/model.onnx), jinaai/jina-embeddings-v2-base-code
  @ 516f4baf (onnx/model.onnx). Downloaded to cache/models/ (gitignored).
- Corpus check: eval/corpus/verify.py, run through harness/verify_corpus.py (write redirected): 421/421 hashes,
  0 failures.

## What was done before the stop

- W measured (harness/measure_window.py): W = 224 o200k_base tokens. Scan: 512 -> 97.8% of W-GURU windows over 512
  bge tokens, 480 97.2, 448 96.8, 416 95.0, 384 90.9, 352 78.9, 320 56.2, 288 25.2, 256 5.19, 224 0.02 (1 of 4,661).
- Partitions rebuilt with W = 224: w-guru window-512 4,661 / operation 1,004 / leaf 67,289; w-rest 981 / 94 / 19,092.
  Pointers resolve, every operation covered in every partition. Hashes in harness/units.sha256.json.
- harness/ortembed.py (one embedding routine for local CPU and the Kaggle kernel) reproduces fastembed 0.9.1 for the
  control: min cosine 0.99999988 over 287 W-REST units.
- Kaggle GPU smoke kernel pushed twice; both failed (below). Smoke kernel deleted afterwards (it held no data);
  its logs are in cache/kaggle/smoke{,2}/.
- Nothing uploaded to Kaggle. No OpenRouter call that costs money (one unauthenticated public GET of the
  text-embedding-3-large endpoint list: providers Azure and OpenAI, both USD 0.13/M). No embedding of any unit for
  the experiment.

## Rulings (run 2)

Ruling: the Kaggle GPU precondition failed and the run stops with status blocked - both smoke kernels (v1 with string metadata and machine_shape NvidiaTeslaT4; v2 with boolean metadata and --accelerator NvidiaTeslaT4) ran on a torch 2.11.0+cpu image with cuda_available false and could not resolve huggingface.co, which is the card's stated signature of an unverified account, and the card says stop and report, do not fall back to CPU for W-GURU - if the cause is something other than account verification (a Kaggle-side outage, a metadata field the 2.2.5 CLI ignores), a rerun after one more smoke push would show it; nothing was spent finding out.
Ruling: the W-REST local builds and the frontier arm were not started after the stop - the card's instruction is to stop, the decision rule needs W-GURU under every open model (Kendall distance on W-GURU picks the second model), and a W-REST-only result could not apply it; spending the frontier budget ahead of an unresolved blocker was not what the costed design approved - a rerun has to do about 100 minutes of local W-REST CPU work that could have been banked now.
Ruling: one smoke retry with a different metadata form, not more - two pushes with the same CPU-and-no-network result rule out the metadata encoding; further pushes would only burn time - none.
Ruling: deleted my own smoke kernel epichilfire3/p0-embed-gpu-smoke after saving its logs; did not touch epichilfire3/jsonrag-gpu-smoke, which is not from this run and was re-run by someone else at 10:08 UTC during this run - none; the logs are kept in cache/kaggle/.
Ruling: the embedding runtime is harness/ortembed.py on the fastembed model files, not fastembed itself - the same code has to run on Kaggle's CUDA provider and on local CPU so the 200-unit equivalence check compares like with like, and fastembed does not pin Hugging Face revisions - none for the control (checked equal to fastembed, min cosine 0.99999988); nomic and jina are not yet checked.
Ruling: window bge token counts include [CLS] and [SEP] - that is what the model receives against its 512 limit - at W = 256 the rate is 5.19% either way within a few windows; counting without specials could move W to 256.
Ruling: W-GURU queries are to be embedded locally, not on Kaggle - the card says Kaggle holds only W-GURU unit texts; the equivalence check covers local-versus-Kaggle vectors - none (not exercised in this run).
Ruling: verify.py is run through a wrapper that redirects its VALIDATION.json write into the subrepo - invariant 2 keeps the main repo read-only - none; main repo git status stayed clean.

---

# Run 3: card revision 1496f9b (same card as run 2), redispatched 2026-11-09

Started 2026-11-09 15:41:33 IST. Budget 240 minutes wall clock, 4 h Kaggle GPU, USD 1.50 spend (card).
Card intact (`git diff --quiet card -- card.md` exit 0, tag card = 1496f9b). First action: one smoke push
to re-check the Kaggle GPU precondition that blocked run 2.

## Rulings (run 3)

Ruling: started the local W-REST builds for code-aware and long-context while the smoke kernel sat in Kaggle's queue, before the GPU precondition resolved - unlike run 2 (CPU image, ran at once), this push queued for 20+ minutes, which is what a GPU queue looks like, and the W-REST CPU work (about an hour) is on the critical path of a 240-minute budget; the card allows W-REST to run in parallel with the Kaggle job and nothing leaves the machine - if the precondition fails anyway, about an hour of local CPU is wasted and nothing else.
Ruling: embedding vectors built before the harness lock are reused after it only if the code that built them (harness/ortembed.py, harness/embed_local.py, arms/*/arm.json) is byte-identical at the lock - index builds are one-time and not runs (card: Budget); every gate and measure row is computed after the lock - if the lock changes that code, the builds are redone.

## Environment (run 3)

- OS, kernel, CPU, governor, Python and library versions: as run 2 (same venv, same model files at the same pinned
  revisions). Load 0.6-12 during the run (P0-llm-screen ran beside it: LLM API calls, light CPU).
- Main repo: /home/sahil/projects/jsonrag at e3c9f60e018b9406b0df92bcc7a04e57814f3594. Dirty: one untracked file,
  docs/CONTEXT.md, not created by this run (seen at 16:43; absent at run 2's start). No tracked file modified.
- Corpus verified at 16:43 with eval/corpus/verify.py through harness/verify_corpus.py: 0 failures.
- Partitioner re-run at 16:44: all six units files hash-identical to harness/units.sha256.json.
- Control from: nothing copied (main repo has no embedding code); arms/control/arm.json as in run 2.
- OpenRouter credits before the frontier arm (16:25:23): total_credits 10, total_usage 0.286347; after (16:41:23):
  total_usage 0.914904. Delta 0.628557 against 0.629215 logged usage.cost (P0-llm-screen shares the account).
Ruling: the long-context W-REST leaf build was rerun with --tok-budget 4096 --threads 10 (the harness's own flags) after the first attempt was OOM-killed beside the frontier job and the second filled RAM and swap (4.6 GB RSS, swap 2047/2048 MB) and was stopped by me - the batch budget only changes batch composition and padding, which the A/A rebuild (control-aa, budget 6144) shows to be numerically negligible - if batch composition mattered, long-context's W-REST leaf vectors would differ slightly from a 16384-budget build; nothing in the code changed, so no amendment.
Ruling: amendment 1 (harness-lock-2): harness/check_fastembed.py runs the fastembed reference with batch_size 2 instead of 16 - with nomic at the 2,048-token cap a batch of 16 needs about 3.2 GB for one attention tensor and the check was OOM-killed twice (exit 137) on this 7.6 GB machine; the batch size of the reference side does not change any vector beyond float noise and changes nothing in any arm - voids the harness-lock gate rows for control, code-aware and frontier (logged 16:51-16:53 and 17:22), which are rerun under harness-lock-2; no measure row existed yet.
Ruling: the frontier arm was embedded (16:25-16:41, USD 0.629) while the smoke kernel was still queued, before the GPU precondition resolved - the card's precondition gates Kaggle uploads, not OpenRouter; the spend was inside the approved cap, followed the card's order (W-GURU window-512 + operation first, projection USD 0.629 < 1.50), and the request cache would make the vectors reusable by a rerun if the GPU had never come - had the GPU failed, USD 0.63 would have bought a result the verdict could only report as partial.
Ruling: the decision is taken at workload level (W-GURU all 500 queries, W-REST 157), with query styles reported separately and not decisive - the card's rule names workloads ("on W-GURU and on W-REST"), and section 2.3 asks for styles to be reported separately - a per-style rule would add W-GURU strata with near-ceiling recall@10 whose orders are ties; no difference beyond the margin changes sign within a style either.
Ruling: the partition order and the rule's differences use recall@10 (the key fixed in analyze.py since run 1, before any data); MRR orders and differences are reported beside it - the card lists recall@10 first and does not name the order metric - under MRR, window-512 vs leaf flips on W-REST (long-context -0.071, frontier +0.056) and the rule would carry bge-small plus text-embedding-3-large; the verdict states this at the top.
Ruling: decisive reading of "every pair whose difference exceeds the margin keeps the same sign" is literal (if any model's difference exceeds the margin, every model's difference must have the same sign; an exact 0 is not a flip); the robust reading (two models beyond the margin with opposite signs) is reported - both readings give stable here, so the choice does not matter for this result.
Ruling: the second-model tiebreak "higher absolute recall@10" is the mean recall@10 over the three partitions on W-GURU - the card does not say which partition - not exercised (stable).
Ruling: the A/A floor is a rebuild of the control with a different batch budget (6144 vs 16384 tokens), on the Kaggle T4 for W-GURU (same kernel session, fresh InferenceSession) and on local CPU for W-REST, scored against the control's query vectors - retrieval is deterministic, so rebuild noise is the only measurement noise besides query sampling - result: zero change in every cell; a cross-session GPU rebuild was not tried.
Ruling: the 200-unit equivalence sample is stratified 80 leaf / 60 window-512 / 60 operation, drawn with seed 20261109 - the card names the size, not the composition; operations carry the longest inputs where fp16/fp32 or CUDA/CPU differences would show - none.
Ruling: the measurement lock was held only for the scoring stages (A/A, measure, replay), each a few minutes; the CPU-heavy index builds ran without it - builds are not runs (card: Budget), retrieval quality is unaffected by load, and the lock protects timed work - an experiment timing wall-clock beside our builds would have measured our load; the lock was free at every take, and P0-llm-screen's own lock note said it did no wall-clock timing.
Ruling: the W-REST A/A rebuild was paused with SIGSTOP for about 20 minutes so the long-context W-REST leaf build could finish inside the 45-minute build cap (it finished at 34 minutes) - pausing changes no output - none.
Ruling: the frontier request body passes dimensions 3072 (the model default) and encoding_format float, and uses provider {"data_collection": "deny"} on W-GURU too - the card says full 3,072 dimensions and gives the provider object for the arm - none; every vector came back 3,072-d.
Ruling: HTTP 429/5xx are retried with backoff and not logged - none failed - a rate limit met and silently retried cannot be excluded from the Support record.
Ruling: deleted both p0-embed-gpu-smoke (after it passed; it held no data) and, once the 12 W-GURU files passed import and equivalence, the dataset epichilfire3/p0-embed-guru-units and kernel epichilfire3/p0-embed-guru, as the card requires; left epichilfire3/jsonrag-gpu-smoke alone (not from this run) - none.
Ruling: the replay reuses the verified W-GURU Kaggle vectors and rebuilds only the control's W-REST vectors from scratch in the clone - a second Kaggle round could have queued for another hour or more (the smoke queued 99 minutes) - the replay does not re-test GPU build reproducibility; the A/A rebuild on Kaggle covers that within one session.
Ruling: OpenRouter balance at the end (18:03:32) shows total_usage 2.031656, 1.117 above the reading taken right after the frontier arm; this card made no paid call after 16:41 (costs.tsv) - P0-llm-screen and P0-llm-frontier share the account and were spending - the balance delta overstates this card's spend; costs.tsv (USD 0.629215) is the number.
Ruling: ledger rows written after the amendment by my row helper (8 gate rows at 17:46:50, 4 at 17:51:00, the replay row at 18:03:30) carry harness_tag harness-lock instead of harness-lock-2, because the sed edit meant to update the helper's tag did not match; they ran on harness-lock-2 code (the tag and commit b538229 came first, 17:41:59) - the ledger is append-only, so a correction row (stage amend, status ok, no harness change) was appended instead of editing them - a reader who trusts the tag column alone would think those gates predate the amendment.
Ruling: the machine shut down at about 18:05 IST after the replay row and before the verdict was committed; resumed at 18:08 from disk (HEAD 793be28, tags intact, uncommitted notes.md, results.tsv and verdict.md checked complete, no processes or lock left); replay/ and cache/kaggle/{out,push} were already gone after the restart; no measurement was rerun because none was in flight - none.

Edit: `json-rag -> jsonrag for consistency`
