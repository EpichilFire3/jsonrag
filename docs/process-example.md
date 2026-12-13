# One piece of work, from audit to merge: the test-suite cleanup

The README says that agents write the code inside a process that checks their output. This page follows one job through it,
shrinking the test suite without losing what it guards: epic [#91](https://github.com/EpichilFire3/jsonrag/issues/91),
with three tickets (#92 to #94) and a follow-up (#95). The figures come from those issues and the repository.

## What was measured

On 2026-11-25 an audit ran the suite with per-test coverage. The suite held about 5,200 cases. The wide run, the
merge gate, took about 11 minutes, and the tests on the real corpus about 64 minutes. Of 3,877 cases that carried
coverage data, 2,048 walked a code path that a sibling case already walked. The 50 slowest tests held 73 percent of the wide run's time.
The audit traced six causes to the rules the test-writing agents followed: tests are only ever added, never merged; every edge
case gets its own table; the author never sees what a test costs; whole shapes are pinned; constants are asserted by echo;
and nothing retires the tests of a finished experiment.

## The options and why each lost

The brainstorm recorded each choice with the options it dropped. These six show the pattern.

| decision | dropped option | why it lost |
|---|---|---|
| real data | delete it all | the real YAML files reached lines that no hand-built input did |
| real data | a capped smoke tier run on every merge | the owner wanted real data only on request |
| same-path cases | one case per coverage path, mechanically | it would drop boundary cases that tell `<` from `<=` |
| crossed tables | generated pairwise tables | a new dependency, and it guesses at interactions the spec names |
| guard rails | notes for the agents only | they reach one agent, and prose does not change what a test-writing agent does |
| suite time | enforced time limits | the machine is often busy, so an enforced limit fails for the wrong reason |

The earlier attempt, ticket #78, printed durations and marked slow tests. The slow tier grew anyway, so the new plan put
mechanisms in the test configuration, not in a report.

## The plan

A specification fixed what counts as done: every line the baseline suite executed is still executed, except lines the
survivor table names. That table has one row for every removed, merged or moved test, with its surviving test or the reason none
is needed. The tickets ran in order. The first replaced the slow tier with two tiers that run only on request: tests on
the real corpus (the [real-data tier](CONTEXT.md)) and the finished phase 1 experiment's tests. The second trimmed tables to
one case per [equivalence partition](CONTEXT.md) plus its boundaries, merged duplicate files, and deleted tests that assert a
[data fact](CONTEXT.md). The third added three checks and a final measurement.

## The checks that came out of it

- `real-data-in-gate`: a test that requests the real corpus without the `realdata` marker fails at setup.
- `cartesian-params`: a test function over 16 cases fails at collection, unless a marker names the spec item behind each added
  combination.
- `heavy-setup`: a setup or call phase over the CPU limit fails, children counted. A shared fixture's build counts against every
  test that requests it.

[`docs/MISTAKES.md`](MISTAKES.md) records the three as encoded, each naming its check. Four of the other five recurring
mistakes of that file stay recurring, because no check can see them. The fifth, start-path work that runs unbounded on the
largest specs, awaits a mechanism in [#110](https://github.com/EpichilFire3/jsonrag/issues/110).

## What review caught

Each ticket was reviewed on its specification and its code before it merged, and the merge waited on every open finding.

- The first ticket removed a conditional slow mark that an older specification required. The reviewer called it a divergence,
  and the merge waited for a ruling.
- The second merged two test files and dropped three document classes the deleted file had covered: empty containers, null and
  false values, and a Swagger 2.0 root. The pairing was corrected.
- The third's case budget skipped tests marked `realdata`, so a 350-case test passed without a marker. That became a recorded
  exception, one case per corpus document. A shared build's CPU cost also depended on which parallel worker built it. The cost
  is now recorded beside the build.
- The final measurement found 60 baseline lines no longer executed. A fix round restored 23 with 13 small hand-built tests.
  37 stay lost and are listed: 28 in a finished experiment's code and one cache helper, 8 reached only by data-fact tests, and 1 driver line. The
  line set held 6,813 of 6,850 baseline lines, 99.5 percent.

## The result

Collected cases fell from about 5,200 to 3,720, of which 371 are the real-data tier, run on request. The wide run
took 171.61 s at the final head. The full suite with coverage on took at most about 515 s, against advisory limits of 8 and 10
minutes. No application code was deleted.

## What has changed since

- The coverage run tripped the new 10-second CPU limit, because tracing multiplies CPU time. It gave 62 errors and one failure,
  and those tests did not run until a second pass. Ticket #95, the next day, raised the limit to 30 s and switched it off while a
  run measures coverage. The wide run, the merge gate, never runs under coverage, so the limit still guards every merge.
- On 2026-12-04 the tests of the three finished retrieval experiments (174 files) left the test tree for an
  [archive](experiments/README.md), which ended the phase 1 tier.
- On 2026-12-14 the wide run held 4,550 tests, with 810 more in the real-data tier; the product has gained formats since the
  cleanup. It took about two minutes (131.5 s), the parallel runner capped at two worker processes in `pyproject.toml`.
