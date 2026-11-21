"""Measure W for window-512 (card: Held fixed). W is cut in o200k_base tokens, the largest W in steps of 32 for which
at most 5 percent of W-GURU windows exceed 512 tokens in the bge-small-en-v1.5 tokenizer (special tokens included,
as the model receives them). Writes harness/window.json. Run once, before any embedding."""
import json, os, sys
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SUB = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import partition as P  # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

ctrl = json.load(open(os.path.join(SUB, "arms", "control", "arm.json")))
tok = Tokenizer.from_file(os.path.join(SUB, "cache", "models", "%s@%s" % (ctrl["repo"].replace("/", "__"), ctrl["revision"]), "tokenizer.json"))
tok.no_truncation(); tok.no_padding()
qs = [json.loads(l) for l in open(os.path.join(P.CORPUS, "data", "w-guru", "queries.jsonl"))]
docs = sorted({q["doc"] for q in qs})
texts = []
for d in docs:
    raw = P.load_doc(os.path.join(P.CORPUS, "data", "w-guru", d))
    doc = json.loads(json.dumps(raw, ensure_ascii=False, default=str))
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False)
    toks = P.ENC.encode(text, disallowed_special=())
    _, offs = P.ENC.decode_with_offsets(toks)
    texts.append((text, toks, offs))
res = {}
for W in range(512, 31, -32):
    wins = []
    for text, toks, offs in texts:
        for i in range(0, len(toks), W):
            wins.append(text[offs[i]:(offs[i + W] if i + W < len(toks) else len(text))])
    lens = [len(e.ids) for e in tok.encode_batch(wins)]
    over = sum(1 for x in lens if x > 512)
    res[W] = {"windows": len(wins), "over_512": over, "frac": over / len(wins)}
    print(W, res[W], flush=True)
    if over / len(wins) <= 0.05:
        break
W = max(w for w, r in res.items() if r["frac"] <= 0.05)
json.dump({"W": W, "rule": "largest W (o200k_base, step 32) with <= 5% of W-GURU windows over 512 bge-small tokens incl. [CLS]/[SEP]",
           "scan": res}, open(os.path.join(HERE, "window.json"), "w"), indent=1)
print("W =", W)
