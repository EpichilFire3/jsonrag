# Validation procedure for the query set (ticket #12)

Applies to a named set of queries: an `author-*/` output directory, or the existing annotated queries.
Never change a query's gold_ops or gold_pointer. Never edit tracked files. Never commit.

## 1. Near-duplicates

- Embed every query in scope with BAAI/bge-small-en-v1.5, normalised, through fastembed or
  onnxruntime. `uv run --with fastembed` is fine; model downloads are allowed.
- Compare each query with every other query on the same document, including the existing annotated
  queries in eval/corpus/annotations/<workload>/queries.jsonl.
- Report every pair with cosine >= 0.80: ids, cosine, both texts. For each pair, propose which to
  rewrite, preferring the newer and the Claude-authored. Never rewrite a second-author (non-Claude)
  query: propose dropping it instead.

## 2. Answerability by a model of a third family

- Model: one instruct model of the Mistral family on OpenRouter. It must NOT be Claude, Qwen (the
  second author), DeepSeek, Gemma, Kimi or gpt-oss.
  - Confirm the id via GET /api/v1/models; record the id and price.
  - temperature 0; reasoning off.
  - Provider routing {"data_collection": "deny", "sort": "price"} on every request.
  - Keys: /home/sahil/.config/json-rag/keys.env, OPENROUTER_API_KEY. Never print or copy a key.
- Per query: give the model the query and the document's full operation list, one line per
  operation ("METHOD path | operationId | summary", summary trimmed to 120 characters). Ask for JSON
  only: {"ops": [[METHOD, path], ...]}, the up-to-5 operations that best answer the query, best
  first, and for a two-operation request all that are needed. Do NOT show the gold.
- Flag a query when no gold operation and no listed equivalent appears in the model's 5. For a
  two-op query, flag when either gold operation (with its equivalents) is missing.
- For each flagged query, read the query, its gold operation and the model's picks yourself, and
  propose one disposition, with a one-line reason:
  - keep: the gold is the best answer and the model missed it;
  - add-equiv: a model pick truly answers as well, under AUTHORING.md's rule; name it;
  - rewrite: Claude-authored only; the text points elsewhere or is ambiguous; give the new text, and
    keep the gold;
  - drop: a retired or unanswerable operation, or a second-author query that cannot be kept.
- Spend: read the credit balance (GET /api/v1/credits) before and after. Append each call's
  usage.cost to costs.tsv. Dry-run 10 queries first and project the total. Stop at your agent's cap.

## 3. Outputs (in your validation directory)

- `neardup.jsonl`, `answerability.jsonl` (id, model picks, flagged true/false),
  `dispositions.jsonl` (id, disposition, reason, new_text or equiv where relevant), `costs.tsv`,
  `balance.json`, `scripts/`, `report.md` (counts, flag rate by workload, style, kind and author,
  and the model id).
