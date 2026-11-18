# Decision: P0-llm-screen (Gate 2, 2026-11-09)

Chose: DeepSeek V4.1 Flash (control) + Gemma 4 31B (medium).
Why: the user read "bucket" as size class. The rule's literal output (control + Kimi, C1 spread
7.5 points) rests on a non-significant difference (Kimi vs control p = 0.25) at a 90-97.5 percent
ceiling; C1's sign agrees for every model and C2 is flat. Gemma is the second-most divergent arm
(5.0 points), a different size class from DeepSeek, and about a third of Kimi's price per call.
Rejected:
  - Kimi K2.6. Largest C1 divergence but not significant, and 9.6x the control's price per call.
  - gpt-oss-20b (Groq). Partial (31 of 40 tasks, stopped by Groq's 200,000 tokens per day), 71-77
    percent valid with mostly prose failures; the free tier cannot carry a phase 2 or 3 load.
Follow-ups:
  - Frontier arm approved: anthropic/claude-sonnet-5.5, one pass of the same 200 calls on this
    harness, no replay, cap USD 1.50 (card P0-llm-frontier).
  - P2-assembly must settle "compact": this run used lossless unquoted JSON, not TSCG.
  - Paid traffic went to quantised hosts (fp4/int4) under sort=price; later cards should consider a
    quantization floor.

Note, later on 2026-11-09: OpenRouter makes reasoning mandatory for claude-sonnet-5.5, so the
frontier card moved to anthropic/claude-sonnet-5 with reasoning off (see ../P0-llm-frontier).

## Addendum 1 (user decision, 2026-11-17): keep all three models

Card addendum 1 completed the small arm (gpt-oss-20b on Groq, 40 of 40 tasks, zero OpenRouter
spend); see verdict.md, Addendum 1. The addendum rule's outcome is a swap: small diverges from the
control by 7.5 points against medium's 5.0, so the rule carries the control plus small in place of
the control plus medium. The margin is one task, and neither small-minus-control difference is
significant (p 0.52 and 0.25).

Chose (2026-11-17): carry all three models into phases 2 and 3: DeepSeek V4.1 Flash (control),
Gemma 4 31B (medium) and gpt-oss-20b (small). The 2026-11-09 decision stands and the small arm is
added to it.
Why: the swap rests on a one-task margin, so the user keeps all three rather than dropping Gemma.
