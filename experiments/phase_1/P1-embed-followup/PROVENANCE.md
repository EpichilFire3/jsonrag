# Provenance: P1-embed-followup

This directory is a copy of the files tracked in the experiment's own git repository at its final
commit, as it ran. Nothing was ported, reformatted or fixed after the run. RECORD.md is the
experiment record (card, verdict and the user's decision in one file) written at Gate 2; card.md,
verdict.md and DECISION.md are its three parts split out, in the layout of phase 0. The original
repository is kept on the machine that ran it, untracked, at `.experiment/P1-embed-followup/`
(worktree path `.epf3/experiment/P1-embed-followup/`).

- Final commit: `87de284e64ff4d52ceab2f052fbf7175aa8fc5d1` (87de284, "verdict")
- Tag `card`: `4d839976a9d14b1d9fea33c8a022fb97112943b7`
- Tag `harness-lock`: `758fc4d7131af423f59081cbf74cc3ea59f9444e`
- Tag `harness-lock-2`: `771a1631af553fb756df2aa5021cd3b1ecc3926a` (amendment 1: harness/gate.py added, no existing harness file changed)
- Main repo commit the run measured against: `b3c0a45bda3ef0908545af8d411faec089b2696c` (branch development, working tree clean). P1's recorded run was at `de4f17d3a7585993b2868639b9f82bfead41fb01`; the reproduction gate matched its 30 recorded rows exactly.
- Copied into this repo on 2026-11-27 for issues #51 and #52 (epic #23).

The cells, scopes, text builders, retrievers and scorer are P1's, imported from
`experiments/phase_1/P1-retrieval/src/p1_retrieval/` and not copied. The replay (replay.sh and
results/replay.out) cloned commit 7bbf3bd and reproduced 18 result files exactly.

## Left out

Not copied, because they are untracked or gitignored in the experiment repository, or are not part of the record:

- The embedding cache and vectors: the shared cache under `~/.cache/jsonrag/embeddings/` and the subrepo's `cache/`.
  W-REST unit texts derive from the Spotify and TMDB specs, which may not be redistributed.
- Model files (the nomic ONNX copy under `cache/models/`).
- `__pycache__/` and `*.pyc`.
- The `replay/` scratch clone that replay.sh ran in (replay.sh itself is kept; its output is results/replay.out).
- Keys: `~/.config/jsonrag/keys.env` was only ever read into process environments. A final grep over this
  directory for an OpenRouter key prefix, for long secret-key tokens, and for the Kaggle token variable followed by a
  literal value found none (arms/nomic/kaggle.sh only names the variable and reads it from keys.env).

W-REST appears in this archive only as query ids and scores (per-query result files, logs and tables). No W-REST
spec text or unit text is included. The Kaggle dataset and kernels the run created held open unit texts only and were deleted after the vectors were imported.

Besides DECISION.md and this file, one file was added: `.gitattributes`, which only stops git from flagging the recorded results/analyze.out for its
blank last line. The directory is excluded from ruff (`extend-exclude` in pyproject.toml) so these hashes stay true.

## Commit log (oldest first)

```
4d839976a9d14b1d9fea33c8a022fb97112943b7 2026-11-27 15:46:45 +0530 card
2d5f08684eb1c8b1d57a7d6b9e7969cbadbfffa3 2026-11-27 16:05:04 +0530 harness: workload, scorer, reproduction gate, analysis
758fc4d7131af423f59081cbf74cc3ea59f9444e 2026-11-27 16:05:59 +0530 harness dry run on the control; ledger; notes
c35a1f82e73a11dd4d144a15175042fbc521fd73 2026-11-27 16:18:32 +0530 control
23dd29b49443ba4e136a30f36c5c99675c39d62c 2026-11-27 16:18:32 +0530 naive
7bbf3bd0c361474ccf313fdb0c6c743cc9b23fe1 2026-11-27 16:18:32 +0530 3-large
9795c5b8d04e918c1129160de47c75d847655a60 2026-11-27 16:18:32 +0530 nomic
957a0512104a77631ab51e6c6debf4b8503940ed 2026-11-27 16:18:32 +0530 notes: projection and rulings
771a1631af553fb756df2aa5021cd3b1ecc3926a 2026-11-27 16:25:38 +0530 harness: amendment 1, add the per-arm correctness gate (new file, no existing harness file changed)
96410bb193da5c302b214fee6a9ac1065f09d3c5 2026-11-27 16:25:39 +0530 ledger: amendment 1
fa64402a39bc9e293f675774a73ce3b539fdd0e9 2026-11-27 16:42:35 +0530 ledger: gate rows
858151762ac0c9a44608a74c894a5db30fab355a 2026-11-27 16:59:00 +0530 measure: per-query results, analysis, supplement, gate logs, ledger
086de50fd5b9c981f7649e9a95c420b673a50b4c 2026-11-27 17:04:23 +0530 replay, logs, notes
87de284e64ff4d52ceab2f052fbf7175aa8fc5d1 2026-11-27 17:05:41 +0530 verdict
```

## Tags

```
card 4d839976a9d14b1d9fea33c8a022fb97112943b7
harness-lock 758fc4d7131af423f59081cbf74cc3ea59f9444e
harness-lock-2 771a1631af553fb756df2aa5021cd3b1ecc3926a
```

## File checksums (sha256, paths relative to this directory)

Every file under harness/ and arms/, and the top-level files. The per-query and log files under results/ are not listed.

```
b787ba2260531a99e9813e6bd580c3831650ec21c16bcf9bf8430c255c709afe  DECISION.md
1689bfa58c9cab6692e3065fd3bf7994e58f46f9ad0a6ab8df28ea42d367b4a0  RECORD.md
af7fb7938e407ea82ab4a0c9e8c8e2bd3f192abd88d479b5d54a02b80fb2483d  arms/3-large/arm.json
976435a2babf6d341f5d90dc27a1a7dd85562bb7a7f46c9b619b923b44fe93b0  arms/3-large/openrouter_embed.py
501cba6c1992d7684f8d3caafef17f74a7b0ba8af9eba9787502c000cb5b170c  arms/control/arm.json
7a0f6578ddb08455ca6294ffd925aef3b51295f33a7d5c38bfda369a1feb515a  arms/naive/arm.json
c193677712767799ba47bdf1f3a78333b3480aca468328d4dcc88d69d5924d3f  arms/nomic/embed_local.py
7c06ceda6f36d213bb773e62d7a791d3befd42683d44dc895575b96fc323f46d  arms/nomic/embedder_core.py
5a84b60d06304ceeec4d4374b5891e1d0c5b24c4330bf3dd6a8ec1c39892f82e  arms/nomic/equivalence.py
b8071dd9ac2f297ed32d08a50f3932c5935ed256277e0533a888eead0e1a9972  arms/nomic/kaggle.sh
a5b0a4ee2bd0fcba6ddb7b2e83591c5ad47a7246ab3b959b758922978b919066  arms/nomic/kaggle/embed_body.py
5f63fb0162f0476296288bbdd3bd77477bcff4aa01255d155fc7910d2470c684  arms/nomic/kaggle/smoke/kernel-metadata.json
11304caa83c5e49fd7972c7c4c2d2066f0f9c26a1918721604cd45a93114db78  arms/nomic/kaggle/smoke/smoke.py
9cbfbbaa65b91f76027e24da15aa99827bdc646ee589c9de994b4d4cedde31e4  arms/nomic/kaggle_import.py
beb633ed5c862487b2d4f7f6d925319e428c3a0841001af2d9dfa1d0fa5c4d70  arms/nomic/kaggle_stage.py
30c94a35bbe454db7ffb2ca37fedbd0d4c0678ab1023ace676d17f6509e6c26f  arms/nomic/nomic.py
3f9aae336c0f897ee282996b02186f98d2d454e1aad02bd445e2b6262e61d69e  arms/nomic/tokcount.py
b648dbe5b692ee15a53e7d182a4fccd167a04e59b9cac30d3c80dd4562b54a56  card.md
93d741645c976ec00c40dc6edaf8abf7616d818e7526015db242dca80dde858d  costs.tsv
e0f7749a0efe1852d78add27b9b6a08575429d9763317addf6e3df0713c2b8eb  harness/README.md
2865a6d5585bcb39c4239196499a5d44d8456d0cdb4a2da0d9146e4bbd65256b  harness/analyze.py
26cd3700f0b343b77eb7d924ba3d4d3668414b7c4dbd041cc2d133baa28e5f86  harness/common.py
cb1e92bedde680b1a9da149c1870919a22098a4183ee90fc19ea3442d3addfe4  harness/gate.py
0aa06900ea76103030845963bd4df4fe919ce3521ee6f85c0f781dde60055cc6  harness/inventory.py
7edadd7a749c2308a60727614a11c534d979ea625c568ad5b6e5bb3a8a189561  harness/ledger.py
51d36d1db7786583372d2c63983235251f99f83e2c0602d5179bcc068b229ced  harness/measure.sh
974a8bad71f6fdecc351d17bbd774302040ad2aec1ec8cc5c1486ce53227c311  harness/repro.py
b3580ef1141bac3363dcac509b781784e4058d488367d9245da6743fc4555f54  harness/score.py
89956583b3c29d7803242ef8acc52b56c2612aa6f7385875fa88fcf1d2582c76  harness/truncation.py
5498be9ee53e0e77018ccb88bccaca874bebad8fb1c466fa84e79f97a1a34d89  notes.md
6243b790bfd634984a71a1a7f34e786c0d01177a22757499f3c29358817a8cd7  replay.sh
573d8d9b0ba765753d31448d47397b5e73ccb389a4e47510e615b202350a3d71  results.tsv
3d7ec6392aa323b9491daec42d8d545ad48cf13fcc2a2bc74b6bcd8d0f7eaa1f  verdict.md
```

Edit: `json-rag -> jsonrag for consistency` (here and in arms/control/arm.json)
