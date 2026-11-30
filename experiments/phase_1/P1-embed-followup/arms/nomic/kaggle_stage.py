"""Stage the Kaggle upload and the embed kernel under cache/kaggle/push/ (nothing is pushed here).

  cache/kaggle/push/dataset/  private dataset epichilfire3/p1-ef-open-texts: the nomic job files of the OPEN workloads
                                   (w-guru, w-soc, w-big), {"sha","text"} rows. W-REST and W-PM are never staged.
  cache/kaggle/push/kernel/        private kernel epichilfire3/p1-ef-embed: embedder_core.py + ARMS + embed_body.py.
"""
import json
import shutil
import sys

from common import SUB, MAIN
from nomic import ARM

PUSH = SUB / "cache" / "kaggle" / "push"
OPEN = ("w-guru", "w-soc", "w-big")
TOK_BUDGET = 16384


def main():
    shutil.rmtree(PUSH, ignore_errors=True)
    ds, kd = PUSH / "dataset", PUSH / "kernel"
    ds.mkdir(parents=True)
    kd.mkdir(parents=True)
    staged = []
    for w in OPEN:
        for mode in ("query", "document"):
            src = SUB / "cache" / "jobs" / f"nomic.{w}.{mode}.jsonl"
            assert "rest" not in src.name and "pm" not in w
            shutil.copyfile(src, ds / src.name)
            staged.append(src.name)
    json.dump({"title": "p1-ef-open-texts", "id": "epichilfire3/p1-ef-open-texts", "licenses": [{"name": "other"}],
               "description": "Private scratch dataset for an embedding experiment: texts built from openly licensed API "
                              "descriptions (APIs.guru, open W-SOC and W-BIG specifications) and their queries. Deleted after use."},
              open(ds / "dataset-metadata.json", "w"), indent=1)
    code = (SUB / "arms" / "nomic" / "embedder_core.py").read_text()
    code += "\nARMS = %s\nTOK_BUDGET = %d\n" % (json.dumps({"nomic": ARM}, indent=1), TOK_BUDGET)
    code += (SUB / "arms" / "nomic" / "kaggle" / "embed_body.py").read_text()
    (kd / "embed_open.py").write_text(code)
    json.dump({"id": "epichilfire3/p1-ef-embed", "title": "p1-ef-embed", "code_file": "embed_open.py", "language": "python",
               "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_tpu": False,
               "enable_internet": True, "machine_shape": "NvidiaTeslaT4",
               "dataset_sources": ["epichilfire3/p1-ef-open-texts"], "competition_sources": [], "kernel_sources": [],
               "model_sources": []}, open(kd / "kernel-metadata.json", "w"), indent=1)
    for f in sorted(ds.iterdir()):
        print(f.name, f.stat().st_size)
    print("kernel", (kd / "embed_open.py").stat().st_size)


if __name__ == "__main__":
    main()
