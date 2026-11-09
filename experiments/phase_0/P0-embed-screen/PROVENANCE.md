# Provenance: P0-embed-screen

This directory is a byte-identical copy of every file tracked in the experiment's own git
repository at its final commit, as it ran. Nothing was ported, reformatted or fixed after the run.
The original repository is kept on the machine that ran it, untracked, at `.experiment/P0-embed-screen/`.
Its gitignored `cache/` (model files, unit texts including W-REST, vectors, scores) is not copied:
W-REST unit texts derive from the Spotify and TMDB specs, which may not be redistributed.

- Final commit: `d5fb0879dae2cb0564524d0b50f2c57aa18135d4`
- Tag `card`: `1496f9b538d8a23209e7c16181a5c0b00665201a`
- Tag `harness-lock`: `8fcca1d1d5c7c65df9dad8a64ecda8bdc6092b2c`
- Tag `harness-lock-2`: `b538229bc6cb7a7492a6699a846884e8df27f337`
- Main repo commit the run measured against: `e3c9f60e018b9406b0df92bcc7a04e57814f3594` at start; other commits moved HEAD to `3934876` during the run, and the corpus re-verified with 0 failures.
- Copied into this repo on 2026-11-09 for issue #4.

The history holds three runs: run 1 (card rejected: CPU budget too small), run 2 (blocked: the
Kaggle account was not yet phone-verified, so kernels ran on CPU with no network) and run 3 (the
measured run, under `harness-lock` and then `harness-lock-2`). The `card` tag marks the card
run 3 executed. Thirteen ledger rows in results.tsv name `harness-lock` but ran under
`harness-lock-2`; a correction row appended after them says so (rows were not edited).

## Commit log (oldest first)

```
a03db29b287bd3b32df1b909a9acb21a5a968a50 2026-11-09T13:15:15+05:30 card
d1732f37672ae53fb9515f354debdea4d4296e9c 2026-11-09T13:32:54+05:30 harness (unlocked: dry run exceeded budget)
7f9cbc532160258f438a7306e645654286b31987 2026-11-09T13:32:54+05:30 control
3de6a04971f28641f414c6b0300f7416065515fb 2026-11-09T13:34:25+05:30 verdict: card rejected
3aa4d83790f1763da702fc8af65dc3c3ab90eb75 2026-11-09T14:35:33+05:30 card: revised after rejection (Kaggle GPU, window and input caps, frontier on W-GURU only), approved route
1496f9b538d8a23209e7c16181a5c0b00665201a 2026-11-09T15:30:33+05:30 card: revised 2026-11-09 (no Gemini; paid frontier embedding; LLM arms gpt-oss-20b, gemma-4-31b, deepseek, kimi; spend caps; KAGGLE_API_TOKEN), approved
1aadfd46f00cb93fb26db3a0f809a6ee183ee180 2026-11-09T15:39:37+05:30 harness (unlocked: Kaggle GPU precondition failed)
faf54bdab4691b922fe6c4a7b2b42263e91034e1 2026-11-09T15:39:37+05:30 arm specs (not gated: blocked at GPU precondition)
1ad01fe544b18cc4d988c522735d64ce0919b40c 2026-11-09T15:40:46+05:30 verdict: blocked (Kaggle GPU precondition failed)
38263fea5500e49cd640bb5494623f30909545cb 2026-11-09T15:40:51+05:30 verdict: correct elapsed time
46845649b75744f10f37e9bb8c9e5d321f5a7646 2026-11-09T16:02:41+05:30 harness: kaggle embed kernel, local and frontier drivers, scorer and analysis ports (unlocked)
8fcca1d1d5c7c65df9dad8a64ecda8bdc6092b2c 2026-11-09T16:42:40+05:30 harness: lock (run 3)
b538229bc6cb7a7492a6699a846884e8df27f337 2026-11-09T17:41:59+05:30 harness: amendment 1, fastembed reference batch size 2 in check_fastembed (OOM)
793be28cac02966c794935d9a080d60c4bfccb90 2026-11-09T17:53:10+05:30 ledger: gate, A/A and measure inputs; frontier costs
d5fb0879dae2cb0564524d0b50f2c57aa18135d4 2026-11-09T18:09:13+05:30 verdict: recommended (carry bge-small-en-v1.5 only; MRR sensitivity flagged)
```

## File checksums (sha256, paths relative to this directory)

