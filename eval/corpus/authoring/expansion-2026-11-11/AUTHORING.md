# Authoring guide for new evaluation queries (ticket #12)

Every authoring agent follows this guide. The slot briefs are fixed: never change a slot's id, doc,
style, kind, gold_ops or gold_pointer. You write only the query text, the persona (human style) and
the equivalence sets.

## Inputs

- One slot brief per line (JSONL), from `.research/json-rag/query-growth/draw/briefs/`.
- The source document, which you may read to understand the operation:
  `eval/corpus/data/<workload>/<doc>` in /home/sahil/projects/json-rag. It is read-only. Parse it with
  ruamel.yaml typ="safe" or json, and never execute it.

## Styles (same as the existing corpus; see eval/corpus/README.md "Query schema")

- `llm`: direct developer phrasing in the API's own vocabulary. It may name resources and concepts
  the spec uses. Name an operationId or paste a literal path only occasionally, at most about 1 in
  10 llm-style queries, as in the existing set.
- `human`: first invent a persona and a goal (one line, recorded), then write how that person would
  ask. Casual, no endpoint names, no API jargon, possibly indirect. Avoiding the spec's terminology
  is intended. Do not drift into the spec's words.

## Kinds

- `op`: the query is answered by calling the gold operation.
- `field`: the query asks about the specific field in the brief (what it means, what values it
  takes, whether it is required, its format). The gold pointer marks where the field is defined.
  Do not name the JSON pointer.
- `two-op`: one request that needs both gold operations. Phrase it as one natural task when the pair
  is related, or as a compound request when they are unrelated.

## Quality rules

- One query per slot, 6 to 45 words; human-style queries may run a little longer.
- Vary openers. No opener of three words may start more than 10 percent of your queries ("How do
  I" included).
- The query must be answerable from the document by the gold operation(s), and the gold must be the
  best answer. If the gold cannot answer any natural query (for example a deprecated stub), write the
  closest honest query and flag it in `notes`.
- Do not copy sentences from the operation's summary or description. Paraphrase.
- Do not mention the API's brand or product name in more than about half of the queries, so the
  query does not pick the document on its own.

## Equivalence sets (every slot on a document with more than 10 operations, and all W-BIG slots)

For each gold operation G, list the OTHER operations of the same document that answer the query as
written equally well. An operation E is equivalent when a competent developer, given only the query,
would be equally satisfied calling E instead of G, because E performs the same action on the same
resource and differs only by:
- (a) scope: namespaced vs cluster-wide, account vs organisation, or a per-user alias of the same
  resource;
- (b) variant: a deprecated or versioned alias, the same operation under an alternative path, or a
  watch/stream variant when the query does not ask for streaming;
- (c) representation: the same data in another format or projection, when the query does not specify
  one.

Not equivalent:
- a different action on the same resource (list vs get, get vs update);
- a sub-resource or parent resource;
- an operation that answers only part of the query;
- an operation that merely relates to it.

When in doubt, it is not equivalent. Write the query first, then check the document's operation list
for equivalents of that query as written.

## Outputs (in your own output directory only)

- `queries.jsonl`: keys in this order: `id`, `workload`, `doc`, `style`, `query`, `gold_ops`,
  `gold_pointer`. Copy every value from the brief except `query`.
- `query_meta.jsonl`: `id`, `kind`, `persona` (null for llm style), `author` (from the brief; "claude"
  when the brief has none).
- `gold_equiv.jsonl`: `id`, `equiv`, where equiv is a list parallel to gold_ops, each element a list of
  [METHOD, path], empty when none.
- `reasons.jsonl`: `{"id", "gold", "equiv", "reason"}` for every equivalent added.
- `notes.md`: flagged slots and anything unusual.

Do not edit any tracked file in the repository and do not commit.

## Rule clarifications (from the equivalence pass on the existing 200 queries; apply them too)

See `equiv-existing/rule.md` for examples. In short:
1. A scope variant counts only when the query does not name the scope.
2. PUT create-or-replace and PATCH are different actions.
3. Batch and single-item operations are not equivalent.
4. A generic path template counts only when its enum covers the gold path and the response schema is
   the same.
5. A projection that adds data counts; one that returns only secrets does not.
6. Pages or resources in another language are separate resources.
7. List vs get stays different for field-level queries.

Expect most sets to be empty: the existing 200 queries have 3 equivalents in all.
