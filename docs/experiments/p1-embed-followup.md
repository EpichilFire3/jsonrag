# P1-embed-followup: does the lead survive a second embedding model, and should large specifications use another?

Phase 1 follow-up, November 2026. Record:
[`experiments/phase_1/P1-embed-followup/`](../../experiments/phase_1/P1-embed-followup/) (the verdict is `verdict.md`,
the consolidated write-up `RECORD.md`, the decision `DECISION.md`; `PROVENANCE.md` lists a sha256 for 33 files: those
under `harness/` and `arms/` and the top-level files, not the per-query and log files under `results/`). It follows [P1-retrieval](p1-retrieval.md).

W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions), defined under Workload in the [glossary](../CONTEXT.md).

## Question

Two questions kept open at P1's Gate 2. First, under text-embedding-3-large the carried lead
`operation.terse.long.hybrid.off` lost to `operation.full.none.dense.off` by more than the 3-point margin on W-GURU: does
that hold under a second, independent embedding model, and so does the lead stand or pass to
`operation.multi-view.none.dense.off`? Second, on W-BIG (the Stripe, GitHub and Kubernetes descriptions) the
multi-view cell reaches recall@10 0.652 with bge-small and 0.813 with text-embedding-3-large: should the agent phase use a
different embedding model?

## Design

Seven fixed cells (not a cross), scored under bge-small (control), nomic-embed-text-v1.5 and text-embedding-3-large
(through OpenRouter with data collection denied), plus a naive arm of BM25 alone. Rules fixed before the run: the lead
passes to the multi-view cell when the best full-text cell beats it by more than 3 points under nomic on W-GURU or
W-REST; a candidate replaces bge-small when it beats it by more than 3 points on W-BIG pooled, beats it on at least 2 of
the 3 W-BIG specifications and loses no more than 3 points on the W-GURU decision set. Scoring is deterministic, so the
noise floor under rescoring is 0; sampling uncertainty is a paired bootstrap over queries. The control reproduced 30 of
30 earlier results exactly. Spend: USD 0.16 (text-embedding-3-large).

## Result

- Under nomic on W-GURU the best full-text cell beats the old lead by 4.4 points, so `operation.multi-view.none.dense.off`
  takes the lead.
- text-embedding-3-large is the only candidate that passes: +16.2 points over bge-small on W-BIG pooled
  (interval [+11.5, +21.0]), ahead on 3 of 3 specifications, and +6.1 on the W-GURU decision set. nomic fails (-1.3
  pooled, ahead on 1 of 3).
- Multi-view cell, recall@10 on W-GURU: bge-small 0.904, nomic 0.904, text-embedding-3-large 0.965.
- A limit stated with the result: on W-SOC the multi-view cell scores about 8.6 points below the old lead (0.691 against
  0.777), and BM25 alone scores 0.831 there, above every dense and hybrid cell. That workload was outside the decision.

## What it changed

The agent experiment ([P3-agent](p3-agent.md)) used the multi-view dense cell on text-embedding-3-large vectors for every
specification, with a drift check at the start of each run because the model has no immutable revision. The Gate 2
decision (2026-11-27) kept bge-small as the offline fallback and left the product's default embedder to a later
decision.
