# Mistakes

Recurring classes of bug in this repo, one entry per class. Each bug's own root cause is in its
fix commit (`git log --grep '^Root cause:'`). The author's agent tooling maintains this file (see `CLAUDE.md`). Correct an
entry's `Instead` line by hand when it is wrong; leave `Seen` alone. In `Seen`, `#N` is an issue of this
repository. W-GURU and W-BIG are document sets of the evaluation corpus (Workload in the [glossary](CONTEXT.md)).

Status: `candidate` (seen once), `recurring` (seen twice or more, mechanism pending), `encoded`
(a type, lint rule, helper, check or test now fails on it).

This file also records classes of test mistake: tests that were wrong, slow or bloated, not code. Their `Seen` lines cite the
issues whose test rounds hit them, or the test-suite audit of 2026-11-25 (a working file, not in the repository) where
reading found the class and no failure did. Where a rule of the author's test-writing guidelines caused the class, `Origin`
names it. Those guidelines are in the author's tooling and change there.

## real-data-in-gate: a merge-gate test reads the real corpus

Pattern:  a test proves a criterion stated about real data by building or reading the real corpus, so one test costs minutes to hours and gigabytes
Where:    tests/
Origin:   guideline (test-author invariant 7 arrived 2026-11-21, after most such tests)
Instead:  check the code on the smallest hand fixture that fails when it is wrong; a claim about the data is a data fact, held by the recorded run's artifacts, not by a test
Seen:     #16; #20; #29; #38; #61; #80; #81; #84
Status:   encoded (the corpus guard in tests/suite_checks.py fails a test that requests corpus_root without the realdata marker, at setup)

## cartesian-params: stacked parametrize tables multiply into same-path cases

