# Gold equivalence rule, as applied to the existing w-guru queries

Ticket #12 ("Grow the P1 decision query set and add W-BIG queries"). Scope: the 200 queries in
`eval/corpus/annotations/w-guru/queries.jsonl` whose document has more than 10 operations by
`corpuslib.list_operations` (20 documents, 10 queries each). Outputs: `gold_equiv.jsonl` (one line
per query, `equiv` parallel to `gold_ops`) and `reasons.jsonl` (one line per equivalent added).

Result: 3 of 200 queries have an equivalent (guru-29-10, guru-64-07, guru-69-06), one equivalent each.

## The rule (quoted as given)

> An operation E is equivalent to gold operation G for query Q when a competent developer, given only Q,
> would be equally satisfied calling E instead of G, because E performs the same action on the same
> resource and differs only by:
> - (a) scope: namespaced vs cluster-wide, account vs organisation, or a per-user alias of the same resource;
> - (b) variant: a deprecated or versioned alias, the same operation under an alternative path, or a
>   watch/stream variant when Q does not ask for streaming;
> - (c) representation: the same data in another format or projection, when Q does not specify one.
>
> Not equivalent:
> - a different action on the same resource (list vs get, get vs update);
> - a sub-resource or parent resource;
> - an operation that answers only part of Q;
> - an operation that merely relates to Q.
>
> When in doubt, it is not equivalent. Most queries will have an empty set; that is expected. For
> field-level queries (gold_pointer not null), an operation is equivalent only if it also exposes the
> asked field in the same role.

## Clarifications made while applying it

1. **Scope counts only when Q leaves the scope open.** A broader or narrower scope variant is
   equivalent only if Q does not name the scope that G serves. If Q names it, the other scope answers
   only part of Q, or returns a superset the caller must filter.
   - Included: guru-64-07 asks about "the tram stop outside my café" and names no route, so
     `Departures_GetForStop` (all routes at the stop) is equivalent to `Departures_GetForStopAndRoute`.
   - Excluded: guru-31-03 asks for workspaces "across our whole Azure account", so
     `Workspaces_ListByResourceGroup` does not stand in for `Workspaces_ListBySubscription`. guru-32-08
     ("every realtime messaging service the client has") is the same case for SignalR. guru-64-01 names
     "my train line", so `Disruptions_GetAllDisruptions` does not stand in for the by-route call.

2. **PUT create-or-replace and PATCH update are different actions.** Azure `CreateOrUpdate` (PUT) is not
   equivalent to `Update` (PATCH), and the reverse also holds, even when PUT could make the same change
   (guru-31-06, guru-32-10, guru-45-05). Replace and partial update have different request contracts.

3. **Batch and single-item operations are not equivalent.** A batch operation differs by cardinality,
   which is none of (a), (b) or (c). Excluded: Pinpoint `UpdateEndpointsBatch` for `UpdateEndpoint`
   (guru-41-07), Airflow `updateTaskInstancesState` for the task-instance PATCH (guru-68-04), and
   GameLift `CreatePlayerSession` for `CreatePlayerSessions` (guru-40-08, which also answers only part
   of Q). Airflow `get_task_instances_batch` was also checked for guru-68-05. It cannot filter by
   dag_run_id, so it answers only part of Q.

4. **A generic path template that resolves to the same URL is "the same operation under an alternative
   path" (b),** provided the parameter enum covers the gold path, the response schema is the same and
   no parameter Q needs is lost. Included: guru-69-06, where `GET /api/{endpoint}` has `spells` in
   its endpoint enum, returns the same `APIReferenceList`, and states that the spells level and school
   filters apply. Excluded: healthcare.gov `GET /es/{pageName}` for `GET /es/{stateName}` (guru-65-06).
   The URL template is the same, but the spec returns `page`, not `statePage`, so by its own declaration
   it is a different resource.

5. **A projection that adds data to the same resource is a representation (c), but one that returns
   other data is not.** Included: guru-29-10 asks to see how a task is set up. `Tasks_GetDetails`
   returns the same task plus its secrets. The reverse is excluded: guru-29-08 explicitly asks for the
   secrets, so `Tasks_Get` answers only part. Secret-only calls (`listKeys` in Azure ML, SignalR and
   IoT Hub) return different data from the resource GET and are never equivalent to it.

6. **A localised page is a different resource, not a representation.** HealthCare.gov Spanish pages
   (`/es/...`) are separate documents, not another format of the English page. They are not added
   even for the field-level query guru-65-01, where `/es/blog/{pageName}` returns the same `blogPage`
   schema. The field condition is necessary, not sufficient, and the operation-level test fails.

7. **For field-level queries, list vs get stays a different action** even when the list returns the
   same item schema (for example Airflow `get_event_logs` against `get_event_log` for guru-68-03).

8. **Health and probe pages are different resources.** Patrowl `/liveness`, `/readiness`, `/` and
   `/test` all show that the engine is up, but each is its own resource. guru-63-03 (/test) and
   guru-63-08 (/readiness) get no equivalents ("merely relates").

## Where equivalents were considered and rejected most often

- Azure ARM documents (ACR, Azure ML, SignalR, IoT Hub): subscription vs resource-group lists, PUT vs
  PATCH, and resource GET vs listKeys.
- AWS JSON-protocol documents (Directory Service, GameLift, Pinpoint, Redshift Serverless, WAF Regional,
  X-Ray): one POST per action and no alias paths, so no equivalents. Only batch variants came up.
- PTV, healthcare.gov, dnd5eapi: overlapping path families. These produced two of the three equivalents.
