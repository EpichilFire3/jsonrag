# Retrieval evaluation corpus

Pinned, read-only corpus for the shared workloads in `docs/research/jsonrag/experiments.md` ("4. Workloads").
This directory holds only tooling and material we authored. Every third-party file is fetched from a pinned commit
into `data/` (gitignored) and checked against a recorded sha256; nothing third-party lives outside `data/`.

A workload is one set of documents with its queries, and its code is its directory name under `data/`:
`w-rest` (Spotify and TMDB, queries from RestBench), `w-soc` (275 small service specs, queries from SOCBench-D),
`w-big` (Stripe, GitHub and Kubernetes), `w-guru` (70 specs from the APIs.guru directory) and `w-pm` (20 Postman
collections). The terms are in [the glossary](../../docs/CONTEXT.md).

**Three downloads can no longer be repeated.** The upstream of three `w-pm` collections, the
`Brightspace/Postman-Collections` repository, has been deleted (checked 2026-12-13). The files are
`Brightspace__Test-Data-Setup.postman_collection.json`, `Brightspace__Data-Hub.postman_collection.json` and
`Brightspace__Notification-Settings.postman_collection.json`. A cache that still holds them builds as before. On a
fresh clone `fetch.py` fails for them, `build.py` stops and names them, and `verify.py` reports them as missing with
the same reason. Their sha256 and licence stay in `sources.lock.json`, and the other 424 downloads are unaffected.

## Reproduce

```sh
uv run eval/corpus/fetch.py    # download every sources.lock.json entry into data/.cache/<sha256>; fails on any sha256 mismatch
uv run eval/corpus/build.py    # lay out data/ deterministically from the cache plus annotations/; built files are read-only
uv run eval/corpus/verify.py   # SHA256SUMS, parsing, gold ops, gold pointers, auth fixtures, licence records -> data/VALIDATION.json
```

Dependencies are PEP 723 inline metadata pinned to exact versions (ruamel.yaml 0.19.1, ruamel.yaml.clib 0.2.15,
jsonpointer 3.10); everything else is stdlib. Network is used only by `fetch.py`, only for the URLs in the lock.
Downloads are untrusted data: the scripts hash, copy and parse them, and never execute or import them. The scripts
import only `corpuslib.py` from this directory. To rebuild after an intended change to annotations or the lock, run
`build.py --write-sums` and review the SHA256SUMS diff.

Verified on 2026-11-09 from an empty `data/`: 407/407 downloads matched their locked sha256, 421/421 built files
matched `SHA256SUMS`, and verify reported 0 failures. Re-verified on 2026-11-11 after the expansion below: 427/427
downloads, 447/447 built files, 0 failures. Those runs predate the deletion above; a fresh download today gets 424 of
the 427.

## The CRD and CycloneDX documents of the final comparison

109 of the final comparison's 365 questions are about Kubernetes CRDs (53) and CycloneDX SBOMs (56). Their documents are not in
`sources.lock.json`. [`crd_cyclonedx_sources.lock.json`](crd_cyclonedx_sources.lock.json) pins them: for each, the URL read at a
commit or release, the version, the licence and the sha256 of the downloaded file. They are the Argo CD v2.12.0
`manifests/install.yaml` and the cert-manager v1.15.0 `cert-manager.yaml` (both Apache-2.0), the Prometheus operator's CRD file
for Prometheus (Apache-2.0) and the CycloneDX `bom-examples` SBOMs of juice-shop v11.1.2 and Keycloak 10.0.2 (CC0-1.0).
`fetch_unseen.py` fetches them into `data/downloads/` and checks each sha256:

```sh
uv run eval/corpus/fetch_unseen.py crd_cyclonedx_sources.lock.json
```

The question documents `crd/<file>--<plural>.json` are one CustomResourceDefinition each of these install files, and
`cyclonedx/<file>` is the SBOM as `json.dumps` writes it; `jsonrag_eval.scripted_export` writes both. Checked on 2026-12-14: all
ten CRD documents equal the matching documents of the downloaded files, and `json.dumps` of the two SBOMs gives the
sha256 of the files the questions were built on.

The Prometheus file is labelled 0.95.2 in its annotations but is not the v0.95.2 release's file: the lock pins the commit of
2026-11-17 whose bytes match, and records the sha256 of the release's file, which differs by one field.

The 200 questions and the field list of the CRD unit experiment are in
[`annotations/crd-units/`](annotations/crd-units/README.md).

## Restrictions (read before using the data)

- **Spotify and TMDB specs are fetch-only.** `w-rest/spotify_oas.json` is owned by Spotify (Spotify Developer
  Terms); `w-rest/tmdb_oas.json` is owned by TMDB (TMDB API Terms of Use, non-commercial). The RestGPT MIT licence
  covers RestBench's queries and gold solutions, not these two specs. Never commit, attach or otherwise redistribute
  them; fetch them with `fetch.py`. TMDB notice: "This product uses the TMDB API but is not endorsed or certified by
  TMDB."
- **Do not send to hosted free-tier LLMs** (whose terms allow training on inputs): the Spotify spec, the TMDB spec,
  and the Twitter API v2 Postman collection (`w-pm/xdevplatform__Twitter-API-v2.postman_collection.json`), which
  contains real tweets in its examples.
- `w-guru/cybertaxonomy.eu__1.0__swagger.yaml` declares MPL-2.0, an OSI-approved open licence with file-level
  copyleft. It is kept: the copyleft applies only when the file is redistributed, and this corpus never redistributes it.
- Everything else is under the open licence recorded per file in `sources.lock.json` (MIT, Apache-2.0,
  BSD-3-Clause, UPL-1.0, CC-BY 3.0/4.0, CC0-1.0); keep each source's licence notice when you redistribute it.

