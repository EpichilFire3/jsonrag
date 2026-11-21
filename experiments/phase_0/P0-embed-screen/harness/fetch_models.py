"""Download each ONNX arm's model files at its pinned revision into cache/models/<repo>@<revision>/."""
import json, os, sys
from huggingface_hub import hf_hub_download
SUB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for name in sys.argv[1:]:
    a = json.load(open(os.path.join(SUB, "arms", name, "arm.json")))
    d = os.path.join(SUB, "cache", "models", "%s@%s" % (a["repo"].replace("/", "__"), a["revision"]))
    for f in ("tokenizer.json", "config.json", "tokenizer_config.json", a["onnx_file"]):
        p = hf_hub_download(a["repo"], f, revision=a["revision"], local_dir=d)
        print(name, f, os.path.getsize(p), flush=True)
