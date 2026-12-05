# Phase 0: environment screens

Phase 0 of the plan in `docs/research/jsonrag/experiments.md` (sections 1-5 and the P0 cards) asks
whether the two environment factors, the embedding model and the LLM, change which design choices
win. A factor whose buckets rank the contrasting choices the same way is collapsed to one level for
the later phases; otherwise its two most divergent levels are carried.

Each directory below is the experiment exactly as it ran: the approved card, the harness, the arm
specifications, the run ledgers, the cost log, the analysis output and the verdict, copied byte for
byte from the experiment's own git repository at its final commit. `PROVENANCE.md` in each directory
gives that commit, the commits behind its `card` and `harness-lock` tags, the full commit log and a
sha256 for every file. Code was not ported or cleaned after the run, because a result is reproducible
only with the code that produced it.

| experiment | question | outcome | spend |
|---|---|---|---|
| P0-llm-screen | Do LLMs of different capability respond to the reference policy (C1) and serialisation (C2) the same way? | C1 positive for every model (+5.0 to +12.5 points), C2 flat for the large and medium models, which sat at 90-97.5 percent validity, but -7.5 for gpt-oss-20b (CI [-17.5, 0.0], signs conflict across models; validity 70.0 to 82.5 percent); spread not significant. Addendum 1 completed the gpt-oss-20b arm: the rule's outcome is a swap (7.5 against 5.0), and the user decided on 2026-11-17 to carry all three: DeepSeek V4.1 Flash, Gemma 4 31B and gpt-oss-20b (see `DECISION.md`). | USD 0.29 |
| P0-llm-frontier | Does a frontier model (Claude Sonnet 5) agree with the carried pair? | Card's rule gave "neither": C1 agrees (+5.0); C2 is -2.5 points, one task of 40. Decided as agreement: phases 2-3 keep the pair, Sonnet 5 re-checks the final configuration (see `DECISION.md`). | USD 1.12 |
| P0-embed-screen | Does the embedding model change which chunk unit wins? | Stable by recall@10: all four models (bge-small, nomic, jina-code, text-embedding-3-large) rank operation > window-512 > leaf on W-GURU and W-REST. Phase 1 carries bge-small-en-v1.5; text-embedding-3-large re-checks the final configuration (see `DECISION.md`). | USD 0.63 |

## Layout of one experiment

| path | what it is |
|---|---|
| `card.md` | the approved card, plus the credentials clause and the plan sections it relies on, verbatim |
| `harness/` | the measurement code; `harness/README.md` lists every command, one per stage |
| `arms/<arm>/arm.json` | one arm's model, endpoint and routing |
| `runs/` | per-call ledgers (task, render, grade, tokens, cost, provider); no response text |
| `results.tsv` | the run ledger: every gate, dry run and measurement row with its commit and harness tag |
| `costs.tsv` | every paid call's cost as reported by OpenRouter (`usage.cost`) |
| `analysis*.json`, `comparison.json` | the numbers the verdict quotes |
| `notes.md` | environment and rulings made during the run |
| `verdict.md` | status, results, noise floor, test, invalid-conclusions check, replay, caveats, cost |
| `DECISION.md` | the user's Gate 2 decision, where one has been made |

Left out on purpose: response caches and raw replies (`work/`), virtualenvs, model files, corpus
data, and anything holding Spotify, TMDB or Twitter API v2 text. None of these is needed to read a
result, and the restricted documents may not be redistributed (paper, Appendix B).

## Rerunning an experiment

1. Rebuild the corpus: `uv run eval/corpus/fetch.py`, then `build.py`, then `verify.py`.
2. Copy the experiment back to the layout it ran in, two levels below the repository root, because
   the harness finds the corpus at `../../eval/corpus` from its own directory:
   `mkdir -p .experiment && cp -r experiments/phase_0/<slug> .experiment/<slug>`.
   `.experiment/` is gitignored.
3. Edit the constants that name this machine: `KEYS` in `harness/common.py` (path of your keys
   file) and, for P0-llm-frontier, `SRC` in `harness/compare.py` (path of the P0-llm-screen copy
   from step 2). P0-embed-screen instead reads the main repo from the `MAIN_REPO` environment
   variable and the keys file from `KEYS` in `harness/kaggle.sh` and `harness/openrouter.sh`; its
   models, unit texts and vectors are rebuilt into the gitignored `cache/` (W-GURU on a Kaggle GPU,
   W-REST locally, never uploaded).
4. Provide the keys, as `NAME=value` lines in that file, mode 600: `OPENROUTER_API_KEY` (both LLM
   experiments), `GROQ_API_KEY` (P0-llm-screen's small arm), `KAGGLE_API_TOKEN` (P0-embed-screen).
   The harness reads a key into the one process that needs it and never prints or writes it.
5. Build the virtualenv and run the stages listed in `harness/README.md` (and
   `harness/README.frontier.md` for P0-llm-frontier), in order. Every paid run enforces the card's
   spend cap and logs each call to `costs.tsv`.

What a rerun will not reproduce exactly: hosted models change behind a stable id, OpenRouter's
`sort: price` may route to a different provider or quantisation (the original runs used fp4 and int4
hosts, recorded per call in `runs/`), Claude Sonnet 5 accepts no temperature and samples at its
default, and Groq's free tier stops gpt-oss-20b at 200,000 tokens a day. Compare a rerun with the
verdict through its noise floor and confidence intervals, not cell by cell.

## Data routing

The Spotify and TMDB specs (W-REST) and the W-PM Twitter API v2 collection go only to the local
machine, to Groq, or to OpenRouter with `provider.data_collection = "deny"`. The LLM experiments send
only W-GURU content (openly licensed). P0-embed-screen embeds W-REST locally and uploads only W-GURU
unit texts to Kaggle.

Edit: `json-rag -> jsonrag for consistency`