## Layout

```
eval/corpus/
  README.md            this file
  sources.lock.json    one entry per fetched file: raw_url at the pinned commit, commit, path, licence, holder,
                       licence_source, sha256 and size of the raw download, target path under data/, transform
                       ("copy"), and which derived files it feeds (inputs_to); fetch_only/note where restricted
  SHA256SUMS           sha256 of every built file under data/ (paths relative to data/)
  corpuslib.py         shared types (LockEntry, Query, CollectionStats) and helpers (parsing, Postman walk, auth rule)
  fetch.py build.py verify.py
  annotations/         what we authored or derived (NOTICE lists the source licences)
    w-rest/gold_corrections.json   6 corrections to upstream RestBench gold calls
    w-guru/queries.jsonl           900 queries (ours)
    w-guru/query_meta.jsonl        slot kind (op / field / two-op), persona and author per query
    w-guru/gold_equiv.jsonl        gold equivalence sets for every query on a document with more than 10 operations
    w-guru/validation.jsonl        validation dispositions (see "Expansion 2026-11-11")
    w-big/queries.jsonl            380 queries (ours), 100 per specification plus 80 agent-task queries
    w-big/query_meta.jsonl, w-big/gold_equiv.jsonl, w-big/validation.jsonl   as for w-guru
    w-guru/sample.json             sampling record: seeds, strata, original draw, replacement draw and its walk log
    w-guru/licences.json           per-doc licence, holder, where the statement was read (URL)
    w-pm/queries.jsonl             200 queries (ours)
    w-pm/query_meta.jsonl
    w-pm/auth_fixtures.json        expected effective auth for every request (verify.py recomputes and compares)
  data/                built corpus (gitignored): w-rest/ w-soc/ w-big/ w-guru/ w-pm/, .cache/, VALIDATION.json
```

The one-off scripts that produced `annotations/` and `sources.lock.json` (the APIs-guru census, the seeded
draws, the target selection and the lock writer) are not needed to reproduce the corpus and are not in the tree. They
ran against a working directory that no longer exists; read them in commit 8fe3b89 under `eval/corpus/authoring/`.

Derived files are regenerated by `build.py` rather than committed: `w-rest/queries.jsonl` (from the upstream
RestBench files plus `gold_corrections.json`), `w-soc/queries.jsonl`, `w-soc/gold_ops_resolved.jsonl`,
`w-soc/stats.json`, `w-big/stats.json` and `w-pm/sources.json`.

## Query schema (all workloads)

JSONL, one object per line, keys in this order: `id`, `workload`, `doc` (relative to the workload directory),
`style`, `query`, `gold_ops` (list of `[METHOD, path-template]` exactly as in the spec; for w-pm
`["REQUEST", key]`), `gold_pointer` (RFC 6901 pointer into the source document, or null).

Style labels:
- `benchmark`: the upstream benchmark's own query (w-rest, w-soc).
- `llm`: LLM-authored, direct developer phrasing in the API's own vocabulary.
- `human`: **LLM-authored, human-persona style (HumanMCP method), not human-validated.** The author invented a
  persona and goal, then wrote how that person would ask: casual, no endpoint names or API jargon, possibly
  indirect. The persona is in `query_meta.jsonl`.

## Summary

| workload | docs | operations | queries | by style | multi-op | field-level (pointer) |
|---|---|---|---|---|---|---|
| w-rest | 2 | 94 | 157 | benchmark 157 | 143 | 0 |
| w-soc | 55 domain dirs / 275 specs | 2,750 | 550 | benchmark 550 | 537 | 0 |
| w-big | 3 | 3,056 | 380 | llm 198, human 182 | 110 | 60 (llm 24, human 36) |
| w-guru | 70 | 3,823 | 900 | llm 450, human 450 | 82 | 180 (llm 94, human 86) |
| w-pm | 20 | 1,762 requests | 200 | llm 100, human 100 | 20 | 0 |

## Sources, licences and holders

| workload | source | pinned commit | licence | holder |
|---|---|---|---|---|
| w-rest queries + gold | https://github.com/Yifan-Song793/RestGPT `datasets/{spotify,tmdb}.json` | `d99012860cb45323975bf5780152d7aa44f390f5` | MIT | Copyright (c) 2023 Yifan Song |
| w-rest Spotify spec | same repo, `specs/spotify_oas.json` | same | Spotify Developer Terms (proprietary), **fetch-only** | Spotify AB |
| w-rest TMDB spec | same repo, `specs/tmdb_oas.json` | same | TMDB API Terms of Use (non-commercial), **fetch-only** | TMDB (The Movie Database) |
| w-soc | https://github.com/IAAS/SOCBench `socbench-d/benchmark/` | `88ad5a947d151f56976c215ebd4707094909f14b` (2025-12-01) | MIT | Copyright (c) 2024-2025 Robin D. Pesl |
| w-big Stripe | https://github.com/stripe/openapi `openapi/spec3.json` | `6360907ca278d6aecff118df90167e94aaba1437` (2026-11-06) | MIT | Copyright (c) 2011- Stripe, Inc. |
| w-big GitHub | https://github.com/github/rest-api-description `descriptions/api.github.com/api.github.com.json` | `2f8f80e47ea4d3292cf4e37ba9d9b25475e06140` (2026-11-07) | MIT | Copyright (c) 2020 GitHub |
| w-big Kubernetes | https://github.com/kubernetes/kubernetes `api/openapi-spec/swagger.json` | `324e283398e6793d0d325bffc97f25551d122723` (2026-11-09) | Apache-2.0 | The Kubernetes Authors |
| w-guru | https://github.com/APIs-guru/openapi-directory `APIs/...` | `f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49` | per document (table below); directory itself CC0-1.0 | per document |
| w-pm | 15 GitHub repositories (table below) | per collection | per collection | per collection |

