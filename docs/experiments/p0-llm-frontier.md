# P0-llm-frontier: does a frontier model agree with the carried open models?

Phase 0, November 2026. Record: [`experiments/phase_0/P0-llm-frontier/`](../../experiments/phase_0/P0-llm-frontier/)
(verdict in `verdict.md`, decision in `DECISION.md`; `PROVENANCE.md` lists a sha256 for each of the other 24 files, not
for `DECISION.md`).

W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions), defined under Workload in the [glossary](../CONTEXT.md).

## Question

[P0-llm-screen](p0-llm-screen.md) carried open models into the later phases. Would Claude Sonnet 5, a frontier model,
respond to the same two assembly choices the same way, or would the later phases need to run on it too?

## Design

One pass of the same 200 calls on the same harness as the screen: 40 W-GURU tasks under five renders, reasoning off,
default sampling. The first attempt with Claude Sonnet 5.5 ended at no cost because OpenRouter makes its reasoning
mandatory; the card was revised to Sonnet 5 and approved again. The metrics and the rule are the screen's: C1 (the
record's "stub", the full inlining of every local reference, minus pointers) and C2 (compact minus pretty), against the carried DeepSeek and Gemma rows, with a 3-point margin.

## Result

| arm | validity: pointers / stub / pretty / compact | C1 | C2 |
|---|---|---|---|
| Claude Sonnet 5 | 95.0 / 100.0 / 97.5 / 95.0 | +5.0 [0.0, +12.5] | -2.5 [-7.5, 0.0] |
| DeepSeek (carried) | 90.0 / 95.0 / 97.5 / 97.5 | +5.0 | 0.0 |
| Gemma (carried) | 85.0 / 95.0 / 95.0 / 95.0 | +10.0 | 0.0 |

C1 has the carried models' sign. The C2 gap is one task of 40 (a compact-render reply that sent an empty `NextToken`,
which fails the schema pattern). The card's rule returned "neither" and the verdict is inconclusive; every difference
between the frontier model and a carried model has an interval that spans zero (p of 0.62 or more). The run cost USD 1.12
against a cap of USD 1.50 and an estimate of USD 0.80: Claude's tokenizer counts about 1.58 times as many tokens as
o200k_base on this content.

## What it changed

Gate 2 read "neither" as agreement. Phases 2 and 3 ran on the carried open models only, and Sonnet 5 was kept for a
re-check of the final configuration. Later budgets for Claude scale their estimates by the 1.58 ratio. It added no
product code.
