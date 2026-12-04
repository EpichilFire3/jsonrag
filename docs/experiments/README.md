# The experiments

The work behind the design choices was run as recorded experiments. Each record lives in its own directory under
`experiments/` exactly as it ran, and is never edited: the files of phase 0 and of P1-embed-followup are pinned by the
sha256 lists in their `PROVENANCE.md`. The pages here say what each experiment asked, how it was run, what it found and
what it changed in the product, in a page's length, and link to the untouched record.

| experiment | question in one line |
|---|---|
| [P0-embed-screen](p0-embed-screen.md) | Does the embedding model change which chunk unit wins? |
| [P0-llm-screen](p0-llm-screen.md) | Do language models of different capability respond to assembly choices the same way? |
| [P0-llm-frontier](p0-llm-frontier.md) | Does a frontier model agree with the carried open models? |
| [P1-retrieval](p1-retrieval.md) | Which unit, text, retriever and filter retrieve best from an API description? |
| [P1-embed-followup](p1-embed-followup.md) | Does the P1 lead survive a second embedding model, and should large specifications use another? |
| [P2-assembly](p2-assembly.md) | How should retrieved units be rendered into a prompt: reference handling and serialisation? |
| [P3-agent](p3-agent.md) | Does an agent with tools beat a context handed over once? |

Results that went against expectation are collected in [`../FINDINGS.md`](../FINDINGS.md).

## The archived tests

The tests of the three finished retrieval experiments (P1-retrieval, P2-assembly, P3-agent: 174 files, 34,622 lines) were
removed from the test tree, so that the suite covers the product and its evaluation package. They are kept whole in
[`experiment-tests.zip`](experiment-tests.zip), with their paths from the repository root (`tests/p1_retrieval/`,
`tests/p2_assembly/` and `tests/p3_agent/`), as they stood at commit `63c4d901d53d880708969d27ad111cb4c8675295`. Git
history holds them too.

To run them, unpack the archive at the root of a checkout of that commit, then run the three directories:

```
unzip docs/experiments/experiment-tests.zip -d .
uv run pytest tests/p1_retrieval tests/p2_assembly tests/p3_agent
```

The tests use the shared fixtures of `tests/conftest.py` as that commit has them and import the experiment packages
(`p1-retrieval`, `p2-assembly`, `p3-agent`), which stay in the workspace; a later checkout may have changed either. Delete
the unpacked directories afterwards, or they join every later run of the suite.