Per-file licence, holder and the URL the licence was read from are in `sources.lock.json`.

## w-rest: RestBench (Spotify, TMDB)

Spotify: 40 operations, 57 queries; TMDB: 54 operations, 100 queries (the paper's counts). Each upstream
`"METHOD /path"` solution call becomes `[METHOD, path]`; repeated calls in one solution are de-duplicated (1 TMDB
query). Six upstream gold calls did not match the spec and are corrected (`annotations/w-rest/gold_corrections.json`):
4 had stray whitespace; `GET /track/{id}` -> `GET /tracks/{id}` (rest-spotify-040);
`GET /person/{movie_id}/movie_credits` -> `GET /person/{person_id}/movie_credits` (rest-tmdb-099).

The OpenAPI description files of Spotify and TMDB, two public API descriptions, were used as documents to retrieve over.
No music, film or user data was used. The first experiment, the phase 0 embedding screen (P0-embed-screen,
2026-11-09), cut the text of both files into pieces and embedded it through a hosted embedding service with data
collection turned off, and only scores were published. No text of either file is in this repository; `fetch.py`
downloads them.

## w-soc: SOCBench-D

The DOI copy (10.21227/vdm4-k186, IEEE DataPort) needs a login and an IEEE DataPort subscription, so it was not
downloaded or worked around. The benchmark files come from the authors' own public repository (IAAS, University of
Stuttgart; its README links the same DOI). The DataPort RAG result files are not included. 5 generation runs x 11
domains = 55 domain directories, each with 5 service specs and 10 queries. Because each query spans its domain's five
services, `doc` is the domain directory (for example `socbenchd_1/01-energy`); `gold_ops_resolved.jsonl` maps each
gold op to the service file that defines it. 116 gold-op occurrences match the same METHOD+path in more than one
service of a domain (recorded, not altered).

## w-big

| file | operations | component schemas | schemas on $ref cycles |
|---|---|---|---|
| stripe_spec3.json (OpenAPI 3.0.0) | 612 | 1,538 | 120 |
| github_api.github.com.json (OpenAPI 3.0.3) | 1,272 | 1,010 | 0 |
| kubernetes_swagger.json (Swagger 2.0) | 1,172 | 829 | 5 |

Cycle count = schemas in a strongly connected component of size > 1, or with a self-reference, in the local `$ref`
graph. Stripe 120 / GitHub 0 matches the census cited in experiments.md.

**Agent-task queries (2026-11-27, P3-agent card, requirement 15).** 80 more queries, ids `-101` onward per
specification (Stripe 26, GitHub 26, Kubernetes 28): 40 two-operation (`kind` two-op) and 40 three-operation
(`kind` three-op), 48 llm and 32 human-persona. Gold operations were drawn with
`random.Random(f"20261127:big3:{doc}")` from the operations that take a required non-path parameter or a request
body and whose unexpanded render is not over the line, excluding every operation already gold in w-big (Kubernetes:
namespaced, non-watch, non-status operations only, and a query on a non-v1 group says its API version); the rest of
the pool was shuffled and paired within a tag or path family. Claude wrote the texts, with no API call, before
checking them. The authoring agent checked them first: a token-Jaccard near-duplicate check (pairs of 0.5 or more
with different gold kept and logged in `validation.jsonl`) and a read for answerability. Then one independent
subagent review checked all 80: 70 clean, 10 flagged (9 answerability, 1 wording), none a near-duplicate,
missing operation or count mismatch. Of the 10, 7 were reworded (big-stripe-102, 104, 119, 125; big-k8s-110, 112,
126), 2 gained an equivalent (big-stripe-110 `GET /v1/balance/history`, big-stripe-119 `POST
/v1/customers/{customer}/bank_accounts/{id}/verify`; 119 was also reworded), and 2 (big-github-113, 121) kept
their deprecated gold operations by ruling, since no rule bars deprecated gold and six earlier github gold
operations are deprecated. Every disposition of that review is in `validation.jsonl` (source
`review-pag03`). Departures from the corpus method below: the near-duplicate check was token Jaccard 0.5, not
bge-small-en-v1.5 cosine 0.80; the answerability check was a subagent read of the document's operations, not the
`mistralai/mistral-small-2603` pick; and the seeded gold draw script is not committed, so the draw above is
described, not reproducible from the repository. Equivalence sets are empty except those two.

## w-guru: APIs.guru sample

**Population.** All 4,138 documents at the pinned commit were parsed with ruamel.yaml `typ="safe"`; 4,089 parsed as
OpenAPI 3.x or Swagger 2.0 (49 failed and were excluded). Population = parsed, at least one operation,
`info.x-preferred` not false, one document per (x-providerName, x-serviceName): 2,626 docs. Strata are rank-based
operation-count quartiles (sort by (operations, path), cut into 4 equal groups): Q1 1-3, Q2 3-9, Q3 9-27,
Q4 27-22,361 operations.

**Original draw.** Seed 20261109, `random.Random(seed).sample` over each quartile sorted by path, 13/13/12/12 docs.

**Licence audit and replacement (2026-11-09).** 20 of the 50 docs were removed with their 200 queries (19 had no
licence, 1 was AGPL). The 30 kept docs and their 300 queries are byte-for-byte unchanged (ids guru-01..guru-50 with
gaps). The 20 replacements (ids guru-51..guru-70) were drawn with:
- seed2 = 20261109 x 10 + 2 = 202611092; quota Q1 6, Q2 5, Q3 4, Q4 5 (the quartiles of the removed docs);
- candidates: population docs in that quartile, not among the original 50, whose provider is not azure.com,
  amazonaws.com or googleapis.com (already 13/8/6 of the kept 30), microsoft.com (same holder and source repo as
  Azure), github.com, stripe.com or kubernetes.io (already in w-big), and not the provider of a kept doc;
