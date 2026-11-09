# Decision: P0-llm-frontier (Gate 2, 2026-11-09)

Chose: agree. Phases 2 and 3 run on the carried pair (DeepSeek V4.1 Flash + Gemma 4 31B); Claude
Sonnet 5 re-checks only the final configuration.
Why: took the recommendation. C1 has the carried pair's sign (+5.0 against +5.0 and +10.0). The C2
gap is one task of 40 (-2.5, p = 1.0, under the 3-point margin): the compact-render reply to
guru-27-04 sent NextToken "", which fails the schema pattern, while that task's other renders were
valid. The A/A floor of 0 sits at the 100 percent ceiling with default sampling, so it understates
noise, and the card's "neither" outcome is read as agreement.
Rejected:
  - Adding Sonnet 5 to phases 2 and 3. No demonstrated divergence; about USD 1.1 per 200 calls.
  - A follow-up C2 screen off the ceiling. A one-task, sub-margin gap does not justify USD 2-3.
Notes:
  - Cost USD 1.116 against a USD 0.80 estimate: Claude's tokenizer counts about 1.58x o200k_base on
    this content. Later frontier estimates scale by that ratio.
  - First attempt (claude-sonnet-5.5) was rejected at no cost: reasoning is mandatory for it.
