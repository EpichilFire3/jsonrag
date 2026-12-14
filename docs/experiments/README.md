# The experiments

The design choices were tested in recorded experiments. Each record sits in its own directory under `experiments/` exactly as
it ran, and its recorded answers are never edited. The final comparison's record leaves out and replaces some rows, which its
`PROVENANCE.md` lists, and its verdict was corrected after it was first recorded; git shows each correction.
The `PROVENANCE.md` of the three phase 0 records and of P1-embed-followup carries a sha256 list of the files it names, and
each page says which files. Each page here says what the experiment asked, how it ran, what it found and what it changed in the
product, and links to the record. The [glossary](../CONTEXT.md) defines the terms the pages use: phase, Gate 2 and the document
sets W-GURU, W-BIG, W-REST and W-SOC (see Workload).

Core-defaults has no record directory. Its experiments ran in unpublished working notes, and its page is the record.

The harnesses of the phase 0 and phase 1 experiments are records. They hold the author's machine paths and are not runnable
elsewhere as they are.

| experiment | question in one line |
|---|---|
| [P0-embed-screen](p0-embed-screen.md) | Does the embedding model change which chunk unit wins? |
| [P0-llm-screen](p0-llm-screen.md) | Do language models of different capability respond to assembly choices the same way? |
| [P0-llm-frontier](p0-llm-frontier.md) | Does a frontier model agree with the carried open models? |
| [P1-retrieval](p1-retrieval.md) | Which unit, text, retriever and filter retrieve best from an API description? |
| [P1-embed-followup](p1-embed-followup.md) | Does the P1 lead survive a second embedding model, and should large specifications use another? |
| [P2-assembly](p2-assembly.md) | How should retrieved units be rendered into a prompt: reference handling and serialisation? |
| [P3-agent](p3-agent.md) | Does an agent with tools beat a context handed over once? |
| [Final-comparison](final-comparison.md) | Does jsonrag beat a standard text-splitting pipeline tuned the same way? |
| [Core-defaults](core-defaults.md) | Which embedding model and which hybrid weight should the product use by default? Four experiments with no record directory. |

Results that went against expectation are collected in [`../FINDINGS.md`](../FINDINGS.md).

## The archived tests

The tests of the three finished retrieval experiments (P1-retrieval, P2-assembly, P3-agent: 174 files, 34,622 lines) were
removed from the test tree, so that the suite covers the product and its evaluation package. [`experiment-tests.zip`](experiment-tests.zip)
keeps them whole, with their paths from the repository root (`tests/p1_retrieval/`,
`tests/p2_assembly/` and `tests/p3_agent/`), as they stood at commit `63c4d901d53d880708969d27ad111cb4c8675295`. Git
history holds them too.

To run them, work from a checkout that holds the zip (this repository at the commit that added it, or later). Unpack the
archive into a separate git worktree of that commit, where the three directories are absent, run the tests there and delete
the worktree. The unpacked directories then never join a run of the suite:

```
git worktree add --detach ../jsonrag-archived-tests HEAD
unzip docs/experiments/experiment-tests.zip -d ../jsonrag-archived-tests
cd ../jsonrag-archived-tests
uv run --frozen pytest tests/p1_retrieval tests/p2_assembly tests/p3_agent
cd - && git worktree remove --force ../jsonrag-archived-tests
```

The tests use the shared fixtures of `tests/conftest.py` as the worktree has them and import the experiment packages
(`p1-retrieval`, `p2-assembly`, `p3-agent`), which stay in the workspace. A later commit may have changed either. If
the tests fail for that reason, use the commit they were archived at. It still tracks the three directories, so
`git worktree add --detach ../jsonrag-archived-tests 63c4d901d53d880708969d27ad111cb4c8675295` and the `uv run` line
above are enough there, with no unzip.