- order: candidates sorted by path, then `random.Random(f"{seed2}:Q{q}").shuffle`; walk the order, skip a provider
  already accepted in this round, accept a doc when its licence verifies, stop at the quota;
- a licence verifies if `info.license.name` names MIT, Apache-2.0, BSD, ISC, CC-BY (not SA/NC/ND) or CC0, or else
  an `x-origin` URL points to a GitHub repository whose LICENSE at a pinned HEAD commit is MIT, Apache-2.0,
  BSD-2/3-Clause, CC-BY-4.0 or CC0-1.0. Copyleft (GPL, AGPL, LGPL, MPL, EUPL), proprietary and unknown licences are
  rejected. 151 docs were examined and 131 rejected; the walk log is in `sample.json`.

**Query targets (same method for both draws, fixed before any text was written).** Per doc,
`random.Random(f"20261109:{doc}")` shuffles 5 llm + 5 human styles over 10 slots, picks 2 field-level slots and 1
two-operation slot (docs with at least 2 operations), and samples 10 target operations (without replacement when
the doc has at least 10). A field slot draws a field from the target operation's parameters and request/2xx-response
schema properties (local `$ref`s followed, percent-decoded, one nesting level); the gold pointer points where the
field is defined, which may be a shared component. A draw that lands on transport, signing or versioning
boilerplate (`X-Amz-*`, `api-version`, `subscriptionId`, `resourceGroupName`, Google system parameters such as
`key`, `fields`, `alt`, `access_token`, `uploadType`) is redrawn with `random.Random(f"20261109:{doc}:field:{slot}")`
from the non-boilerplate fields. The two-op slot's second operation shares the first one's first tag where possible.
Result: 358 single-operation, 100 field-level and 42 two-operation queries.

