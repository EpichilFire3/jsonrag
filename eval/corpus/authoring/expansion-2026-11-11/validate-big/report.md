# Validation of the W-BIG query sets (ticket #12)

Scope: 300 Claude-authored queries in `author-big-stripe/`, `author-big-github/`, `author-big-k8s/`
(100 each). Procedure: `../VALIDATION.md`. Nothing in the author directories or tracked files was changed.

## Model and spend

- Model: `mistralai/mistral-small-2603` (Mistral Small, Mistral family), confirmed via GET /api/v1/models.
  Price per M tokens: prompt 0.15, completion 0.60, cache read 0.015. Served by the Mistral provider
  for all 300 calls. temperature 0, reasoning disabled, provider `{"data_collection": "deny", "sort": "price"}`.
- Operation list sent as a stable system-message prefix, query as the user message, so the provider's
  prompt cache hit on 293 of 300 calls (prompts: stripe 15.5k, github 40.2k, k8s 48.7k tokens).
- Dry run of 10 queries cost USD 0.0264 and projected about USD 0.37 for 300; under the 1.20 stop line.
- Actual: USD 0.2264 summed from `costs.tsv` (usage.cost). Balance 7.958518 before, 7.685030 after
  (delta 0.2735; the extra ~0.047 is outside this agent's logged calls, most likely other agents sharing
  the key or usage-reporting lag). Cap was USD 1.50.

## Near-duplicates (bge-small-en-v1.5, cosine >= 0.80, within each spec)

38 pairs: k8s 20, github 16, stripe 2. No existing W-BIG annotations to compare against. 36 pairs have
different gold operations, 1 is the same path with a different method (github-018 GET / 089 PUT agents
variable repositories), 1 shares a gold op (github-015 / 095, both include GET /user/teams). The cause
is template phrasing reused across sibling resources ("replace the whole list of projects ...",
"Watch one X by name ...", "What does shardSelector do ...", "overwrite the reported progress of ...").
Top pairs: k8s-036/056 (0.915, both PATCH through the API-server proxy), k8s-052/095 (0.904, single-object
watch), k8s-047/052 (0.878). `neardup.jsonl` lists every pair with a proposed rewrite; 25 distinct ids
cover all pairs (all Claude-authored, so rewrite rather than drop).

## Answerability

Flag = no gold operation (or listed equivalent) in the model's 5; for two-op, either gold missing.
Picks that fill a template with a concrete value or add case/operationId noise were mapped back to the
listed template (`scripts/rescore.py`, at most one filled slot): this cleared stripe-066
(`/v1/country_specs/JP`) and github-052 (upper-cased path). Strict flags 91, after resolution 89.
14 queries passed only through a listed equivalent, not the gold itself (stripe 008, 030, 031, 100;
github 095; k8s 013, 014, 017, 026, 051, 057, 069, 078, 081), so the equivalence sets matter for scoring.

| Cut | Flagged |
|---|---|
| stripe | 28/100 (28%) |
| github | 30/100 (30%) |
| k8s | 31/100 (31%) |
| llm style | 12/150 (8%) |
| human style | 77/150 (51%) |
| op | 59/210 (28%) |
| field | 19/60 (32%) |
| two-op | 11/30 (37%) |
| author claude | 89/300 (30%) |

The human-style rate is high by design: those queries avoid the spec's vocabulary, and the model mostly
falls back to a lexically close but wrong resource (ConfigMaps for Leases, Pods for CompositePodGroups,
products for entitlement features). Many llm-style misses are hallucinated paths not in the list.

## Dispositions (89 flagged)

- keep 84: the gold is the best answer and the model missed it.
- rewrite 5 (gold kept): stripe-095 (text pointed at retrieving a finished report run, gold is create),
  github-001 ("only selected actions" pointed at the selected-actions sub-resource), github-089
  ("setting value" let Copilot cloud-agent enablement compete), github-097 (a Dependabot secret key also
  fits; name the private-registry setup), k8s-003 (PodGroup fits "workers that start together"; point at
  the job-level Workload).
- add-equiv 0, drop 0.

Flagged author notes, checked: github-010/031 (Classroom, now 410) were answered (not flagged), so no
drop proposed, though the notes' concern stands; github-092 (closing-down notice) flagged, kept;
k8s-046/099 and the thin name-parameter fields (008, 030, 050, 061) mostly passed, 008 and 030 kept;
stripe 037/049 (empty-description path parameters) flagged, kept; stripe 006/011/038/057 equivalence
calls were not exercised by a flag.

## Files

`answerability.jsonl` (picks, raw picks, flagged, flagged_strict), `dispositions.jsonl`, `neardup.jsonl`,
`costs.tsv`, `balance.json`, `ops/` (the operation lists sent), `scripts/` (oplist, answer, rescore,
show_flags, dispositions, neardup, neardup_propose), `run.log`.
