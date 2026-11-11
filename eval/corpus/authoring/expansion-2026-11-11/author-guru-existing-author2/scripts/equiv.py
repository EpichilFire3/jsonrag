"""Write gold_equiv.jsonl and reasons.jsonl. The equivalents below were decided by hand (by the
orchestrating agent, not the authoring model) by checking each document's operation list
(scripts/oplist.py) against each query as written, under AUTHORING.md's rule and clarifications."""
import json, os
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AML = "/subscriptions/{subscriptionId}/providers/Microsoft.MachineLearningServices/workspaces"
ADD = {
    # id: {gold_index: [(METHOD, path, reason)]}
    "guru-31-13": {0: [("GET", AML,
        "(a) scope: Workspaces_ListBySubscription returns the same WorkspaceListResult as "
        "Workspaces_ListByResourceGroup, so the asked field 'value' (the workspace list, paged through "
        "nextLink) has the same role; Q asks whether the returned workspace list is complete and names "
        "no resource group or subscription scope.")]},
    "guru-66-19": {1: [("GET", "/resources/{account}",
        "(b) variant: showResourcesForAccount lists the resources of one organization account, which "
        "is what GET /resources does for the token user's account (or an 'account' query parameter); "
        "both have the same summary and parameters. Q asks to list all resources 'in the account' "
        "without naming a kind, so the per-account path answers it equally well. showResourcesForKind "
        "is excluded because it narrows to one kind.")]},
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
