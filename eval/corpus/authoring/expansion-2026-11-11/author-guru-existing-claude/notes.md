# Notes: guru_existing, author "claude" (100 slots)

Briefs: `draw/briefs/guru_existing.jsonl`, lines with `"author": "claude"` (20 documents, 5 slots each).
All 20 documents have more than 10 operations, so every slot has an equivalence set.

## Counts

- Style x kind: human op 40, human field 11, human two-op 1, llm op 37, llm field 6, llm two-op 5.
- Equivalents: 0 of 100 slots. `reasons.jsonl` is empty.
- Openers: every three-word opener is used once (max 1 of 100). First words: "I" 7, "We" 6, "Our" 6,
  "List" 5. Two-word: "Create a", "Get the", "List all" 3 each.
- Brand or product name in the query: 23 of 100.

## Equivalents considered and rejected

- guru-40-14 (DescribeFleetLocationUtilization): DescribeFleetUtilization was rejected. The query names a
  location (Tokyo), and the fleet-wide call covers only the home Region (rule 1).
- guru-41-12 (GetBaiduChannel): GetChannels was rejected. It is the parent aggregate across all channels
  and answers only part of "how it's set up".
- guru-41-19 (UpdateSegment, PUT): CreateSegment (POST /segments) has the same "creates or updates"
  description, but it takes no segment id, so it cannot change the existing audience the query names.
  This is a different action.
- guru-32-18 (SignalR_ListBySubscription): ListByResourceGroup was rejected. The query says "in any group".
- guru-64-18 / guru-64-19: Runs_ForRun and Directions_ForDirection were rejected. The queries name the route
  type (train, tram), so the all-types variants are not equivalent (rule 1).
- guru-65-17 (/es/glossary/{pageName}): `/es/{pageName}` was rejected because it returns `page`, not
  `glossaryPage` (rule 4). English `/glossary/{pageName}` was rejected under rule 6.
- guru-65-20 (glossaryPage.path): `/es/glossary/{pageName}` returns the same schema, but it is a localised
  resource (rule 6).
- guru-66-14 / guru-66-18 (getAPIKey, getAccessToken): the LDAP and cloud authenticator variants need
  different credentials. They are different authenticators, not aliases.
- guru-69-13 (/classes/{index}/features): the per-level features call answers only part of the query.
- guru-70-13 (SpotSetBase.spot_id on GET /spotsets): GET /spots/{id}/sets is a per-spot narrowing. The
  query asks for "the full list".
- guru-63-14 / guru-63-16: the Patrowl readiness, liveness, index, info and test pages are separate
  resources (rule 8).

## Flags

- guru-63-19 (ApiResponse.page) and guru-65-20 (glossaryPage.path): the spec gives no description for
  either field, so the document answers the question only through the field name and the schema context.
- guru-63-16 (GET /, index page): the operation does little beyond returning status/page. The query was
  written to fit that and is honest, but thin.
- Near-duplicates of existing queries (same gold, different wording):
  - guru-65-16 vs guru-65-04 (topics list);
  - guru-65-19 vs the register of guru-65-05 and guru-65-10 (list endpoints);
  - guru-35-11 vs guru-35-02 (workload patch). guru-35-11 uses display name plus etag concurrency
    instead of labels plus updateMask.
- guru-42-18: the brief's field description is empty. The schema's allOf carries "The ARN of the resource
  to tag", and the query relies on that.
