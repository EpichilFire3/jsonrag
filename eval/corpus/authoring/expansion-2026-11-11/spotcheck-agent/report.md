# Spot-check of the expanded query set (ticket #12)

Agent review by Claude, not human validation. Read-only: no LLM or network calls. Sample: sample.json
(seed 20261111): 25 original, 20 new Claude, 20 new Qwen3, 35 W-BIG.

| group | pass | n | rate | 95% Wilson |
|---|---|---|---|---|
| all | 94 | 100 | 94.0% | 87.5-97.2% |
| W-GURU original | 25 | 25 | 100% | 86.7-100% |
| W-GURU new, Claude | 20 | 20 | 100% | 83.9-100% |
| W-GURU new, Qwen | 14 | 20 | 70.0% | 48.1-85.5% |
| W-BIG | 35 | 35 | 100% | 90.1-100% |

Failures (all Qwen3, dropped): guru-76-09, guru-41-13, guru-75-01, guru-70-20 (unnatural);
guru-43-11, guru-42-15 (ambiguous). A follow-up screen of the other Qwen3 queries dropped five more
fragments: guru-36-12, guru-44-16, guru-63-11, guru-81-07, guru-89-06.
Leftovers: guru-63-03 kept as known ambiguous; 13 original near-duplicate pairs flagged and 8 kept, all
on documents with at most 10 operations (none affects P1). Details: verdicts.jsonl, leftovers.md.
