# Harness: P0-embed-screen

Run from the subrepo root. Every command has a timeout. Outputs go only under `<subrepo>/cache/` (gitignored) and
`<subrepo>/costs.tsv`. Corpus: read-only from `<main repo>/eval/corpus/data/{w-rest,w-guru}` (MAIN_REPO env var,
default /home/sahil/projects/jsonrag). An arm is selected only by `arms/<name>/arm.json`.

```sh
# environment (once)
timeout 900 uv venv -q .venv --python 3.12
timeout 900 uv pip install -q --python .venv/bin/python fastembed==0.9.1 "ruamel.yaml==0.19.1" \
  "ruamel.yaml.clib==0.2.15" "jsonpointer==3.10" tiktoken numpy huggingface_hub requests
HF_HOME=$PWD/cache/hf timeout 1800 .venv/bin/python harness/fetch_models.py control long-context code-aware

# 0. corpus check (main repo verify.py, its VALIDATION.json write redirected to cache/), before and after
timeout 600 .venv/bin/python harness/verify_corpus.py

# 1. window size W (once, before any embedding) -> harness/window.json (measured: W = 224)
timeout 600 .venv/bin/python harness/measure_window.py

# 2. partitions (model-independent; pointers resolve, every operation covered) -> cache/units/
timeout 900 .venv/bin/python harness/partition.py
#    harness/units.sha256.json holds the expected hashes; every embedder refuses other partitioner output

# 3. truncation rates at 512 and 2,048 per (model, workload, partition) -> cache/truncation.json
timeout 600 .venv/bin/python harness/truncation.py

# 4. Kaggle GPU precondition (card: Compute). Must print cuda_available true and a model card size.
timeout 180 harness/kaggle.sh kernels push -p harness/kaggle/smoke --accelerator NvidiaTeslaT4
timeout 60  harness/kaggle.sh kernels status epichilfire3/p0-embed-gpu-smoke
timeout 180 harness/kaggle.sh kernels output epichilfire3/p0-embed-gpu-smoke -p cache/kaggle/smoke

# 5. index builds (one-time, not runs; each <= 45 min)
#  W-GURU on Kaggle (private dataset of W-GURU unit texts only + private GPU kernel; control twice for A/A)
timeout 300 .venv/bin/python harness/kaggle_stage.py
timeout 900 harness/kaggle.sh datasets create -p cache/kaggle/push/dataset -q
timeout 300 harness/kaggle.sh kernels push -p cache/kaggle/push/kernel --accelerator NvidiaTeslaT4
timeout 60  harness/kaggle.sh kernels status epichilfire3/p0-embed-guru
timeout 1800 harness/kaggle.sh kernels output epichilfire3/p0-embed-guru -p cache/kaggle/out
timeout 600 .venv/bin/python harness/kaggle_import.py cache/kaggle/out
#  W-REST and all query vectors on this machine (CPU)
timeout 2700 .venv/bin/python harness/embed_local.py <arm> w-rest queries operation window-512 leaf --threads 11
timeout 600  .venv/bin/python harness/embed_local.py <arm> w-guru queries --threads 11
#  A/A rebuild of the control on W-REST (different batch budget; W-GURU's A/A rebuild runs in the Kaggle kernel)
timeout 2700 .venv/bin/python harness/embed_local.py control w-rest operation window-512 leaf --tag control-aa --tok-budget 6144 --threads 11
#  frontier arm through OpenRouter, provider data_collection deny, costs to costs.tsv
timeout 60   harness/openrouter.sh harness/frontier.py credits
timeout 2700 harness/openrouter.sh harness/frontier.py embed w-guru window-512 operation
timeout 300  harness/openrouter.sh harness/frontier.py project      # stop the arm if > USD 1.50
timeout 2700 harness/openrouter.sh harness/frontier.py embed w-guru leaf queries
timeout 2700 harness/openrouter.sh harness/frontier.py embed w-rest window-512 operation leaf queries

# 6. gate, per arm, in order, stop at first failure
#  (a) it builds: ortembed.py reproduces fastembed 0.9.1 on the arm's pinned files (ONNX arms)
timeout 900 .venv/bin/python harness/check_fastembed.py <arm>
#  (b) equivalence (card): 200-unit W-GURU sample, local CPU vs Kaggle GPU, per-unit cosine >= 0.999
timeout 900 .venv/bin/python harness/embed_local.py <arm> w-guru sample200 --threads 11
timeout 300 .venv/bin/python harness/equivalence.py <arm>
#  (c) correctness (card): pointers resolve, union covers every operation (partition.py asserts both), identical
#      unit sets across models (every embedder hash-checks the same units files; kaggle_import.py checks ids)

# 7. score (one run per arm; deterministic) and analyse
timeout 300 .venv/bin/python harness/score.py <arm>
timeout 300 .venv/bin/python harness/score.py control-aa control      # A/A rebuild, control's query vectors
timeout 300 .venv/bin/python harness/analyze.py cache/analysis.json control long-context code-aware frontier --aa control-aa
```

`harness/kaggle.sh` exports KAGGLE_API_TOKEN from keys.env into the CLI process only and refuses the `auth` and
`config` subcommands. `harness/openrouter.sh` does the same for OPENROUTER_API_KEY and runs the given script.
Files from run 1 kept for the record but not used: `embed.py`, `probe_throughput.py`.

Edit: `json-rag -> jsonrag for consistency`
