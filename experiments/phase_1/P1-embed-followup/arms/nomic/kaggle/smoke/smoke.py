# GPU precondition for P0-embed-screen: torch.cuda.is_available() and one Hugging Face model card fetch.
# Also probes onnxruntime-gpu (the runtime the embed kernel uses). No corpus content.
import json, subprocess, sys, time, urllib.request
out = {}
try:
    import torch
    out["torch"] = torch.__version__
    out["cuda_available"] = bool(torch.cuda.is_available())
    out["device"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    out["torch_cuda"] = torch.version.cuda
except Exception as e:
    out["torch_error"] = repr(e)
try:
    r = urllib.request.urlopen("https://huggingface.co/BAAI/bge-small-en-v1.5/raw/main/README.md", timeout=30)
    out["hf_model_card_bytes"] = len(r.read())
except Exception as e:
    out["hf_model_card_error"] = repr(e)
print("SMOKE", json.dumps(out), flush=True)
if not (out.get("cuda_available") and out.get("hf_model_card_bytes")):
    sys.exit(0)
t = time.time()
p = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "onnxruntime-gpu==1.31.1", "tokenizers==0.23.3",
                    "huggingface_hub"], capture_output=True, text=True)
out["pip_rc"] = p.returncode
out["pip_tail"] = (p.stdout + p.stderr)[-800:]
try:
    import onnxruntime as ort
    out["ort"] = ort.__version__
    out["ort_available_providers"] = ort.get_available_providers()
    try:
        ort.preload_dlls()
    except Exception as e:
        out["preload_error"] = repr(e)
    from huggingface_hub import hf_hub_download
    f = hf_hub_download("Qdrant/bge-small-en-v1.5-onnx-Q", "model_optimized.onnx",
                        revision="aa8f8b060edb00e03bfdd08813a2949946c8ba55")
    so = ort.SessionOptions()
    s = ort.InferenceSession(f, so, providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
    out["session_providers"] = s.get_providers()
    import numpy as np
    ids = np.array([[101] + [2023] * 500 + [102]] * 64, dtype=np.int64)
    feed = {"input_ids": ids, "attention_mask": np.ones_like(ids)}
    if "token_type_ids" in [i.name for i in s.get_inputs()]:
        feed["token_type_ids"] = np.zeros_like(ids)
    s.run(None, feed)
    t1 = time.time()
    for _ in range(5):
        y = s.run(None, feed)[0]
    out["bge_q_64x502_s_per_batch"] = (time.time() - t1) / 5
    out["out_shape"] = list(y.shape)
except Exception as e:
    out["ort_error"] = repr(e)
out["ort_probe_s"] = time.time() - t
print("SMOKE2", json.dumps(out), flush=True)
