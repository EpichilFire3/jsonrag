"""Stage the W-GURU Kaggle upload and the embed kernel under cache/kaggle/push/ (nothing is pushed here).

  cache/kaggle/push/dataset/  private dataset epichilfire3/p0-embed-guru-units: w-guru.<partition>.jsonl with
                              {"id","text"} only, taken from the hash-checked partitioner output. W-GURU only.
  cache/kaggle/push/kernel/   private kernel epichilfire3/p0-embed-guru: ortembed.py + ARMS + ORDER + embed_body.py.

ORDER is (tag, arm, tok_budget). The control runs twice: 'control' and 'control-aa' (A/A rebuild with a different
batch budget, so batch composition and padding differ).
"""
import hashlib
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
UNITS = os.path.join(SUB, "cache", "units")
PUSH = os.path.join(SUB, "cache", "kaggle", "push")
EXPECTED = json.load(open(os.path.join(HERE, "units.sha256.json")))
ORDER = [("control", "control", 16384), ("code-aware", "code-aware", 16384), ("long-context", "long-context", 16384),
         ("control-aa", "control", 6144)]


def main():
    shutil.rmtree(PUSH, ignore_errors=True)
    ds, kd = os.path.join(PUSH, "dataset"), os.path.join(PUSH, "kernel")
    os.makedirs(ds)
    os.makedirs(kd)
    for p in ("window-512", "operation", "leaf"):
        src = os.path.join(UNITS, "w-guru.%s.jsonl" % p)
        if hashlib.sha256(open(src, "rb").read()).hexdigest() != EXPECTED["w-guru.%s" % p]:
            raise SystemExit("units hash mismatch %s" % src)
        with open(os.path.join(ds, "w-guru.%s.jsonl" % p), "w") as f:
            for line in open(src):
                u = json.loads(line)
                assert u["id"].split("|")[0] == u["doc"] and u["doc"].endswith((".yaml", ".json"))
                f.write(json.dumps({"id": u["id"], "text": u["text"]}, ensure_ascii=False) + "\n")
    json.dump({"title": "p0-embed-guru-units", "id": "epichilfire3/p0-embed-guru-units",
               "licenses": [{"name": "other"}],
               "description": "Private scratch dataset for an embedding experiment: chunked text of openly licensed "
                              "APIs.guru OpenAPI documents (W-GURU). Deleted after use."},
              open(os.path.join(ds, "dataset-metadata.json"), "w"), indent=1)
    arms = {n: json.load(open(os.path.join(SUB, "arms", n, "arm.json"))) for n in ("control", "long-context", "code-aware")}
    code = open(os.path.join(HERE, "ortembed.py")).read()
    code += "\nARMS = %s\nORDER = %s\n" % (json.dumps(arms, indent=1), json.dumps(ORDER))
    code += open(os.path.join(HERE, "kaggle", "embed_body.py")).read()
    open(os.path.join(kd, "embed_guru.py"), "w").write(code)
    json.dump({"id": "epichilfire3/p0-embed-guru", "title": "p0-embed-guru", "code_file": "embed_guru.py",
               "language": "python", "kernel_type": "script", "is_private": True, "enable_gpu": True,
               "enable_tpu": False, "enable_internet": True, "machine_shape": "NvidiaTeslaT4",
               "dataset_sources": ["epichilfire3/p0-embed-guru-units"], "competition_sources": [],
               "kernel_sources": [], "model_sources": []}, open(os.path.join(kd, "kernel-metadata.json"), "w"), indent=1)
    for f in sorted(os.listdir(ds)):
        print(f, os.path.getsize(os.path.join(ds, f)))
    print("kernel", os.path.getsize(os.path.join(kd, "embed_guru.py")))


if __name__ == "__main__":
    main()