```
64284448a6c5ce81c4af84123873b0aa9587533d202277d9ad4d7e8b214ac1dd  .gitignore
fa3418d8da28d852b47eb7479fa398ec45ac6d5508cda8c6831119164be4b94b  arms/code-aware/arm.json
f1103d0b2e05b2c8cf009f65676a5f8d5634be10d7b2b8cd885eee5461c72b67  arms/control/arm.json
781b2d8741d8a4d19d918a0905169e0fe7030f5ca6b510a16fa1564887e44c2d  arms/frontier/arm.json
e9b0b72d424a22ef9b73c08b74aca1a9c79f59f9ecb5fdd292621c42cc2133fc  arms/long-context/arm.json
24377dfec9687c86cefd0da80a41985797a47dc7dd2d4412ba00e16c4895091e  card.md
deca7f3e5cdba982e7a9b7e430489f52eaa2c325687ffc83e6fc1637d4dd0bf4  costs.tsv
a0184df2f703281c95c12d5b321c7dece8e887d828c682550826128cc3a05933  harness/README.md
2b0575ed3e98e3df0f2d62d3127e8e2869da0fa99b8a2c8bd571d20f3bffc5bd  harness/analyze.py
801ca3ed15ff4eaaeca10116b642339f3ed5889269db0827380ffb19fda7f96d  harness/check_fastembed.py
c221ae1a66a10888df365612ea53056a016e314cf95c73c117a52e8834809c1b  harness/embed.py
7f01df5e79a3cf04d24d9db638c130cf60c02c7f17195f76cf947e51f6f8992d  harness/embed_local.py
a297894661b12021b109a6979767d9f51397ad3d5057c820a83cf5cfe218d112  harness/equivalence.py
796e8d643a42721f9177e861644b5e2c42a1935af67819733d9d3ed9035d619f  harness/fetch_models.py
425794241e76dac4fd1f3565ec3c47130ae79bdae2f4a95eb912638795a5b585  harness/frontier.py
80ccb8ac6fc3c5e891509802686b91c15fcbb29b17f780e3e4238c4ddc1cd455  harness/kaggle.sh
7d1d6a99b60e3abcac3b71c4f1bcec3dd937700ad7dac0014eeefd39cd893bbd  harness/kaggle/embed_body.py
80b3a20db62c0d574f1a5a7a1cb1e60c75972dcd620547124f632f62faa1d58a  harness/kaggle/smoke/kernel-metadata.json
11304caa83c5e49fd7972c7c4c2d2066f0f9c26a1918721604cd45a93114db78  harness/kaggle/smoke/smoke.py
235b0ae16e0b23cc4a17427b87cfbb5c2091aaaa9e9f3427ffbc84e704408451  harness/kaggle_import.py
64358f44a72d1dc626c220b1d1c098f6c09a55b1051c5ffd32f2ba82bf45d5ae  harness/kaggle_stage.py
6af029b6f28373e8776863edc980924c1586533ac1a6b85fa5c325fd0787a3e1  harness/measure_window.py
579fd8a2a4ab2c7917bf87e05fc293219476dcf92181727ef1e89ebf4516f1ad  harness/openrouter.sh
c3558173dbe3f963b9906418974aed1877ab44fed6d0585a035649f6e2032561  harness/ortembed.py
ec4386fa548398dacd56eb77226208df68a6ac67cfb52ae30db3da8b1c685fa3  harness/partition.py
fb377d9965d65664dbd813953c2a762b93be657f27b4db1ffa327f7bec6f8283  harness/probe_throughput.py
ef2f99604eed0aae49adfb86a18523455d4c9096281d36e2940b986d0e12cdc8  harness/score.py
7f85352d6c7e889a3277478df8bff2c90798baf19d54cdd541430099aabc2253  harness/truncation.py
5361c356b11dea54f4cf6b367a908732ec554298c606fd7d9014a8211efb966f  harness/units.sha256.json
7aea916abef1e8a48843a2b06a546d5172acb54049537a64f6ad0195ece9fde7  harness/verify_corpus.py
f2a4b8dd195bae35e556e856130065745bbb9d54536d092edcb539ec27660c13  harness/window.json
56681e49135158775931dd0299b80eb5618440c5a85aa2ae90879fd3035ee5b5  notes.md
f6f0eb8121cd6778a84b822e60f762e47ee2703b26deafda137c20819d3f4bad  results.tsv
39a33b1b158ba067b0a743829166a0aac90fd683374e7b2a20609db899efa6f9  verdict.md
```
