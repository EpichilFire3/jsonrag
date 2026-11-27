"""3-large through OpenRouter, exactly as experiments/phase_1/P1-retrieval/card.toml [recheck]: model openai/text-embedding-3-large,
revision name openrouter-api, input limit 8191, provider data_collection "deny", USD 1.3e-7 per token when a reply carries no cost.
Embeds only W-BIG texts (open data) of the card's cells that the cache lacks, through P1's own Embeddings/ClientFactory/CostLog, with the
card's hard cap of USD 3.00 for the whole card (costs.tsv in the subrepo; a log already there continues, its total counts).
  openrouter_embed.py project   count the uncached tokens and project the cost; no request is made (the credit endpoint is not called)
  openrouter_embed.py run       the dry-run projection must be within the cap, then embed"""
import sys
import time

import tiktoken

from common import *  # noqa: F403
from jsonrag.remote import ProviderPreferences
from jsonrag_eval.clients import ClientFactory
from jsonrag_eval.spend import CostLog
from p1_retrieval.indexes import Embeddings

CAP = 3.00
PRICE = 1.3e-7
enc = tiktoken.get_encoding("cl100k_base")
mode = sys.argv[1]
key = read_key("OPENROUTER_API_KEY")  # noqa: F405
log = CostLog(SUB / "costs.tsv", CAP)  # noqa: F405


def clip(text: str) -> str:
    limit = LARGE[2]  # noqa: F405
    ids = enc.encode(text, disallowed_special=())
    clipped, cut = text, limit
    while len(enc.encode(clipped, disallowed_special=())) > limit:
        clipped, cut = enc.decode(ids[:cut]), max(cut - 8, 0)
    return clipped


factory = ClientFactory("w-big", log)
embedder = factory.embedder(
    provider="openrouter", api_key=key, model=LARGE[0], revision=LARGE[1], input_limit=LARGE[2],  # noqa: F405
    prefixes={"document": "", "query": ""}, token_counter=lambda t: len(enc.encode(t, disallowed_special=())),
    routing=ProviderPreferences.model_validate({"data_collection": "deny"}), base_url=None, price_per_token=PRICE, backoff=15.0)
vectors = Embeddings(embedder, cache(), clip=clip)  # noqa: F405
corpus = Corpus("w-big")  # noqa: F405
texts = [t for b in DENSE_BUILDS for t in corpus.doc_texts(b)]  # noqa: F405
queries = [q.text for q in corpus.queries]
tokens = vectors.count_uncached(texts, "document") + vectors.count_uncached(queries, "query")
projected = tokens * PRICE
print(f"uncached tokens {tokens}, projected cost USD {projected:.4f} at USD {PRICE}/token, logged so far USD {log.total:.4f}, cap USD {CAP}", flush=True)
if mode == "project":
    sys.exit(0)
if log.total + projected >= CAP:
    sys.exit(f"projection over the cap: stop before the first request")
t0 = time.time()
before = factory.credit(key)
vectors.fill(texts, "document")
vectors.fill(queries, "query")
after = factory.credit(key)
print(f"embedded; sent tokens {vectors.sent_tokens}; logged USD {log.total:.6f}; credit before {before:.4f} after {after:.4f}; {time.time() - t0:.0f}s", flush=True)
