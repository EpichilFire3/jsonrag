# Notes: P1-embed-followup

Started 2026-11-27 15:46 IST. Card intact at start (`git diff --quiet card -- card.md` clean, tag `card` 4d83997).

## Environment

- OS: Ubuntu 22.04.1 on WSL2, kernel 5.15.167.4-microsoft-standard-WSL2. CPU AMD Ryzen 5 5500U (12 threads), 12 GB RAM, 4 GB swap, no GPU.
- Frequency governor: none exposed (/sys/devices/system/cpu/cpu0/cpufreq absent under WSL2); cannot pin. Recorded as such.
- Interpreter for every harness script: the main repo's `.venv/bin/python` (3.12.16, numpy 2.5.4, onnxruntime 1.31.1,
  tokenizers 0.23.3, tiktoken 0.14.0, pydantic 2.14.3, bm25s 0.3.16), used read-only; the harness adds the main repo's
  `src`, `eval/src` and `experiments/phase_1/P1-retrieval/src` to sys.path and imports P1's code unmodified. No PYTHONDONTWRITEBYTECODE
  surprises: `sys.dont_write_bytecode = True`, so no __pycache__ is written in the main repo by this harness.
- Main repo commit `b3c0a45bda3ef0908545af8d411faec089b2696c` (branch development), working tree clean at start. P1's recorded run
  was at `de4f17d3a7585993b2868639b9f82bfead41fb01`; the reproduction gate shows the code the harness imports reproduces its numbers.
- Control copied from (read-only): embedding vectors in `~/.cache/jsonrag/embeddings/BAAI-bge-small-en-v1-5/5c38ec7c405ec4b44b94cc5a9bb96e735b38267a/`
  (1,462,752 entries), 3-large vectors in `~/.cache/jsonrag/embeddings/openai-text-embedding-3-large/openrouter-api/` (33,158 entries at start).
  Cells, scopes, text builders, retrievers, hybrid fusion and scoring: `experiments/phase_1/P1-retrieval/src/p1_retrieval/`, imported, not copied.
- nomic: model files copied from `.epf3/experiment/P0-embed-screen/cache/models/nomic-ai__nomic-embed-text-v1.5@e9b6763023c676ca8431644204f50c2b100d9aab`
  into `cache/models/` (read-only source), fp32 `onnx/model.onnx`, mean pooling, revision e9b6763023c676ca8431644204f50c2b100d9aab
  (experiments/phase_0/P0-embed-screen/arms/long-context/arm.json).
