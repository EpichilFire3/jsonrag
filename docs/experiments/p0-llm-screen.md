# P0-llm-screen: do models of different capability respond to assembly choices the same way?

Phase 0, November 2026. Record: [`experiments/phase_0/P0-llm-screen/`](../../experiments/phase_0/P0-llm-screen/)
(verdict in `verdict.md`, decision in `DECISION.md`; `PROVENANCE.md` lists a sha256 for each of the other 41 files, not
for `DECISION.md`).

W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions), defined under Workload in the [glossary](../CONTEXT.md).

## Question

How a retrieved operation is shown to a model could matter differently for different models. Two choices were tested. C1:
whether every local reference inside an operation is inlined in full (the record's "inline-stub"; a reference met again on
its own path becomes a `$circular` marker) or left as a bare pointer. C2: whether the operation is written as pretty JSON or
in a compact form. If models disagreed on either, later phases would need a design per model class.

## Design

Forty W-GURU tasks, each asking for a schema-valid request to one operation, were sent under five renders, named as in the
record: pointers minified; stub minified, pretty and compact, where "stub" is the full inlining; and the stub-minified
render sampled twice as a noise floor. There were four arms: DeepSeek V4.1 Flash (control), Kimi K2.6, Gemma 4 31B (medium)
and gpt-oss-20b (small, on Groq's free tier). The metric is validity, the share of tasks whose reply grades as a valid
request. C1 is stub (inlined) minus pointers and C2 is compact minus pretty, in percentage points, with paired bootstrap
intervals and a sign-flip test. The rule: a spread of more than 3 points between models makes the result unstable.

## Result

| arm | validity: pointers / stub / pretty / compact | C1 | C2 |
|---|---|---|---|
| DeepSeek (control) | 90.0 / 95.0 / 97.5 / 97.5 | +5.0 [0.0, +12.5] | 0.0 |
| Kimi | 82.5 / 95.0 / 90.0 / 92.5 | +12.5 [+2.5, +22.5] | +2.5 |
| Gemma | 85.0 / 95.0 / 95.0 / 95.0 | +10.0 [+2.5, +20.0] | 0.0 |
| gpt-oss-20b (31 of 40 tasks) | 71.0 / 77.4 / 77.4 / 71.0 | +6.5 [-9.7, +25.8] | -6.5 |

C1 is positive for every model, +5.0 to +12.5 points. Inlining beat bare pointers. C2 is flat for the large and medium
models. The C1 spread of 7.5 points exceeds the 3-point margin, so the rule calls the result unstable and picked
DeepSeek plus Kimi. That difference is not significant (p 0.25). Groq's limit of 200,000 tokens a day stopped
gpt-oss-20b at 31 tasks. Addendum 1 later completed that arm (40 of 40, no spend), and the rule then carries the control
plus gpt-oss-20b in place of Gemma, by one task. Cost: USD 0.29.

## What it changed

Gate 2 ruled on 2026-11-09 for DeepSeek and Gemma, and on 2026-11-17 for all three of DeepSeek V4.1 Flash, Gemma 4 31B
and gpt-oss-20b ("keep all 3"). Those three are the models phases 2 and 3 ran on. It added no product code. Its
finding that inlining beat pointers was tested again at scale in [P2-assembly](p2-assembly.md), and the open question it
left, compact JSON against lossless unquoted JSON, was settled there.
