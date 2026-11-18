# Provenance: P0-llm-screen

This directory is a byte-identical copy of every file tracked in the experiment's own git
repository at its final commit, as it ran. Nothing was ported, reformatted or fixed after the run.
The original repository is kept on the machine that ran it, untracked, at `.experiment/P0-llm-screen/`.

- Final commit: `7bfcea56b71a88a722720a90f07680ecbb2cf902` (addendum 1; the original run ended at `3cc526c7b0b592af089df121a17596e287b1a87d`)
- Tag `card`: `8211b07e32dfea1754e2ed6243f51d038d11519c`
- Tag `harness-lock`: `b83e8c8d932a79b883c276b141a99154456a189e`
- Main repo commit the run measured against: `e3c9f60e018b9406b0df92bcc7a04e57814f3594`
- Copied into this repo on 2026-11-09 for issue #4; brought up to the addendum 1 commit on 2026-11-19 for issue #42.

The `card` tag marks the approved card; `harness-lock` (and any `harness-lock-<n>`) marks the
harness the measured runs used. An audit compares the files here with those tags.

## Commit log (oldest first)

```
b9f8f9e1a5be2be42b7232de73cc188773b1e9df 2026-11-09T13:15:15+05:30 card
8211b07e32dfea1754e2ed6243f51d038d11519c 2026-11-09T15:30:33+05:30 card: revised 2026-11-09 (no Gemini; paid frontier embedding; LLM arms gpt-oss-20b, gemma-4-31b, deepseek, kimi; spend caps; KAGGLE_API_TOKEN), approved
b83e8c8d932a79b883c276b141a99154456a189e 2026-11-09T15:41:46+05:30 harness
aaf220bc3fd94748cbafdab113ed006bd64d1f3d 2026-11-09T15:41:52+05:30 control
f32b96366502587884d99aac1ebc5c0b37924d12 2026-11-09T15:41:52+05:30 kimi
40461f654bac09db61e0bd5c20101a60e02591ea 2026-11-09T15:41:52+05:30 medium
037af08afb76590a89879d3df3ec949ec92c894f 2026-11-09T15:41:52+05:30 small
51c00c47d5fa3743b34ebdb0fb947acd3a9f1d3d 2026-11-09T15:46:51+05:30 medium
d8bc4f54d15ac5e8bb32e55079526e140eead61d 2026-11-09T16:11:58+05:30 measurements, A/A, replay rows
3cc526c7b0b592af089df121a17596e287b1a87d 2026-11-09T16:14:15+05:30 verdict
45b8a4f2fe9517fbfb05a6996fe2d573ac495d53 2026-11-17T22:41:48+05:30 card addendum 1: complete the small arm
7bfcea56b71a88a722720a90f07680ecbb2cf902 2026-11-17T22:54:02+05:30 addendum 1: small arm completed (9 blocks), verdict addendum
```

## File checksums (sha256, paths relative to this directory)

