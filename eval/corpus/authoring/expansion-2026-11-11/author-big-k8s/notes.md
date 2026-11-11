# big_k8s authoring notes (ticket #12)

Slots: 100 from `draw/briefs/big_k8s.jsonl`. Doc `w-big/kubernetes_swagger.json`, Swagger 2.0, 1,172 operations.
Author "claude" for every slot (briefs had `author: null`).

## How it was built

- `scripts/k8s_index.py` indexes the spec once into `scripts/ops.json` (method, path, operationId,
  description, tags, x-kubernetes-action, group/version/kind) and looks up an operation with its
  same-kind siblings (`op METHOD path`, `kind Kind [action]`, `grep regex`). Run with `python3 -I`.
- `scripts/build_outputs.py` holds every query, persona and equivalent, writes the four JSONL files
  and checks word counts, openers, brand rate, that every equivalent exists in the spec and is not a gold op.

## Counts

- Style x kind: human op 39, human field 9, human two-op 2; llm op 31, llm field 11, llm two-op 8.
- 39 of 100 slots have at least one equivalent, 54 equivalent rows in all (`reasons.jsonl`).
  By category: version 16, list-with-watch for a deprecated /watch/ list 11, list-with-watch for
  a single-object /watch/ 7, follow-changes variant in another version 10, field in same role
  (version 3, shared param 2), proxy alternative path 4, exec GET/POST 1.
- Brand: 18 queries say "Kubernetes" or carry a `*.k8s.io` group name.
- Openers: no three-word opener above 4 ("i want to" 4).

## How the K8s equivalence rules were applied

- Scope: when a query names the scope ("across all namespaces", "in one team's area", "in every
  team's area"), no other scope is added. Every list query names its scope, so no scope equivalents.
- Watch: a deprecated /watch/ endpoint and the list endpoint called with `watch=true` are equivalent only
  when the query asks to follow changes. For a single-object /watch/.../{name}, the list endpoint at the same
  scope is the equivalent (the spec's deprecation note says to filter it with fieldSelector). Plain list
  queries get no /watch/ equivalent.
- Versions: added only when the query names no version. llm queries that name a group/version
  (005, 009, 025, 028, 039, 041, 045, 047, 083, 095) get no cross-version equivalents.
- status, scale, resize, ephemeralcontainers, log, exec, eviction and proxy sub-resources are distinct
  from the object and from each other. Reading `/status` is not added as an equivalent for the
  field query on a claim's status (081), following the stated rule.
- PUT replace vs PATCH, list vs get, and deletecollection vs delete stay different actions.

## Judgment calls (worth a second look)

- 036, 056, 057, 100 (proxy): `.../proxy` with the `path` query parameter and `.../proxy/{path}` were added
  as alternative paths for the same connect action and HTTP method on the same object (both templates
  declare the `path` query parameter). Remove them if the reviewer reads the two templates as separate operations.
- 011 (field, node proxy `path` query param): `DELETE /api/v1/nodes/{name}/proxy/{path}` declares the same shared
  parameter (`#/parameters/path-1uBY7z8z`) in the same role, so it was added.
- 072 (exec): `GET .../exec` was added for `POST .../exec`. These are WebSocket and SPDY transports for one
  exec session, with the same parameters. This is the least certain addition.
- 047: the query says "core/v1 Events", so the events.k8s.io/v1 Event endpoints are left out.
- 019 and 086: autoscaling/v1 HPA endpoints are left out because the query mentions memory-based scaling,
  which v1 (targetCPUUtilizationPercentage only) cannot express.
- 069: "expression-based rules ... not the webhook kind" separates MutatingAdmissionPolicy from
  MutatingWebhookConfiguration. Five cross-version follow-changes equivalents were added.
- 053: the query says "the old single-list records ..., not the newer split-up ones" so that
  core Endpoints beats discovery EndpointSlices (a different kind, not equivalent).
- 098 / 031 (group-version discovery `GET /apis/<group>/v1/`): the query asks which object types the stable
  version offers, which points at the version's resource list rather than `/apis/<group>/` (version list).
  No equivalents.

## Flagged slots

- 046 (PATCH StorageVersion object): the useful content of StorageVersion lives in status, so a natural "edit"
  query would usually want the status call. The query asks to add a tag (metadata) without resending, which
  only the object PATCH serves.
- 099 (field `Status.status` in the deletecollection response): the field is generic meta/v1 Status, shared by
  hundreds of operations. The query names ServiceAccounts and the delete-all call so the gold stays the best
  answer, but retrieval may well land on another deletecollection op's Status.
- 008, 030, 050, 061 (field = `name` path parameter): an honest but thin field. Each query asks how to identify the
  object for that call.
