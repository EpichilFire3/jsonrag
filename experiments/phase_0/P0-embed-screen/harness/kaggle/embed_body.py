
# ---- Kaggle driver (appended after ortembed.py and the ARMS / ORDER constants by harness/kaggle_stage.py) ----
# Embeds the W-GURU unit texts of the attached private dataset with each open arm, on CUDA, at pinned revisions.
# Writes /kaggle/working/<tag>.w-guru.<partition>.npy (+ .ids.txt) and run.json. No corpus content is written out.
import subprocess as _sp
import sys as _sys
import time as _time

_t0 = _time.time()
_p = _sp.run([_sys.executable, "-m", "pip", "install", "-q", "onnxruntime-gpu==1.31.1", "tokenizers==0.23.3",
              "huggingface_hub"], capture_output=True, text=True)
print("pip rc", _p.returncode, (_p.stdout + _p.stderr)[-600:], flush=True)
import glob as _glob  # noqa: E402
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
except Exception as _e:  # noqa: BLE001
    RUN["device_error"] = repr(_e)
print("RUN", json.dumps(RUN), flush=True)

_src = [d for d in _glob.glob("/kaggle/input/**/w-guru.leaf.jsonl", recursive=True)]
assert len(_src) == 1, _src
SRC = os.path.dirname(_src[0])
OUT = "/kaggle/working"
MODELS = "/tmp/models"

UNITS = {}
for _part in ("window-512", "operation", "leaf"):
    rows = [json.loads(l) for l in open(os.path.join(SRC, "w-guru.%s.jsonl" % _part))]
    UNITS[_part] = ([r["id"] for r in rows], [r["text"] for r in rows])
    print("units", _part, len(rows), flush=True)

for tag, name, tok_budget in ORDER:
    arm = ARMS[name]
    try:
        d = model_dir(MODELS, arm)
        for f in ("tokenizer.json", "config.json", "tokenizer_config.json", arm["onnx_file"]):
            _dl(arm["repo"], f, revision=arm["revision"], local_dir=d)
        e = Embedder(arm, MODELS, providers=("CUDAExecutionProvider", "CPUExecutionProvider"), tok_budget=tok_budget)
        prov = e.sess.get_providers()
        assert prov[0] == "CUDAExecutionProvider", prov
        for _part in ("window-512", "operation", "leaf"):
            ids, texts = UNITS[_part]
            t = _time.time()
            v = e.embed([arm["doc_prefix"] + x for x in texts])
            dt = _time.time() - t
            np.save(os.path.join(OUT, "%s.w-guru.%s.npy" % (tag, _part)), v)
            open(os.path.join(OUT, "%s.w-guru.%s.ids.txt" % (tag, _part)), "w").write("\n".join(ids) + "\n")
            item = {"tag": tag, "arm": name, "partition": _part, "n": len(ids), "dim": int(v.shape[1]), "seconds": dt,
                    "providers": prov, "tok_budget": tok_budget, "revision": arm["revision"]}
            RUN["items"].append(item)
            print("ITEM", json.dumps(item), flush=True)
            json.dump(RUN, open(os.path.join(OUT, "run.json"), "w"), indent=1)
        del e
    except Exception as _e:  # noqa: BLE001
        RUN["items"].append({"tag": tag, "arm": name, "error": repr(_e)})
        print("ERROR", tag, repr(_e), flush=True)
RUN["total_s"] = _time.time() - _t0
json.dump(RUN, open(os.path.join(OUT, "run.json"), "w"), indent=1)
print("DONE", json.dumps({"total_s": RUN["total_s"]}), flush=True)