- Kaggle CLI 2.2.5 through `arms/nomic/kaggle.sh` (phase 0's wrapper, copied unchanged), account epichilfire3.
- Subrepo: /home/sahil/projects/jsonrag/.epf3/experiment/P1-embed-followup.

## Rulings

Ruling: the arms' embedding tooling (arms/nomic: embedder core, Kaggle staging and kernel body, local embed script) lives under arms/, not harness/ - the harness is the workload, the correctness check and the measure commands; vectors are the arms' build products, and a Kaggle-side fix is an arm fix, not a harness amendment - if wrong, an arm fix would be misread as a harness amendment; none expected.
Ruling: W-GURU is the decision set only (own-scope queries on documents with more than 10 operations: 600 queries, 3,693 operations, 40 files), exactly P1's `is_decisive` rule; documents with 10 or fewer operations are neither embedded nor scored - the card names the decision set as the W-GURU workload and every embedded text costs Kaggle time - if wrong, nothing the rules read is lost; P1's non-decisive W-GURU rows are not part of any rule.
Ruling: nomic input limit is 8192 tokens at embedding time (card), where phase 0 capped at 2,048 - the card says 8192-token input and the hypothesis rests on it - if wrong, texts between 2,049 and 8,192 tokens (1.5% of W-GURU's, 0.3% of W-BIG's dense texts) get different vectors. The ONNX graph's rotary position embeddings accept lengths past 2,048 without error (probed on CPU to 4,256 tokens) but nomic-embed-text-v1.5's config sets rotary_scaling_factor null, so positions past 2,048 are unscaled extrapolation; no reference implementation was available to compare vectors there.
Ruling: scoring is deterministic given the cache, so the A/A noise floor of the recall metric is exactly 0 for a rescore, and the uncertainty that matters is query sampling; every contrast therefore carries a paired bootstrap interval over queries (10,000 resamples, seed 20261127) and the rules act on point estimates against the card's 3-point margin, as the card says - the card's decision rules do not use the A/A floor, only the margin - if wrong, the A/A row is a formality; it is still run (rescoring the control twice in separate processes, plus the bge-small CPU rebuild of the 94 missing W-REST texts against GPU-free repeat).
Ruling: the interaction rule's "best E = full cell" is taken per model and workload as the better of cells 5 and 6 by recall@10 on that workload, and the E levels are represented by cell 1 (terse, lead; cell 3 also reported), cell 4 (descriptive) and cell 7 (multi-view); full is the reference - the card's seven cells carry one dense cell per level except terse - if wrong, the descriptive and multi-view marks rest on one cell each.
Ruling: 3-large rows for cells 3, 4, 5 and 6 on W-GURU and W-REST (and cell 3/4/5 on none other) are scored from the cache where every text is already cached, at no cost - needed to state the direction 3-large showed for the descriptive level; the card names cached rows for the two lead cells only, and this adds none that cost money - if wrong, ignore the extra rows; the card's own rows are unaffected.
Ruling: the interaction "holds" is stated per workload (W-GURU, W-REST) and the overall statement is "holds" only when both hold - the card's rule gives a per-level criterion but not how to combine the two decision workloads - if wrong, the per-workload cells in the table carry the information.

## Dry-run projection (before any paid call; card: at most 12 h and USD 3.00)

- Open workloads' nomic texts: 48,929 unique documents + 1,607 queries = 11.33M nomic tokens (arms/nomic/tokcount.py); Kaggle T4 fp32 ONNX,
  projected well under 1 h of GPU (quota cap 2 h). W-REST: 470 documents + 157 queries = 121k tokens locally on CPU, measured ~1k tokens/s -> about 2 to 4 minutes.
- 3-large: only the W-BIG full.long texts are uncached (3,056 texts, 1,257,055 cl100k tokens after the 8,191 clip): projected USD 0.1634 at USD 1.3e-7 per token.
  Every other dense text of cells 1 to 7 on W-BIG, and the W-GURU and W-REST rows, is already cached (multi-view's three views hold terse.none, descriptive.none and full.none).
- bge-small: only W-REST full.long (94 texts) is uncached; embedded locally with P1's LocalEmbedder (restricted data stays local).
- Projection: about 1.5 h wall-clock including Kaggle queue, USD 0.16. Within both limits; the run proceeds as the card's approval says.

Ruling: bge-small's 94 missing W-REST texts are embedded locally with jsonrag.local_embedder.LocalEmbedder (P1's own path, BAAI model.onnx at the P1 revision), not through the harness' Kaggle embedder - W-REST is restricted so it never goes to Kaggle; and no open-workload bge text is missing - if wrong, those 94 vectors differ from a Kaggle build by float noise; they are P1's own embedder.

Incident: while appending the A/A row I ran a sed over results.tsv that rewrote the load column of every earlier row (nicenone -> nice10); I noticed within a minute, restored the file with `git checkout results.tsv` (the earlier rows are the committed versions, untouched), and appended the A/A row again with its own load label. No earlier row's value changed in the committed history; the gate and dry-run rows keep `nicenone` because they were not timed under epf3-slot.

Ruling: the main repo's test suite was not run - the card's Out of bounds forbids test-suite runs, so "the tests pass" for every arm is the card's own correctness checks: harness/repro.py (30 P1 rows reproduced exactly), harness/gate.py (vectors present and unit norm, every returned id valid per P1's is_returned_valid, answered query ids equal the control's) and, for nomic, the 200-unit Kaggle/CPU equivalence (min cosine 0.99999988) - if wrong, a defect in a product test the harness never touches would go unseen; no product code was changed.
Ruling: harness/gate.py was added after the first lock as amendment 1 (tag harness-lock-2, a new file; no existing harness file changed; `git diff harness-lock harness-lock-2 -- harness` is that one file) because the first lock held a reproduction gate but no per-arm gate; the two dry-run rows taken before it are voided in the ledger and the reproduction gate was rerun under harness-lock-2 (30 of 30) before any new number counted - if wrong, the gate rows and everything after would need a rerun; none of it was timed.
Ruling: results/supplement_ci.py (interaction-shift and per-specification intervals) was written after the lock and kept outside harness/ - the card asks for a paired bootstrap interval on every contrast a rule uses and harness/analyze.py printed points only for those two; the supplement uses the harness' own bootstrap routine and reads results/perq only - if wrong, the supplement tables are extras; the rules and their point estimates come from the locked analyze.py.
Ruling: complexity is reported as line counts (harness 820 lines, arm tooling 508, replay.sh 11) and no new dependencies; scc, lizard and radon are not installed here and an attempt to fetch lizard with uvx was blocked by the permission layer, so cyclomatic and cognitive complexity are not reported - no product code changed, so the card calls complexity not relevant to the decision - if wrong, the decision does not move.
Ruling: the measure ledger rows carry a load label of 0.90/nice10, the load average sampled just before the measuring step; the step itself kept no load log - the nice value (10) was read from `epf3-slot --slots 3 -- nice` - if wrong, a row measured under heavy load would be rerun; the metric is a deterministic rescoring, so load cannot move a value (the replay reproduced all 6,600 per-query values exactly).
Ruling: the replay cloned the subrepo at commit 7bbf3bd (the 3-large arm commit, which holds the harness at harness-lock) and reran W-BIG cells 1 to 7 and W-GURU cells 1 and 7 for the control and 3-large (18 files, 6,600 per-query values); it did not rerun the Kaggle embedding or the 3-large API calls - those vectors come from the shared cache, as they did in the measurement - if wrong, vector generation is not re-tested by the replay; nomic's GPU/CPU equivalence check stands in for it.
Ruling: MRR@10 is the reciprocal rank of the first hit retrieving a gold operation within the top 10 (0 when none), from P1's scorer on the first 10 hits; P1's own MRR column uses the first 20 hits, so MRR values here are not comparable to P1's MRR column - the card asks for MRR@10 - if wrong, only the secondary column changes.
Ruling: the A/A row was appended to the ledger a few seconds after the measuring step started (the sed incident above delayed it); the A/A runs themselves finished at 16:48:17 before the step began - the order was A/A first, but the ledger timestamp shows otherwise.
Ruling: the Kaggle dataset p1-ef-open-texts and the kernels p1-ef-embed and p1-ef-gpu-smoke, which I created, were deleted from Kaggle after the vectors were imported, and the local Kaggle download, job files (including W-REST texts) and model copy were removed from cache/ - the dataset's description said "Deleted after use" and the restricted W-REST job files had no reason to stay - if wrong, a rerun regenerates them with harness/inventory.py and arms/nomic/kaggle_stage.py; the vectors stay in the shared embedding cache.

Edit: `json-rag -> jsonrag for consistency`