Pattern:  stacked `@pytest.mark.parametrize` decorators or parametrized fixtures cross every value of every factor, so most cases walk a path a sibling case already walks
Where:    tests/
Origin:   guideline (implement-tests core.md rules 10 and 11: a parametrised table per edge-case section, with no partition rule)
Instead:  one case per equivalence partition plus its boundary values; add only the factor combinations the spec names, never a full cross
Seen:     audit 2026-11-25 (2048 of 3877 cases repeat a sibling's coverage path; 36 stacked crosses)
Status:   encoded (the case budget in tests/suite_checks.py fails collection of a test function over 16 cases unless a spec_combinations marker names the added combinations)

## heavy-setup: one-assertion tests re-run an expensive setup

Pattern:  a function-scoped fixture builds a corpus, a plan or a whole stage run, and each one-assertion test pays for it again
Where:    tests/ (first seen in the archived experiment tests, docs/experiments/experiment-tests.zip)
Origin:   guideline (one test function per matrix row; the author runs nothing and never sees the cost)
Instead:  module-scope or build_once the shared build, or build a hand plan small enough that its cost does not matter
Seen:     audit 2026-11-25 (53 files; the top 50 tests hold 73% of not-slow time)
Status:   encoded (the CPU limit in tests/suite_checks.py fails a setup or call phase, or a shared fixture's build, over 30 CPU seconds outside the realdata tier; the limit is off while a run measures coverage)

## shape-pin: a test pins a whole shape that a later ticket legitimately grows

Pattern:  full header equality, positional dataclass construction or a table count ("four tables") breaks when a later ticket adds a field, column or table
Where:    tests/ (first seen in the archived experiment tests, docs/experiments/experiment-tests.zip)
Origin:   guideline (implement-tests python-pytest.md: "Response bodies compared whole against a literal dict where the spec gives the shape")
Instead:  assert the named fields the ticket's spec items state; compare a whole shape only in the ticket that owns that contract's freeze
Seen:     #59; #63; #81; #82; #83; #84
Status:   recurring

## arrangement-misses-condition: the arrangement never reaches the case under test

Pattern:  the test steers a clock, cache key or hand corpus through the wrong seam, so the condition under test never happens and the assertion checks something else
Where:    tests/
Origin:   guideline (black-box authoring: the failing-change column is reasoned, never observed)
Instead:  see .claude/rules/tests.md
Seen:     #18; #38; #43; #58; #61; #63; #64; #66; #68; #69; #72; #79; #80; #81; #83; #86; #169
Status:   encoded: path-scoped rule .claude/rules/tests.md (rung 6; reaching the condition needs judgement no lint can make)

## wall-clock-bound: a test asserts a real-time limit

Pattern:  a test fails when real elapsed time passes a bound, so it fails under load and misses the regression it was written for
Where:    tests/
Origin:   implementation
Instead:  observe a deterministic count through a seam (passes written, calls made), as #87's D2 ruling did; leave elapsed time to the recorded run
Seen:     #38; #79; #87
Status:   recurring

## live-git-state: a test reads the real HEAD or working tree

Pattern:  a test calls current_commit() or git directly, so its result depends on its checkout and flips on a dirty or rebased tree
Where:    tests/
Origin:   implementation
Instead:  run against a toy repo built from a template, or pass the commit in through the seam
Seen:     #79; #82; #83; #85
Status:   recurring (no clean hook point for a mechanism; see the debloat ledger, Q11)

## constant-echo: a test asserts a constant equals its own literal

Pattern:  a test asserts that BUDGETS, NODE_CAP, LINE or a seed equals the value the spec states. It fails only when someone edits both, and proves no behaviour
Where:    tests/ (first seen in the archived experiment tests, docs/experiments/experiment-tests.zip)
Origin:   guideline (test-author invariant 1, "A bound in the spec is a literal in the test", read as asserting the constant itself)
Instead:  observe the bound through behaviour: the input at the bound passes and one over it stops
Seen:     audit 2026-11-25 (27 files)
Status:   recurring

## import-frozen-env: a test sets an environment variable a library read at import

Pattern:  a guard takes a library offline (or reconfigures it) by setting an environment variable, but the library froze that variable into a module constant at first import, so the setting changes nothing
Where:    tests/, experiments/
Origin:   implementation (huggingface_hub reads HF_HUB_OFFLINE once, at import; p2's preflight already patched the constant, the p1 guards did not)
Instead:  set the variable and patch the frozen constant together, through one helper (tests/hub_offline.py for Hugging Face)
Seen:     #95
Status:   candidate

## stripe-scale-start-work: start-path work sized on small documents runs unbounded on the largest specs

Pattern:  work on a recorded run's start path (a preflight estimate, a worst-case pick search) runs outside the preflight's step bounds and the stall rule and prints nothing, so a cost that only shows on W-BIG's stripe (large, densely shared, cyclic components) looks like a hang. The costly step differs per sighting (#80 slow finite renders, #109 an exponential walk). The shared cause is the unbounded, silent placement
Where:    experiments/phase_2/P2-assembly/src/p2_assembly/, experiments/phase_3/P3-agent/src/p3_agent/ (recorded_run, worst_case)
Origin:   implementation (P2: the stage 2a estimator outside run_bounded; P3: a longest-simple-path $ref search copied from a helper that had only run on W-GURU)
Instead:  size start-path work against stripe before a paid run; keep graph walks to one visit per node; run anything before the first paid call under a step bound with progress (the mechanism is #110)
Seen:     #80 2026-11-22; #109 2026-11-29
Status:   recurring (mechanism pending: #110 bounds the start-path pick search under the stall rule with progress)

## unreachable-gold-request: the grader's gold cannot be met by a request a correct model would write

Pattern:  a task's gold, or the grader's reading of it, accepts only a request no correct answer takes: a gold path that carries a query string the model sends as a query parameter, or a type check that passes an invented value and fails an honest placeholder for an identifier the task never gives; the self-check passes because it builds its request from the gold itself
Where:    experiments/phase_0/P0-llm-screen/harness/ (grade, selftest), experiments/phase_3/P3-agent/src/p3_agent/ (task_sets, plan_grading)
Origin:   implementation (phase 0's single-operation tasks gave every value; P3's multi-operation plans need identifiers earlier requests return, and P3's task draw took in Flickr's query-string paths)
Instead:  before a paid run, grade a hand-written plausible request per gold operation (bare path and query, placeholders for identifiers the task does not give), not only the selftest's request built from the gold; a gold no plausible request meets is a task-set defect
Seen:     P3 by-eye check 2026-11-30 (5 Flickr tasks, 56 rows, 0 successes; 72 placeholder failures)
Status:   candidate

## whole-stderr-count: a test counts or equates a child process's whole stderr

Pattern:  a subprocess test asserts the number of stderr lines, or the whole stderr, as the program's own output, but a dependency also writes there (onnxruntime logs a device warning at import on hosts whose GPU is not on PCI), so the test fails only on a host unlike the author's
Where:    tests/integrations/, tests/codegen/, tests/retriever/ (subprocess tests of the MCP server and the CLIs)
Origin:   implementation
Instead:  assert on the program's line with `in`, or subtract what a bare import of the same module writes in the same environment (tests/integrations/test_mcp_start.py, import_lines)
Seen:     #206 2026-12-15
Status:   candidate
