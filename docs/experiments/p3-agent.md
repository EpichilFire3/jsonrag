# P3-agent: does an agent with tools beat a context handed over once?

Phase 3, November to December 2026. Record: [`experiments/phase_3/P3-agent/`](../../experiments/phase_3/P3-agent/) (the
verdict is `results/VERDICT.md`; the frozen task sets are `task_sets.json`; two later follow-ups sit in
`results_hybrid_converge/` and `results_reruns/`).

W-GURU, W-BIG, W-REST and W-SOC are document sets of the evaluation corpus (70 public API descriptions; Stripe, GitHub and Kubernetes; Spotify and TMDB; 275 small service descriptions), defined under Workload in the [glossary](../CONTEXT.md).

## Question

Two ways to give a model an API description it cannot read whole: retrieve once and put the result in the prompt, or give
the model tools to search, fetch and expand parts of the document itself. Which one completes more tasks, with which
retrieval and which list size? A task asks the model for a plan: the operations to call and the requests to make.

## Design

The agents ran in the experiment's own tool-call loop (not LangChain), with a limit of 15 tool calls per task (8 in the
analysis). Cells: implicit (a retrieved context in the prompt, no tools), retriever-tool, hybrid (context and tools),
card+tools (a short document card and tools), explicit (tools only), explicit-pointers and whole-spec (the whole document in
the prompt, for specifications under 30,000 tokens). The retrieval core was the multi-view dense cell on
text-embedding-3-large vectors ([P1-embed-followup](p1-embed-followup.md)); lists were rendered as P2 chose
([P2-assembly](p2-assembly.md)). A screen of 150 tasks (75 on W-GURU, 75 on W-BIG) ran on DeepSeek V4.1 Flash and
gpt-oss-20b to eliminate cells. A converge stage of 200 tasks (100 and 100) ran the survivors on DeepSeek, Gemma 4 31B and
gpt-oss-20b. Tasks were drawn once and frozen before the run, and a grader reads success from the final reply.
Spend: USD 2.40 in the cost log against a USD 8.50 cap. The Gemma calls were billed to a separate key outside that log, for
USD 0.67. The hybrid follow-up added USD 0.39 logged and USD 0.66 on that key.

## Result

Read strictly, by the pre-registered rule, screen success pooled over both models was implicit 53.3 percent,
retriever-tool 48.7, hybrid 48.3, card+tools 31.7, explicit 26.0. Explicit is 31.3 points below implicit on DeepSeek and
23.3 on gpt-oss-20b. Tools alone did worse than injecting the context. Whole-spec tied implicit on DeepSeek (+0.0, 62
tasks) and was unresolved on gpt-oss-20b (-9.7, [-22.6, +3.2]). On the converge stage the default stayed implicit,
retriever-tool was out on W-GURU (Gemma -14.0 points [-23.0, -5.0]), the W-BIG veto was not triggered, and list
budgets of 8k were chosen for both size classes.

The reading of the final reply decides the winner. A repair parser (JSON taken from the text around it, an open
bracket closed, a bare placeholder quoted) and two grader fixes were written down after the run's results were seen. Of
4,672 rows, 2,480 failed the strict reading. 359 pass once their JSON is repaired and 230 more once the grader is
fixed. The converge tasks give success at limit 8, read strictly and then repaired. Hybrid's rows come from a follow-up run
on the same tasks. On DeepSeek, Gemma and gpt-oss-20b, hybrid moves from 42.0, 55.0 and 40.5 percent to 73.0, 62.0 and
59.0, while implicit moves from 59.0, 59.0 and 42.5 to 66.0, 65.0 and 55.0. The verdict: implicit for a deployment that
reads the reply strictly, hybrid for one that repairs it. Cells that need no tool loop write clean JSON, and tool-calling
cells mostly do not. There is no W-REST confirmation, because only 2
W-REST queries were eligible as agent tasks.

## What it changed

The pre-registered rule chose implicit. The Gate 2 ruling set the default agent preset to hybrid (`preset="hybrid"` in
`tools.py`: the Context plus the measured tools), not the pre-registered verdict. The ruling is the dual verdict recorded
on 2026-11-30: implicit for a deployment that reads the reply strictly, hybrid for one that repairs it. P3 also gave the
measured tools their specifications in the product and supplied the repair parser, `jsonrag.repair.read_reply`, a copy of the
experiment's reader. The layout P3 measured, for the LangChain integration to carry, is the Context placed before the task
in the user message and a limit on tool calls (15 per task in the experiment, 8 in its analysis). The reply is read with the
repair parser only when the caller names a reply key. With none, nothing is read. A quoted P3 score carries its limits: it
measured OpenAPI descriptions, in P3's own loop, with a different wording of the hint.
