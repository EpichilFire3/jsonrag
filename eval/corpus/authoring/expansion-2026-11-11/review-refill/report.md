# Review of the 24 refills and 11 rewrites (ticket #12)

Agent review by Claude, read-only, no API calls; not human validation.
32 of 35 pass (91.4%, 95% Wilson 77.6-97.0%). Fixed after review: guru-32-14 (near-duplicate of
guru-32-04; reworded), guru-44-16 (second half also fit CreateSamplingRule; reworded),
guru-79-07 (GET /homepagev2 added as a versioned equivalent). Verdicts: verdicts.jsonl.

Final near-duplicate check (local, bge-small-en-v1.5, no API; `nd_final.py`, pairs in `nd_final.json`):
the 35 refills and rewrites against every query on their documents. One same-gold pair, guru-32-14
with guru-32-04 (cosine 0.80): the refill is reworded (`integrate.py` FINAL_REWRITES; nearest
query on the document after rewording: 0.75). 8 different-gold pairs are kept and logged. By the
user's ruling (2026-11-11) this review stands in for the other-family answerability check.