```
24100544a34130d2c71c484d39715f9d3d092a3ed6b163c2e147bd1b004338ce  .gitignore
01a87380415e8d2bd41c7b26b4355717ea3245c0244f1a16db5fd386f533d1c4  analysis.addendum1.json
4aaa3ebb34ec952535369a6ae32cafde229ed326c00a5377dbdfb3a2558c3f42  analysis.json
435f6c5e12967b4f7d70354b83432fd85efa2fb63dd74c6c6f4fdec3bb35c3cb  analysis.replay.json
20ce87fe4e88320ae982b087473c463bf6212d8efcbb909e120d6e71be9c50d2  analysis.with-small-partial.json
4a8a161a572c86d65e9bcf392d44e25def4cec312e9c827055292c0754e10faa  arms/control/arm.json
814ec679ce19fee513aa45e1d4ac7de9fae1ba6583a2cf42c31e27df8e09cc30  arms/kimi/arm.json
76974107f315e627f4a6bc3d9ad2c22f1d92190d80009e4f87e998daaa171147  arms/medium/FINAL_MODEL
5a81c7a80a8147bfa0782cda0ca571aedd01c00029cc35d66e7eb60730ef3401  arms/medium/arm.free.json
8e3cfcd3a58bb47a156d91cb2892d3228f460666ca3c98b94da00b9ea0c7bf89  arms/medium/arm.json
2a9acfa9f72d63c41e3eb18279538065119a4de5d5f06450b00e58575386e768  arms/medium/arm.paid.json
938374a82b0cbc8f655923cc2f8e8f3068c58fe9c14195324ba8ff85e01de0d7  arms/small/arm.json
339e7d824efe5008a0a4e917f1d3b31334156145b3800e786d0bcb5c0d028bfc  card.md
9cf1f94a254c54de64cabf7979f5a234c96e44c296a03147fcdb958c717f1862  costs.tsv
718175d5b061af85cb3e858f6af21db0fda32484ca4e9d4cd4d6a1d6c9bbf120  harness/README.md
ec5f1ba4d3358d0eb02bbb914a88e47d8bcfe3c41ee32513800f3d70d81cf756  harness/analyze.py
a1b99daed98b1f74a843482257c38252f9247f762fbff84924b79f4122f3533e  harness/common.py
ddc24369cf465440b140c79fa947eb51c5d4871589ce0ab246f9d38a3ce95142  harness/grade.py
8bc4a5e5a2f05c58713a9d15e0900df4007b84e1afa1f18739060dabdc94155a  harness/llm.py
c694d498af95871a58e93b3f6919bebfe1d5e5002d7a8ff72d1fe7474892ba3a  harness/render.py
24492b897a5c7c1d02e890bdd1f6e673929b6a97f5204f685b0988a8e0e8179e  harness/run.py
328af36d833ccb4b3522ce546810dfbc209174bc80576680b1609001544f02e9  harness/selftest.py
feb42aaeb24dae3c60048075f614828501bd56c4e5086d8f035927ecf5791ab1  harness/tasks.json
a88c827b296ea0f872266227e64fa11eb9fdc0d9b0b088ce339b701fe65fa85b  harness/tasks.py
734fd095d97f8208d227f48cc933b2d3706f271c13a5f8835791bc684246db30  harness/verify_corpus.py
6340cdd031efc0660528d53a3100ed46b8718f44097500ab2b222c5047b10d19  notes.md
472d5a55d9bedc0e1cd92fa1a33c4ebb7ae5aeed971535589a7f8641774b5aaf  results.tsv
44e29e5aede5799b50f1f3e672b3b65db69d0a9c0fd5c953819c832c012b4a7b  runs/control.tsv
29030e7048cfb807bef90b73d194ba2c13c119ab48fcc2589221d8df11caa006  runs/credits.after.txt
b8751c915acad15e97b9e3c8c65bc18cf1d365faf9e23d31b87a61384a1e2f05  runs/credits.before.txt
e2c4a6b9a32911040498faab66c8b5ff72ccaed75243dbf6f7f471424f0eb5a3  runs/dryrun-control.tsv
3ac649e51ea9d2331e402c627d31b0514aed19c26cbb835646f41eec39542b57  runs/dryrun-costs.tsv
355684dd3effa5c0029fc8a1b864007cc03df5e9b07abbb09d39200207745003  runs/kimi.tsv
18373a76df242e51f44972cb6a95fc7aa45d0bfe7aa7c2f89e7810475f840417  runs/medium.tsv
5229e17f9d861b24c42f10d8ce821e8bca613eabf103da2ae6eba02e386ff551  runs/replay-control.tsv
4f24d626a28404e3b4065ea53d6509cccd4b4e1a0044aefa90005099770cdb6b  runs/replay-costs.tsv
4502fc62c2b1fba5aca4ef695170cf914973d1de7199e870c27d633ac6dca58a  runs/replay-kimi.tsv
a9ee3f04092071c8eea0211250e9f65977cc5be538dc85ff769072d964556ce1  runs/replay-launch.py
daa0e48dd81fadaaacbfb785198715c55666cb3546e62791dd8449ff2a997cf8  runs/replay-medium.tsv
45ca646bd623b481d893f5ce7b8731fddf0e712e45952048deed7236d8b21dc2  runs/small.tsv
5bf94ad8d98906363a61e6a56fa0b7672b33acf633f71477ea3b20611f0fad64  verdict.md
```
