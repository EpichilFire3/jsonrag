# Decision: P1-embed-followup (Gate 2, 2026-11-27)

Chose: #51 (a) operation.multi-view.none.dense.off takes the lead, as the pre-registered rule says. #52 (a) openai/text-embedding-3-large
(OpenRouter, data_collection "deny") is P3's embedding model.
Why: took the recommendation. The user: "take the results and write them in the required places" (transcript
~/.claude/projects/-home-sahil-projects-jsonrag/70a55b55-f44a-4eb9-ab2f-800a38cf84e0.jsonl, line 763).
Carried into P3-agent's card:
  - Retrieval core: operation.multi-view.none.dense.off on 3-large vectors; one model for every specification, no size routing.
  - A drift check at the start of each run: re-embed a small sample of cached 3-large texts and compare, because the cache key carries
    the name "openrouter-api", not an immutable revision.
  - Limit to state: cell 7 scores about 8.6 points below the old lead on W-SOC (0.691 against 0.777 under bge-small), and bm25-default
    alone scores 0.831 there. Not decided here; multi-view.none.hybrid is the unmeasured candidate if W-SOC matters later.
  - Whether the product ships an API embedding model by default is a product decision for the promotion brainstorm; bge-small stays
    the offline fallback.
Rejected:
  - #51 (b) keep operation.terse.long.hybrid.off: overrides a rule fixed before the run, on a workload (W-SOC) the rule does not read.
  - #51 (c) a multi-view.none.hybrid follow-up card now: not needed for P3, whose tasks are W-GURU and W-BIG.
  - #52 nomic-embed-text-v1.5: -1.3 points against bge-small on W-BIG pooled, ahead on 1 of 3 specifications; dominated by bge-small
    on the lead cell.
  - #52 bge-small stays: 16.2 points below 3-large on W-BIG pooled (interval [+11.5, +21.0]).

Edit: `json-rag -> jsonrag for consistency`
