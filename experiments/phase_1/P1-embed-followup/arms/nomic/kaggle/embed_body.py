
# ---- Kaggle driver (appended after embedder_core.py and the ARMS constant by harness/kaggle_stage.py) ----
# Embeds every <model>.<workload>.<mode>.jsonl of the attached private dataset ({"sha","text"} rows, open texts only)
# on CUDA at the pinned revisions. Writes /kaggle/working/<stem>.npy (+ .sha.txt) and run.json. No text is written out.
import glob as _glob  # noqa: E402
import subprocess as _sp  # noqa: E402
import sys as _sys  # noqa: E402
import time as _time  # noqa: E402

_t0 = _time.time()
_p = _sp.run([_sys.executable, "-m", "pip", "install", "-q", "onnxruntime-gpu==1.31.1", "tokenizers==0.23.3",
              "huggingface_hub"], capture_output=True, text=True)
print("pip rc", _p.returncode, (_p.stdout + _p.stderr)[-600:], flush=True)
import onnxruntime as _ort  # noqa: E402
from huggingface_hub import hf_hub_download as _dl  # noqa: E402

try:
    _ort.preload_dlls()
except Exception as _e:  # noqa: BLE001
    print("preload_dlls", repr(_e), flush=True)
RUN = {"ort": _ort.__version__, "providers": _ort.get_available_providers(), "pip_s": _time.time() - _t0, "items": []}
try:
    import torch as _torch
    RUN["device"] = _torch.cuda.get_device_name(0)
    RUN["cuda_available"] = bool(_torch.cuda.is_available())
except Exception as _e:  # noqa: BLE001
    RUN["device_error"] = repr(_e)
print("RUN", json.dumps(RUN), flush=True)

_jobs = sorted(_glob.glob("/kaggle/input/**/nomic.*.jsonl", recursive=True))
assert _jobs, "no job files"
OUT = "/kaggle/working"
MODELS = "/tmp/models"
_ready = {}


def _embedder(arm_name):
    if arm_name not in _ready:
        arm = ARMS[arm_name]
        d = model_dir(MODELS, arm)
        for f in ("tokenizer.json", "config.json", "tokenizer_config.json", arm["onnx_file"]):
            _dl(arm["repo"], f, revision=arm["revision"], local_dir=d)
        e = Embedder(arm, MODELS, providers=("CUDAExecutionProvider", "CPUExecutionProvider"), tok_budget=TOK_BUDGET)
        prov = e.sess.get_providers()
        assert prov[0] == "CUDAExecutionProvider", prov
        _ready[arm_name] = e
    return _ready[arm_name]


for _path in _jobs:
    stem = os.path.basename(_path)[:-len(".jsonl")]
    arm_name, workload, mode = stem.split(".")
    arm = ARMS[arm_name]
    prefix = arm["doc_prefix"] if mode == "document" else arm["query_prefix"]
    try:
        rows = [json.loads(l) for l in open(_path)]
        e = _embedder(arm_name)
        t = _time.time()
        v = e.embed([prefix + r["text"] for r in rows])
        dt = _time.time() - t
        np.save(os.path.join(OUT, stem + ".npy"), v)
        open(os.path.join(OUT, stem + ".sha.txt"), "w").write("\n".join(r["sha"] for r in rows) + "\n")
        item = {"job": stem, "n": len(rows), "dim": int(v.shape[1]), "seconds": dt, "revision": arm["revision"],
                "tok_budget": TOK_BUDGET}
        print("ITEM", json.dumps(item), flush=True)
    except Exception as _e:  # noqa: BLE001
        item = {"job": stem, "error": repr(_e)}
        print("ERROR", json.dumps(item), flush=True)
    RUN["items"].append(item)
    json.dump(RUN, open(os.path.join(OUT, "run.json"), "w"), indent=1)
RUN["total_s"] = _time.time() - _t0
json.dump(RUN, open(os.path.join(OUT, "run.json"), "w"), indent=1)
print("DONE", json.dumps({"total_s": RUN["total_s"]}), flush=True)
