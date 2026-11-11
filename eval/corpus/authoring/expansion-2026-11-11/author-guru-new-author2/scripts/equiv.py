"""Write gold_equiv.jsonl and reasons.jsonl for the guru_new author2 batch. The equivalents were decided by
hand (by the orchestrating agent, not the authoring model) by checking each document's operation list
(scripts/oplist.py, scripts/candidates.py) against each query as written, under AUTHORING.md's rule and
the clarifications in equiv-existing/rule.md."""
import json, os
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V3 = "(b) variant: the deprecated v3 alias ('Use v4 instead') of the same operation, with the same summary, "
ADD = {
    "guru-77-05": {0: [("PATCH", "/authentication/authkey",
        "(b) variant: auth_authkey_patch has the same summary ('Compromise auth key'), description, parameters "
        "(auth_key, comments) and responses as the deprecated PATCH /authkey; it is the same operation under "
        "its current path, and Q names neither path.")]},
    "guru-77-08": {0: [("POST", "/authentication/appkey",
        "(b) variant: auth_appkey_post is the current path of the deprecated POST /appkey, with the same summary, "
        "description and parameters, including supportsYubikey in the same role (query parameter of the app "
        "key request), so the asked field is exposed identically.")]},
    "guru-81-07": {0: [("GET", "/v3/payees/payors/{payorId}/invitationStatus",
        V3 + "the same filters Q asks for (payeeId, invitationStatus) and the same pagination (page, pageSize); "
        "Q names no API version.")]},
    "guru-81-08": {0: [("GET", "/v3/paymentaudit/payouts",
        V3 + "listing a payor's payouts; it takes payorId as the same query parameter in the same role, and Q "
        "(what the payor ID means when listing payouts) names no version.")]},
    "guru-81-10": {
        0: [("POST", "/v3/payees/{payeeId}/invite",
            V3 + "description and request (payor id in the body) for resending a payee invite; Q names no version.")],
        1: [("GET", "/v3/payees/batch/{batchId}",
            V3 + "description and batchId parameter for querying a payee batch's status; Q names no version.")]},
    "guru-86-10": {0: [("POST", "/{username}/feeds/{feed_key}/data/batch",
        "(a) scope: batchCreateData creates multiple data records in a feed addressed directly, while the gold "
        "addresses the same feed through its group; both take the same DataCollection body and return the same "
        "DataResponse array, so the asked field 'expiration' has the same role, and Q names no group.")]},
}
with open(os.path.join(OUT, "queries.jsonl")) as f, \
        open(os.path.join(OUT, "gold_equiv.jsonl"), "w") as fe, open(os.path.join(OUT, "reasons.jsonl"), "w") as fr:
    for l in f:
        q = json.loads(l)
        add = ADD.get(q["id"], {})
        equiv = [[[m, p] for m, p, _ in add.get(i, [])] for i in range(len(q["gold_ops"]))]
        fe.write(json.dumps({"id": q["id"], "equiv": equiv}) + "\n")
        for i, items in sorted(add.items()):
            for m, p, why in items:
                fr.write(json.dumps({"id": q["id"], "gold": q["gold_ops"][i], "equiv": [m, p], "reason": why}) + "\n")
print("done")
