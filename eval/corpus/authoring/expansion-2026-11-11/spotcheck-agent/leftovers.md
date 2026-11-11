# Leftovers: guru-63-03 and the original near-duplicate pairs (ticket #12)

Agent review (Claude), read-only. Originals are never changed (phase 0 ran on them), so every ruling here is
report-only.

## guru-63-03 (patrowl.local, human, op, gold GET /test)

Query: "I just installed the scanning engine. Is there a simple page I can open to make sure it responds at all?"

**Ruling: flag (ambiguous). Keep the query, do not add an equivalent.**

- The spec gives `/test` only "Test page / Return test page" and `/liveness` only "Liveness page / Return liveness
  page". Both return a bare 200 and nothing else; nothing in the document makes `/test` the better answer to
  "make sure it responds at all". If anything, "responds at all" is what a liveness check is for. `GET /` (index
  page) fits too.
- The same document has guru-63-17 ("verify it's still alive and responding", gold `/liveness`). The two queries
  ask for nearly the same thing and have different golds, so a retriever that ranks `/liveness` first for
  guru-63-03 gets scored as wrong for an answer that is just as good.
- An equivalent does not fix this under AUTHORING.md: `/liveness` is a separate resource, not a scope, variant or
  representation of `/test`.
- Impact is small: patrowl has 14 operations, so the query is in the P1 decision set (>10 ops), but it is one query.
  Suggest recording it as a known ambiguous original (caveat or per-query exclusion list) rather than editing it.

## Original near-duplicate pairs (same gold, cosine >= 0.85, both author "existing")

Source: `validate-guru/neardup.jsonl`, 21 rows. **None of the 21 can affect the P1 decision**: every pair is on a
document with at most 10 operations (4 single-operation docs, plus docs with 2, 4, 7 and 8 operations), where
retrieval returns every operation in the top 10 anyway. What duplicates cost is double weight and less diversity
in per-document averages.

Summary: **flag 13** (the same request, with the same information need), **keep 8** (same gold but a different
need, or a different style).

### A. Single-operation documents (15 pairs): by design, all 10 queries share one gold

eval/corpus/README.md, w-guru "Caveats". Shared gold is expected here, so I flag only pairs that also ask for the
same thing.

guru-02 (AWS Marketplace Entitlement, GetEntitlements)
- 02-02 / 02-09 (0.892): **keep**. Filter by customer identifier vs filter by product dimension: different facets of
  the Filter field.
- 02-04 / 02-05 (0.863): **flag**. Both ask how to page with NextToken. 02-04 is labelled `field` and 02-05 `op`,
  but the need is identical.

guru-08 (Azure Stack bridge, Operations_List)
- 08-01 / 08-10 (0.871): **flag**. Both are human queries asking "what can this bridge do, is there a list".
- 08-03 / 08-10 (0.861): **flag**. Same request. 08-03 only adds "with descriptions".
- 08-04 / 08-09 (0.854): **flag**. Both are llm queries asking to list the provider's operations. 08-09 only adds
  display name and description.
- 08-05 / 08-10 (0.860): **keep**. 08-05 is llm and also asks which api-version the call needs.

guru-09 (Azure SQL TDE certificates, TdeCertificates_Create)
- 09-01 / 09-04 (0.897): **flag**. Both are llm queries to create or add a TDE certificate on a server. 09-04 only
  adds the purpose.
- 09-05 / 09-06 (0.862), 09-05 / 09-07 (0.891), 09-05 / 09-08 (0.870), 09-06 / 09-07 (0.874),
  09-07 / 09-08 (0.854): **flag, as one cluster**. 09-05, 06, 07 and 08 are four human paraphrases of "put our
  certificate on the Azure SQL server". Only the motive changes (migration restore, auditors, backup copy, BYOK).
- 09-02 / 09-06 (0.855), 09-02 / 09-08 (0.864): **keep**. 09-02 is llm and asks about the private-key blob and
  password, so its style and detail differ.

guru-13 (Twilio Flex v2, CreateWebChannel)
- 13-05 / 13-07 (0.866): **keep**. One asks about request input (AddressSid), the other about response output
  (conversation_sid).

### B. Small multi-operation documents (6 pairs)

- guru-15-07 / 15-08 (0.864, Media Services assets, 7 ops): **keep**. An op query to get the keys vs a field query on
  `storageEncryptionKey`.
- guru-16-01 / 16-04 (0.912, Spatial Anchors, 8 ops): **flag**. Both are llm `field` queries on the same pointer
  (`SpatialAnchorsAccountPage/nextLink`) asking how nextLink paging works. This is the strongest duplicate in the
  set: same gold and same pointer.
- guru-51-01 / 51-06 (0.896, bintable, 2 ops): **flag**. Both are llm queries asking for the account balance and
  key-credit expiry from `/balance`.
- guru-54-01 / 54-03 (0.860, Debian Code Search, 2 ops): **keep**. A field query on the per-package `results` array
  vs an op query on how to search per package.
- guru-54-04 / 54-09 (0.872, Debian Code Search, 2 ops): **keep**. Running a regexp search vs what `literal`
  match_mode does: different needs.
- guru-60-06 / 60-09 (0.883, EOS, 4 ops): **flag**. Both are llm queries asking to make the node connect to a peer
  via `/net/connect`.

Three of the sampled originals belong to these pairs: guru-08-01, guru-09-08 and guru-54-03. Each passed on its
own merits.