**Licence records.** `annotations/w-guru/licences.json` gives, per doc: licence, the statement it rests on, holder,
how the holder was determined, and the URL read (the document at the pinned APIs-guru commit for `info.license`, or
the x-origin repository's LICENSE at a pinned commit). For `info.license` cases the holder is the API provider
(`info.x-providerName`), because converted documents carry no copyright line.

**Caveats.** 8 docs have a single operation, so all 10 of their queries share one gold op. Some operations have no
summary or description, so those queries were written from paths, operationIds and schemas. Some seeded two-op pairs
are unrelated and are phrased as compound requests. Generic Azure list wrapper fields (`value`, `nextLink`) occur as
field targets.

## Expansion 2026-11-11 (w-guru and w-big)

Why: P1-retrieval decides on queries whose document has more than 10 operations (smaller documents return every
operation in the top 10), and the original sample had only 200 such queries. The expansion grows that decision set
to 600 queries over 40 documents and gives w-big its first queries, as a large-scale stratum.

- **20 new w-guru documents** (guru-71..guru-90): the original population, restricted to documents with 21 to 400
  operations, excluding the current and removed documents and the providers excluded by the replacement draw;
  seed3 = 202611113, candidates sorted by path then `random.Random(f"{seed3}:big20").shuffle`, walked with the
  replacement draw's licence rule until 20 verified (78 examined, 58 rejected). Record: `sample.json`
  `expansion_2026_11_11`. 2,823 operations. The 400-operation upper bound was the orchestrating agent's
  decision, not the user's: it keeps authoring per query feasible and leaves the very large range to w-big
  (612 to 1,272 operations per specification). It removed 11 of 348 candidates (the 337 left are in the
  record); the drawn documents reach 386 operations. It can be overturned by a new draw.
- **Slots, fixed before any text was written.** 10 more on each of the 20 documents with more than 10 operations
  (ids `-11..-20`, `random.Random(f"20261111:{doc}:v2")`, targets drawn first from operations not yet targeted); the
  original method for the new documents; 100 per w-big specification (`random.Random(f"20261111:big:{spec}")`, 50
  llm + 50 human, 20 field, 10 two-op), with per-specification boilerplate lists that exclude paging, envelope and
  transport fields.
- **Second author.** In every w-guru document, `random.Random(f"20261111:author:{doc}")` assigns 5 of the 10 new
  slots to `qwen/qwen3-235b-a22b-2507` (open weights; temperature 0.7) and 5 to Claude. The author is recorded in
  `query_meta.jsonl`; the second author's text is never edited. All w-big queries are Claude's.
- **Gold equivalence sets.** For each gold operation, the other operations of the same document that answer the
  query as written equally well: the same action on the same resource, differing only by scope, variant (alias,
  alternative path, watch) or representation; a watch variant counts only when the query asks to follow changes,
  as applied. Most sets are empty: w-guru 23 equivalents over 600 rows, w-big 85 over 380 (mostly Kubernetes
  versions and watch variants). verify requires exactly one row for every w-guru and w-big query on a
  document with more than 10 operations, and none for any other query.
- **Validation.** Near-duplicates: bge-small-en-v1.5 cosine of 0.80 or more within a document; pairs with the same
  gold were rewritten (Claude) or dropped (second author); pairs with different gold were kept. Answerability:
  `mistralai/mistral-small-2603`, which never saw the gold, picked up to 5 operations from the document's full
  list; a query was flagged when no gold operation or equivalent was among them, and every flag was reviewed.
  Each flagged query was reviewed by Claude, the authoring family, and kept, given an equivalent, rewritten
  (Claude-authored only) or dropped (second author only); kept flags and kept near-duplicate pairs are logged
  too. Outcome of the automated checks: 13 second-author queries dropped, 11 Claude queries rewritten, 2
  equivalents added; an equivalent proposed for guru-54-06 was not applied (its document has 2 operations,
  outside the rule); guru-63-03 kept and logged as known ambiguous. The original 500 queries were never changed.
- **Agent spot check.** An independent read-only review by Claude (no API calls) of a seeded, stratified sample
  of 100 (25 original, 20 new Claude, 20 new second-author, 35 w-big): 94 passed (95% Wilson interval 87.5 to
  97.2 percent). All six failures were second-author queries (fragments or ambiguous), which were dropped, and a
  screen of the remaining second-author queries dropped 5 more fragments: 24 second-author queries dropped in
  all. Their slots were refilled by Claude with the same gold, so every document keeps its 10 queries; a second
  read-only agent review of the 24 refills and the 11 rewrites passed 32 of 35 (95% Wilson 77.6 to 97.0
  percent) and the 3 failures were fixed. Rewrites and refills did not go back through the other-family
  answerability model; by the user's ruling (2026-11-11) the agent review stands in for that check. A final
  local near-duplicate check of the 35 (bge-small-en-v1.5, no API) found one same-gold pair, so refill
  guru-32-14 was reworded, and 8 different-gold pairs, which were kept and logged. Every disposition is in `validation.jsonl`. These are agent reviews, not human
  validation. Human-persona queries are flagged
  more often by design, because they avoid the specification's vocabulary.
- **Cost.** USD 0.31 logged (second author 0.02, validation 0.29), every call through OpenRouter with
  `data_collection: "deny"`; credit balance USD 7.97 before the first call. Only openly licensed documents
  were sent. The user had not permitted this spend; the credit is for experiment runs only, and later setup
  work uses free tiers or in-session agents.

The scripts, prompts, raw second-author replies, answerability picks and cost logs are in commit 3dd3bfc under
`eval/corpus/authoring/expansion-2026-11-11/`; the spot-check record is in commit f62caa2, the refills, their review and the merge script in commit ab32390, and the final near-duplicate check and
the merge script as last run in commit 6d50789. Neither is needed to rebuild the corpus.

## w-pm: Postman collections

20 Postman Collection v2.1 files from GitHub, permissive licences only, chosen by scanning about 640 candidate files
for nested folders, variables and collection/folder auth. Nested folders (depth >= 2) occur in 10 collections,
collection variables in 15, auth inherited from the collection in 15 and from a folder in 3 (Twitter API v2, acme
Keycloak, api_security), request-level `noauth` overrides in 3. **No collection has folder-level variables** (none
were found; the Postman app does not offer them although the v2.1 schema allows them). Only the Stripe collection
carries item ids.

Gold key: the item `id` if present, else the folder path plus request name joined by `/`, each segment escaped as
in RFC 6901 (`~` -> `~0`, `/` -> `~1`). Requests whose key is not unique in their collection (9 in 4 collections)
were excluded from target sampling. Targets: `random.Random(f"20261109:pm:{doc}")`, 5 llm + 5 human styles, one
two-request slot per collection, 10 targets; 180 single-request and 20 two-request queries; no gold pointers.

`auth_fixtures.json` gives the expected effective auth type and its origin (request, folder path, collection or
default) for all 1,762 requests in all 20 collections. Rule: request auth if set and not `inherit`; else the nearest
ancestor folder's auth that is set and not `inherit`; else the collection auth; else `noauth`. An explicit `noauth`
is a set value and stops inheritance; a missing auth object means inherit. Sources: Postman Learning Center, "Add API
authorization details to requests in Postman",
https://learning.postman.com/docs/sending-requests/authorization/specifying-authorization-details/ ("Requests
inherit auth from their parent by default, so the request uses the parent's auth details unless you select a
different auth type"; folders inherit likewise and can override with No Auth), and the reference implementation
postman-collection `Item#getAuth` (request auth, else `findInParents('auth')`, nearest first),
postmanlabs/postman-collection@42072b6c56ea9dc1c13406e974673151e8daa0b5 `lib/collection/item.js`.

The smartgic ovos-api LICENSE is MIT text under an "Apache 2.0 License" heading; it is recorded as "MIT text,
labelled Apache-2.0".

## How the queries were authored

For the original 700 w-guru and w-pm queries no LLM API was used: they were written by Claude (the coding agent that built the corpus),
in parallel sub-sessions of the same model. Each sub-session saw only the seeded brief for its slots (the target
operation's method, path, operationId, summary, description and parameters; for field slots, the field's name,
location, type, enum and description) and could look up the source document. Targets and gold were fixed before any
text was written and never changed by the authors. The 2026-11-11 expansion added a second author and automated
validation (above). No query has been validated by a human.

## Licence of the annotations

CC BY 4.0, credit "Sahil Shah" with a link to https://github.com/EpichilFire3/jsonrag. This covers the annotations
this project authored (queries, query metadata, sampling and licence records, auth fixtures, gold corrections). Files
derived from third-party sources keep those sources' licences, listed in `annotations/NOTICE`, and those notices travel
with the files.

## Validation

`verify.py` writes `data/VALIDATION.json`. On 2026-11-09: 421/421 files matched SHA256SUMS; every doc parsed (w-rest
2, w-soc 275, w-big 3, w-guru 50, w-pm 20); 3,617 gold ops checked, 0 missing; 100 gold pointers checked, 0
unresolved; auth fixtures for 20 collections / 1,762 requests equal the rule's output; 50 w-guru licence records,
all verified; 0 failures.

### w-pm collections

| doc | source | commit (date) | licence | holder | requests | depth | coll vars | coll auth | folders with auth |
|---|---|---|---|---|---|---|---|---|---|
| xdevplatform__Twitter-API-v2.postman_collection.json | https://github.com/xdevplatform/postman-twitter-api `Twitter API v2.postman_collection.json` | `cc4e5fec4121` (2021-11-09) | Apache-2.0 | Copyright 2020 @TwitterDev | 56 | 2 | 5 | bearer | 7 |
| thomasdarimont__acme.postman_collection.json | https://github.com/thomasdarimont/keycloak-project-example `tools/postman/acme.postman_collection.json` | `cde65d1d69ae` (2026-09-30) | Apache-2.0 | thomasdarimont (repository owner; LICENSE has no copyright line) | 38 | 3 | 0 | oauth2 | 2 |
| andifalk__api_security.postman_collection.json | https://github.com/andifalk/api-security `postman/api_security.postman_collection.json` | `e515ae2a4f4d` (2025-07-30) | Apache-2.0 | andifalk (repository owner; LICENSE has no copyright line) | 19 | 1 | 0 | oauth2 | 1 |
| stripe__StripeAPICollection.postman_collection.json | https://github.com/stripe/stripe-postman `StripeAPICollection.json` | `82e7a809ecb4` (2025-06-05) | MIT | Copyright (c) 2021 Stripe, Inc. | 457 | 1 | 2 | bearer | 0 |
| Adyen__ManagementService-v3.postman_collection.json | https://github.com/Adyen/adyen-postman `postman/ManagementService-v3.json` | `139774945bd7` (2026-11-04) | MIT | Copyright (c) 2023 Adyen | 190 | 2 | 4 | apikey | 0 |
| Adyen__CheckoutService-v72.postman_collection.json | https://github.com/Adyen/adyen-postman `postman/CheckoutService-v72.json` | `139774945bd7` (2026-11-04) | MIT | Copyright (c) 2023 Adyen | 60 | 2 | 3 | apikey | 0 |
| privateai__Limina-API-Cookbook.postman_collection.json | https://github.com/privateai/deid-examples `postman/Limina API Cookbook.postman_collection.json` | `d9c08b9d26ea` (2026-10-02) | MIT | Copyright (c) 2023 Private AI inc | 11 | 0 | 2 | apikey | 0 |
| Brightspace__Test-Data-Setup.postman_collection.json (upstream deleted) | https://github.com/Brightspace/Postman-Collections `Test Data Setup/Test Data Setup.postman_collection.json` | `57a6b4b6f70d` (2026-11-03) | Apache-2.0 | Brightspace (repository owner; LICENSE has no copyright line) | 47 | 2 | 28 | bearer | 0 |
| Brightspace__Data-Hub.postman_collection.json (upstream deleted) | https://github.com/Brightspace/Postman-Collections `Data Hub/Data Hub.postman_collection.json` | `57a6b4b6f70d` (2026-11-03) | Apache-2.0 | Brightspace (repository owner; LICENSE has no copyright line) | 13 | 2 | 12 | bearer | 0 |
| Brightspace__Notification-Settings.postman_collection.json (upstream deleted) | https://github.com/Brightspace/Postman-Collections `NotificationSettings/Notification Settings.postman_collection.json` | `57a6b4b6f70d` (2026-11-03) | Apache-2.0 | Brightspace (repository owner; LICENSE has no copyright line) | 18 | 1 | 13 | bearer | 0 |
| Krusty84__Teamcenter_REST_API.postman_collection.json | https://github.com/Krusty84/Teamcenter_REST_API `Teamcenter_REST_API.postman_collection.json` | `fa0e9b89eb0d` (2024-10-04) | MIT | Copyright (c) 2024 Krusty84 LeChat | 34 | 3 | 30 | - | 0 |
| SAP-samples__Master-Data.postman_collection.json | https://github.com/SAP-samples/byd-api-samples `Postman/Master Data.postman_collection.json` | `48a3e18b2af4` (2026-06-02) | Apache-2.0 | SAP-samples (repository owner; LICENSE has no copyright line) | 177 | 2 | 0 | basic | 0 |
| SAP-samples__Sales-and-Commerce-Scenarios.postman_collection.json | https://github.com/SAP-samples/byd-api-samples `Postman/Sales and Commerce Scenarios.postman_collection.json` | `48a3e18b2af4` (2026-06-02) | Apache-2.0 | SAP-samples (repository owner; LICENSE has no copyright line) | 160 | 2 | 0 | basic | 0 |
| binance__Binance-Derivatives-Trading-USDS-Futures-API.postman_collection.json | https://github.com/binance/binance-api-postman `collections/Binance Derivatives Trading USDS Futures API.json` | `2dbd378be100` (2026-10-27) | MIT | Copyright (c) 2020 Binance | 95 | 1 | 3 | - | 0 |
| binance__Binance-Wallet-API.postman_collection.json | https://github.com/binance/binance-api-postman `collections/Binance Wallet API.json` | `2dbd378be100` (2026-10-27) | MIT | Copyright (c) 2020 Binance | 50 | 1 | 1 | - | 0 |
| decodableco__decodable-apis.postman_collection.json | https://github.com/decodableco/examples `postman/decodable-apis.postman_collection.json` | `decae7a30dd7` (2025-06-20) | Apache-2.0 | decodableco (repository owner; LICENSE has no copyright line) | 18 | 1 | 9 | oauth2 | 0 |
| aweber__Get-Clicks.postman_collection.json | https://github.com/aweber/public-api-examples `postman/Get Clicks.postman_collection.json` | `c28945cb4198` (2021-12-21) | BSD-3-Clause | Copyright 2018, AWeber Communications. | 10 | 1 | 1 | oauth2 | 0 |
| smartgic__collection.postman_collection.json | https://github.com/smartgic/ovos-api `postman/collection.json` | `2e1ea834db69` (2024-05-31) | MIT text, labelled Apache-2.0 | Copyright (c) 2024 Smart'Gic | 18 | 1 | 7 | bearer | 0 |
| Road511__road511.postman_collection.json | https://github.com/Road511/road511-examples `postman/road511.postman_collection.json` | `ea39e7ce3cd8` (2026-09-29) | MIT | Copyright (c) 2026 Road511 | 15 | 1 | 3 | apikey | 0 |
| oracle__oracle-hospitality-property-workflows.postman_collection.json | https://github.com/oracle/hospitality-api-docs `postman-collections/property/oracle-hospitality-property-workflows.postman_collection.json` | `238d886806b8` (2026-10-19) | UPL-1.0 | Copyright (c) 2021, 2026 Oracle and/or its affiliates. | 276 | 2 | 0 | - | 0 |

### w-guru documents

| # | Q | ops | doc | status | licence | holder | licence statement read at |
|---|---|---|---|---|---|---|---|
| 1 | Q1 | 1 | adyen.com__TestCardService__1__openapi.yaml | original draw | MIT | Copyright (c) 2017 Adyen bv | https://raw.githubusercontent.com/Adyen/adyen-openapi/e7986c7dad1253fed107c4e7b90716497165b86d/LICENSE |
| 2 | Q1 | 1 | amazonaws.com__entitlement.marketplace__2017-01-11__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/entitlement.marketplace/2017-01-11/openapi.yaml |
| 8 | Q1 | 1 | azure.com__azurestack-AzureStack__2017-06-01__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 9 | Q1 | 1 | azure.com__sql-TdeCertificates__2017-10-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 10 | Q1 | 2 | cybertaxonomy.eu__1.0__swagger.yaml | original draw | MPL-2.0 | cybertaxonomy.eu (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/cybertaxonomy.eu/1.0/swagger.yaml |
| 11 | Q1 | 1 | googleapis.com__driveactivity__v2__openapi.yaml | original draw | CC-BY 3.0 | googleapis.com (API provider, info.x-providerName; info.contact.name: 'Google') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/googleapis.com/driveactivity/v2/openapi.yaml |
| 13 | Q1 | 1 | twilio.com__twilio_flex_v2__1.55.0__openapi.yaml | original draw | Apache-2.0 | twilio.com (API provider, info.x-providerName; info.contact.name: 'Twilio Support') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/twilio.com/twilio_flex_v2/1.55.0/openapi.yaml |
| 14 | Q2 | 4 | azure.com__azsadmin-ProductSecret__2019-01-01__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 15 | Q2 | 7 | azure.com__mediaservices-Assets__2018-06-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 16 | Q2 | 8 | azure.com__mixedreality-spatial-anchors__2019-12-02-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 17 | Q2 | 7 | azure.com__sql-managedInstances__2018-06-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 18 | Q2 | 7 | azure.com__streamanalytics-functions__2016-03-01__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 21 | Q2 | 8 | googleapis.com__datapipelines__v1__openapi.yaml | original draw | CC-BY 3.0 | googleapis.com (API provider, info.x-providerName; info.contact.name: 'Google') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/googleapis.com/datapipelines/v1/openapi.yaml |
| 22 | Q2 | 3 | googleapis.com__iap__v1beta1__openapi.yaml | original draw | CC-BY 3.0 | googleapis.com (API provider, info.x-providerName; info.contact.name: 'Google') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/googleapis.com/iap/v1beta1/openapi.yaml |
| 23 | Q2 | 5 | googleapis.com__language__v2__openapi.yaml | original draw | CC-BY 3.0 | googleapis.com (API provider, info.x-providerName; info.contact.name: 'Google') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/googleapis.com/language/v2/openapi.yaml |
| 27 | Q3 | 10 | amazonaws.com__rbin__2021-06-15__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/rbin/2021-06-15/openapi.yaml |
| 28 | Q3 | 10 | azure.com__apimanagement-apimgroups__2019-12-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 29 | Q3 | 18 | azure.com__containerregistry-containerregistry_build__2019-06-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 30 | Q3 | 10 | azure.com__machinelearningcompute-machineLearningCompute__2017-08-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 31 | Q3 | 20 | azure.com__machinelearningservices-machineLearningServices__2019-06-01__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 32 | Q3 | 12 | azure.com__signalr__2018-10-01__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 35 | Q3 | 11 | googleapis.com__assuredworkloads__v1beta1__openapi.yaml | original draw | CC-BY 3.0 | googleapis.com (API provider, info.x-providerName; info.contact.name: 'Google') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/googleapis.com/assuredworkloads/v1beta1/openapi.yaml |
| 36 | Q3 | 14 | googleapis.com__workloadmanager__v1__openapi.yaml | original draw | CC-BY 3.0 | googleapis.com (API provider, info.x-providerName; info.contact.name: 'Google') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/googleapis.com/workloadmanager/v1/openapi.yaml |
| 39 | Q4 | 67 | amazonaws.com__ds__2015-04-16__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/ds/2015-04-16/openapi.yaml |
| 40 | Q4 | 104 | amazonaws.com__gamelift__2015-10-01__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/gamelift/2015-10-01/openapi.yaml |
| 41 | Q4 | 122 | amazonaws.com__pinpoint__2016-12-01__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/pinpoint/2016-12-01/openapi.yaml |
| 42 | Q4 | 40 | amazonaws.com__redshift-serverless__2021-04-21__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/redshift-serverless/2021-04-21/openapi.yaml |
| 43 | Q4 | 81 | amazonaws.com__waf-regional__2016-11-28__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/waf-regional/2016-11-28/openapi.yaml |
| 44 | Q4 | 30 | amazonaws.com__xray__2016-04-12__openapi.yaml | original draw | Apache-2.0 | amazonaws.com (API provider, info.x-providerName; info.contact.name: 'Mike Ralphson') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/amazonaws.com/xray/2016-04-12/openapi.yaml |
| 45 | Q4 | 32 | azure.com__iothub__2019-07-01-preview__swagger.yaml | original draw | MIT | Copyright (c) 2017 Microsoft | https://raw.githubusercontent.com/Azure/azure-rest-api-specs/806490ed8ea740841a39f8f9cd907c6a5e113ee0/LICENSE |
| 51 | Q1 | 2 | bintable.com__1.0.0-oas3__openapi.yaml | replacement | Apache-2.0 | bintable.com (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/bintable.com/1.0.0-oas3/openapi.yaml |
| 52 | Q1 | 2 | openfigi.com__1.4.0__openapi.yaml | replacement | Apache-2.0 | openfigi.com (API provider, info.x-providerName; info.contact.name: 'OpenFIGI API Support') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/openfigi.com/1.4.0/openapi.yaml |
| 53 | Q1 | 1 | amadeus.com__amadeus-trip-purpose-prediction__1.1.4__swagger.yaml | replacement | MIT | Copyright (c) 2017 Amadeus IT Group SA | https://raw.githubusercontent.com/amadeus4dev/amadeus-open-api-specification/d64e4c75f6f1a352824cddead504b3d582bc1b53/LICENSE |
| 54 | Q1 | 2 | codesearch.debian.net__1.4.0__openapi.yaml | replacement | Apache-2.0 | codesearch.debian.net (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/codesearch.debian.net/1.4.0/openapi.yaml |
| 55 | Q1 | 2 | bethmardutho.org__1.0.0__swagger.yaml | replacement | Apache-2.0 | bethmardutho.org (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/bethmardutho.org/1.0.0/swagger.yaml |
| 56 | Q1 | 1 | sheetlabs.com__vedic-society__1.2__swagger.yaml | replacement | MIT | sheetlabs.com (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/sheetlabs.com/vedic-society/1.2/swagger.yaml |
| 57 | Q2 | 4 | byautomata.io__1.0.1__openapi.yaml | replacement | Apache-2.0 | byautomata.io (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/byautomata.io/1.0.1/openapi.yaml |
| 58 | Q2 | 6 | carbone.io__1.2.0__openapi.yaml | replacement | Apache-2.0 | carbone.io (API provider, info.x-providerName; info.contact.name: 'Carbone Support') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/carbone.io/1.2.0/openapi.yaml |
| 59 | Q2 | 7 | apideck.com__ecommerce__10.0.0__openapi.yaml | replacement | Apache-2.0 | apideck.com (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/apideck.com/ecommerce/10.0.0/openapi.yaml |
| 60 | Q2 | 4 | eos.local__1.0.0__openapi.yaml | replacement | MIT | eos.local (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/eos.local/1.0.0/openapi.yaml |
| 61 | Q2 | 3 | deutschebahn.com__fasta__2.1__swagger.yaml | replacement | CC-BY 4.0 | deutschebahn.com (API provider, info.x-providerName; info.contact.name: 'Michael Binzen') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/deutschebahn.com/fasta/2.1/swagger.yaml |
| 62 | Q3 | 9 | skynewz-api-fortnite.herokuapp.com__3.1.5__swagger.yaml | replacement | MIT | Copyright (c) 2018 Quentin LEMAIRE | https://raw.githubusercontent.com/SkYNewZ/rest-fornite-api/6a82fc9abe2394f9e551f8c2994d61123344533f/LICENSE |
| 63 | Q3 | 14 | patrowl.local__1.0.0__openapi.yaml | replacement | Apache-2.0 | patrowl.local (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/patrowl.local/1.0.0/openapi.yaml |
| 64 | Q3 | 26 | ptv.vic.gov.au__v3__openapi.yaml | replacement | CC-BY 4.0 | ptv.vic.gov.au (API provider, info.x-providerName; info.contact.name: 'Public Transport Victoria') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/ptv.vic.gov.au/v3/openapi.yaml |
| 65 | Q3 | 16 | healthcare.gov__1.0.0__openapi.yaml | replacement | MIT | Copyright (c) 2016 Ivan Goncharov | https://raw.githubusercontent.com/APIs-guru/unofficial_openapi_specs/4c18c8f00279ffecb90c1439da0a1d8b8dc090b1/LICENSE |
| 66 | Q4 | 41 | conjur.local__5.3.0__openapi.yaml | replacement | Apache-2.0 | conjur.local (API provider, info.x-providerName; info.contact.name: None) | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/conjur.local/5.3.0/openapi.yaml |
| 67 | Q4 | 29 | xero.com__xero-payroll-au__2.9.4__openapi.yaml | replacement | MIT | xero.com (API provider, info.x-providerName; info.contact.name: 'Xero Platform Team') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/xero.com/xero-payroll-au/2.9.4/openapi.yaml |
| 68 | Q4 | 73 | apache.org__airflow__2.5.3__openapi.yaml | replacement | Apache-2.0 | apache.org (API provider, info.x-providerName; info.contact.name: 'Apache Software Foundation') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/apache.org/airflow/2.5.3/openapi.yaml |
| 69 | Q4 | 47 | dnd5eapi.co__0.1__openapi.yaml | replacement | MIT | dnd5eapi.co (API provider, info.x-providerName; info.contact.name: '5eBits') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/dnd5eapi.co/0.1/openapi.yaml |
| 70 | Q4 | 77 | intellifi.nl__2.23.4+0.gb463b49.dirty__openapi.yaml | replacement | MIT | intellifi.nl (API provider, info.x-providerName; info.contact.name: 'Support') | https://raw.githubusercontent.com/APIs-guru/openapi-directory/f04b8d0bcd39c52e1cf3ad7a5fe744709832ae49/APIs/intellifi.nl/2.23.4+0.gb463b49.dirty/openapi.yaml |
