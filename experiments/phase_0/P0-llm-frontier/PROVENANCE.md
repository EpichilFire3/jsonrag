# Provenance: P0-llm-frontier

This directory is a byte-identical copy of every file tracked in the experiment's own git
repository at its final commit, as it ran. Nothing was ported, reformatted or fixed after the run.
The original repository is kept on the machine that ran it, untracked, at `.experiment/P0-llm-frontier/`.

- Final commit: `015d1f2a37c0ee5324535ecb999309575bda254f`
- Tag `card`: `9584594c999635170052e07ae7804260f9052133`
- Tag `harness-lock`: `1e59d7b003e1655f7e65c03ab4727f53c4d59cfc`
- Tag `harness-lock-2`: `8f94284c20ff5b7e74e71298af5aa10ef22b0882`
- Main repo commit the run measured against: `9c3106a2ee1482eefb542685fd2fd45836006a8c`
- Copied into this repo on 2026-11-09 for issue #4.

The `card` tag marks the approved card; `harness-lock` (and any `harness-lock-<n>`) marks the
harness the measured runs used. An audit compares the files here with those tags.

Paths in this run's card and verdict point at `.experiment/P0-llm-screen/`, the untracked original. In this repo the same files are `../P0-llm-screen/`: the harness was copied from P0-llm-screen's `harness-lock` (`b83e8c8d`), and the carried DeepSeek and Gemma rows are `../P0-llm-screen/runs/control.tsv` and `runs/medium.tsv` at P0-llm-screen commit `3cc526c7`.

## Commit log (oldest first)

```
10655c2bbbc962cf8480600d18e97a4e2915a11a 2026-11-09T16:35:26+05:30 card
1e59d7b003e1655f7e65c03ab4727f53c4d59cfc 2026-11-09T16:39:53+05:30 harness
d386b2dfbb4a408b75c55bea7ef05e4b3863913c 2026-11-09T16:39:53+05:30 frontier
f60ff387cf2c59f468ca32cd798b47cd63f8371b 2026-11-09T16:41:38+05:30 verdict: card rejected (reasoning mandatory for claude-sonnet-5.5)
9584594c999635170052e07ae7804260f9052133 2026-11-09T16:43:27+05:30 card: revised 2026-11-09 (claude-sonnet-5, reasoning none; sonnet-5.5 makes reasoning mandatory), approved
8f94284c20ff5b7e74e71298af5aa10ef22b0882 2026-11-09T16:44:38+05:30 harness: amendment 1 (compare.py default model -> anthropic/claude-sonnet-5)
813ba5f8ec582cfdcfc708a8accd03a308ce2724 2026-11-09T16:44:38+05:30 frontier
bb7af7dc16ac2cff702fa31ef50b26475825f3dc 2026-11-09T16:55:46+05:30 measure: frontier (claude-sonnet-5) 40 tasks x 5 calls, comparison
164fa4f5bf6687b63901aaa7d36a41d5c2ac2931 2026-11-09T16:55:58+05:30 notes: outcome and spend
75c36956447002600968babb488f84a66d1fdb5d 2026-11-09T16:56:05+05:30 notes: correct retry count
015d1f2a37c0ee5324535ecb999309575bda254f 2026-11-09T16:57:06+05:30 verdict: inconclusive (C1 agrees; C2 -2.5 on one task, rule outcome neither)
```

## File checksums (sha256, paths relative to this directory)

```
24100544a34130d2c71c484d39715f9d3d092a3ed6b163c2e147bd1b004338ce  .gitignore
3dc29a233808f3ee0b452aa79cccd7edf2947d341e127601e8c75746975120d4  analysis.json
e667711cbb72e9d2d275d0ea0eff3601cf25ee0e642bfe093cc4ab50ab1b14d2  arms/frontier/arm.json
467bfe050d3fa34f16702b1015687337eb8c99396c55ad482eddfd5bb719e5f2  card.md
ae95ae322392f70e64c585bd55155fd00e9271c9740a98c07ab8d32297828a97  comparison.json
ec64245617438dffe2829ca0e318986a860e3c5efa18c2437201624efefb8d1e  costs.tsv
c6a5cf44e9260b71b090203c61d836dddd668ad7190d1ab4fb6b02c53b170229  harness/README.frontier.md
718175d5b061af85cb3e858f6af21db0fda32484ca4e9d4cd4d6a1d6c9bbf120  harness/README.md
ec5f1ba4d3358d0eb02bbb914a88e47d8bcfe3c41ee32513800f3d70d81cf756  harness/analyze.py
e735701680ee38249f8096e1821326ec720485a13daea77cc6af904cb812e198  harness/cap_launch.py
a1b99daed98b1f74a843482257c38252f9247f762fbff84924b79f4122f3533e  harness/common.py
9586c91d28c1f52bf8a80d84592eb9b2da5bcd0faa2d03b0ba81efa39f6070fe  harness/compare.py
ddc24369cf465440b140c79fa947eb51c5d4871589ce0ab246f9d38a3ce95142  harness/grade.py
8bc4a5e5a2f05c58713a9d15e0900df4007b84e1afa1f18739060dabdc94155a  harness/llm.py
c694d498af95871a58e93b3f6919bebfe1d5e5002d7a8ff72d1fe7474892ba3a  harness/render.py
24492b897a5c7c1d02e890bdd1f6e673929b6a97f5204f685b0988a8e0e8179e  harness/run.py
328af36d833ccb4b3522ce546810dfbc209174bc80576680b1609001544f02e9  harness/selftest.py
feb42aaeb24dae3c60048075f614828501bd56c4e5086d8f035927ecf5791ab1  harness/tasks.json
a88c827b296ea0f872266227e64fa11eb9fdc0d9b0b088ce339b701fe65fa85b  harness/tasks.py
734fd095d97f8208d227f48cc933b2d3706f271c13a5f8835791bc684246db30  harness/verify_corpus.py
5938f26988d490113a80380e42b54249a206d535e617b1bfc074e086f6bd6c8f  notes.md
3691f7dcc59d9dbc8b7541b5e8ab349cce58d799e2c68a874a473a0a15891b9b  results.tsv
e682ad5e3375d01fc96001bb1e979866d6a8ce26a566066bf72616390a5de90d  runs/frontier.tsv
e9df34e41c9c280d3c6af34d838ad140ee8a1ae14f91c69a043af27a325dae55  verdict.md
```
