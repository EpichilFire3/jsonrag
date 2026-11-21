"""Feasibility probe: units/s per model on 400 W-GURU leaf units (every 8th of the first 4000, batch 64) and 40
W-GURU windows (batch 8). Usage: probe_throughput.py <model>@<threads> ... (run from the subrepo root)."""
import json, time, sys
from fastembed import TextEmbedding
texts=[json.loads(l)['text'] for i,l in zip(range(4000), open('cache/units/w-guru.leaf.jsonl'))][::8][:400]
wins=[json.loads(l)['text'] for i,l in zip(range(40), open('cache/units/w-guru.window-512.jsonl'))]
for m,th in [(a,int(b)) for a,b in (x.split('@') for x in sys.argv[1:])]:
    e=TextEmbedding(m, cache_dir='cache/models', threads=th)
    list(e.embed(texts[:16], batch_size=16))
    t=time.time(); list(e.embed(texts, batch_size=64)); a=time.time()-t
    t=time.time(); list(e.embed(wins, batch_size=8)); b=time.time()-t
    print(m, th, 'leaf/s %.1f'%(len(texts)/a), 'win/s %.1f'%(len(wins)/b), flush=True)
