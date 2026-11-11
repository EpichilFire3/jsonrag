# Refill of 24 dropped second-author slots (ticket #12)

Author: claude. These slots come from `draw/briefs/refill.jsonl`, with `refill_of: author2`. Slot fields are unchanged. All queries were
written by hand, with no network or LLM calls. Documents were read from
`/home/sahil/projects/json-rag-wt12/eval/corpus/data/w-guru/`. They were parsed with ruamel.yaml typ="safe", run through
`uv run --offline --with ruamel.yaml python -I` from the local uv cache.

Counts: 13 llm, 11 human. 15 op, 5 field, 4 two-op. No three-word opener is used twice. 6 of 24 queries
name the product.

## Equivalents (1)

- guru-81-07: `GET /v3/payees/payors/{payorId}/invitationStatus` for the v4 gold. It is a deprecated versioned
  alias (b), marked "Use v4 instead", with the same parameters and the same row schema (invitationStatus,
  gracePeriodEndDate). The query names no version.

## Considered and rejected

- guru-75-01: `GET /service_offering_nodes` with a filter. The query names the offering, so this fails rule 1.
- guru-86-10: `batchCreateData` is the feed-without-group batch. The query names the group (rule 1).
  `createGroupData` writes to many feeds and `createGroupFeedData` writes one record, so both are different
  actions or cardinalities (rule 3).
- guru-79-08: `teamplayeronoffdetails` has the same parameters as the summary gold. The query asks for "a
  short summary", and the spec documents no response for either endpoint, so I did not add it (when in doubt,
  no).
- guru-79-07: `homepagev2` is another homepage leaders endpoint, but its selector is `StatType`, not a stat
  category. The query asks by category ("a category like rebounds"), so I did not add it.
- guru-73-04: list, create and replace also return Artifact.hash. Under rule 7 they are different actions,
  and the query says "after fetching one artifact".

## Flags

- guru-79-05 (llm): `/leaderstiles`, `/homepageleaders` and `/homepagev2` are undocumented and take the same
  parameters apart from the stat selector (`Stat`, `StatCategory`, `StatType`). Only two things single out
  the gold: the phrase "leader tiles", which is close to naming the path (the occasional allowance), and the
  `Stat` parameter name. This is the most honest query available.
- guru-79-07 (human): the gold is undocumented. "Front page" is what separates it from `/leagueleaders` and
  `/leaderstiles`, and some residual ambiguity with `homepagev2` remains (see above).
- guru-86-10 (human, field): the `expiration` field has no description in the spec, so the answer can only
  say that it is a string on each returned record. The query does point to the gold, which is batch upload to
  one feed in a group.
- guru-89-06 (human): `/shops/{id}/storefronts` has no response schema. "Shop front page" plus "ID number"
  separate it from `GET /shops/{slug}` (shop details), but a reader could still try the shop details first.
- guru-68-16 (human, field): the query asks what the run-settings block in the set-note reply is, and
  whether it could be changed. The spec's answer is that conf can be set only at creation, which keeps the
  question on the field in the setNote response rather than on how to set conf (the reason for the drop).

## Changes from the dropped versions

- Fragments and keyword lists (29-20, 36-12, 41-13, 44-16, 63-11, 67-20, 73-04, 75-01, 76-09, 81-07, 84-08,
  89-06) are now full requests that state the action.
- Sibling ambiguity: 42-15 avoids "backup" and "environment" and describes the namespace as the container of
  databases and admin login. 43-11 avoids "rule". 76-09 says "Pokémon type" to rule out `/energy-types`.
  83-05 asks for the Dockerfile and build history rather than vulnerabilities. 79-08 uses catch-and-shoot
  versus dribble tracking and on/off rather than combinations.
- Answerability: 64-16 and 65-14 name the operation's resource (alert categories, the state list). 68-16
  and 86-10 now point to their gold operations. 70-20 uses a warehouse persona who would add readers to a
  saved group.
- Near-duplicates: 29-20 (failed runs overnight, compared with 29-01's generic list) and 32-14 (reading the
  connection string without rotating, compared with 32-04's key listing) take different angles on the same
  gold.
