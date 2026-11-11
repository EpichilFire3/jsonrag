"""Record the OpenRouter credit balance: python3 -I balance.py before|after[_<tag>]  -> ../balance.json"""
import json, os, sys, time, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR
from answer import key
d = json.load(urllib.request.urlopen(urllib.request.Request("https://openrouter.ai/api/v1/credits",
                                                            headers={"Authorization": f"Bearer {key()}"})))["data"]
p = os.path.join(VDIR, "balance.json")
b = json.load(open(p)) if os.path.exists(p) else {}
b[sys.argv[1]] = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "total_credits": d["total_credits"],
                  "total_usage": d["total_usage"], "balance": round(d["total_credits"] - d["total_usage"], 6)}
json.dump(b, open(p, "w"), indent=1)
print(sys.argv[1], b[sys.argv[1]]["balance"])
