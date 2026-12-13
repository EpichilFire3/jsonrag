# P2-assembly: how should retrieved units be rendered into a prompt?

Phase 2, November 2026. Record: [`experiments/phase_2/P2-assembly/`](../../experiments/phase_2/P2-assembly/) (the
verdict and the Gate 2 ruling are in `results/VERDICT.md`; the committed plans and task files sit beside the
results).

W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions), defined under Workload in the [glossary](../CONTEXT.md).

## Question

Once units are retrieved, they have to be written into the prompt. A unit holds references (`$ref`) to other parts of the
document. Should a reference be inlined (the target written in place, a reference met again marked `$seen`, or `$circular` on a
cycle; "inline-stub" in the record), left as a bare pointer, expanded by a general-purpose library's full dereference
(the control), or inlined only as deep as a size budget allows? And in which notation should the unit be written: pretty JSON, minified JSON, JSON without
quotes, YAML, a TypeScript-like form or flat paths? The choice decides how many tokens a Context costs and whether the
model can still answer from it.

## Design

Stage 2a measured every combination of policy and notation with no model call: token counts at the 95th percentile,
how much of each unit's content survives, and which renders fail. Stage 2b then sent six cells to three models
(DeepSeek V4.1 Flash, Gemma 4 31B, gpt-oss-20b), anchored on inline-stub with minified JSON: 92 request-writing tasks
(model-written queries) and 150 factual tasks, scored for request validity and factual accuracy. Each cell was compared
with the anchor, paired by task, with Holm-corrected tests; the anchor was also sent twice to measure the noise floor.
The rule that picked a default was fixed before the run. Cost: USD 1.04.

## Result

- Bare pointers are clearly worse. Factual accuracy against the anchor: DeepSeek -24.0 points [-31.3, -17.3], Gemma
  -53.3 [-61.3, -45.3], gpt-oss-20b -26.0 [-33.3, -19.3]. Request validity: -10.9, -28.3 and -19.6.
- A 1,000-token budget loses factual accuracy as references nest deeper: -6.7, -20.7 and -11.3 points overall, and
  -18.0, -50.0 and -30.0 at reference depth 2 or more (DeepSeek, Gemma, gpt-oss-20b).
- Notation hardly matters for factual accuracy. Pretty, unquoted and YAML are equivalent or unresolved against minified,
  within 2.0 points for every model (the widest interval's lower end is -5.3). On request validity the differences are
  within 2.2 points except gpt-oss-20b's: pretty scored +7.6 points against minified [+1.1, +15.2], unresolved after Holm
  correction (p 0.26), and the default's widest interval reaches -7.6 (unquoted, gpt-oss-20b). Minified saves tokens
  against pretty (3,241 against 4,871 at p95), and unquoted is about 10 percent smaller than minified (2,918).
- Scale is a problem for inlining: on W-BIG the inline-stub render has a 95th-percentile size of 223,640 tokens
  (minified), against 1,044 for pointers and 3,853 for a 4,000-token budget.

## What it changed

The Gate 2 ruling (2026-11-24): the default is inline-stub with unquoted notation, no second configuration for
small models, a default budget of 4,000 tokens as a per-result size limit (its accuracy was not tested here), and
inline-stub with minified JSON kept as a comparison arm for the agent experiment. In the product, a Context writes its
primary units in unquoted notation with references inlined in full (a reference met again shown as a `$seen` or
`$circular` marker), and the Context can be capped by a token budget.
P2 had no tool loop, so a pointer was lost content; [P3-agent](p3-agent.md) shows what pointers do when the consumer can
follow them.
