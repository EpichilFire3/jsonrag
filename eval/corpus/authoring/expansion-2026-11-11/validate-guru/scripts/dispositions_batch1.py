"""Manual dispositions for batch 1 (written after reading each flagged query, its gold and the model's
picks; and each near-duplicate pair that involves a new query). Writes ../dispositions.jsonl and adds a
`judgement` to each pair in ../neardup.jsonl. Batch 2 gets its own dispositions_batch2.py with the same shape.
python3 -I dispositions_batch1.py
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH1

SG = "/subscriptions/{subscriptionId}/resourceGroups/{resourceGroupName}/providers"
# answerability flags: id -> (disposition, reason, extra)
ANS = {
 # existing (keep / add-equiv / review only)
 "guru-01-06": ("keep", "1-operation document; the model returned no operations, the gold is the only answer", {}),
 "guru-22-04": ("keep", "who is allowed through = the access policy (getIamPolicy); testIamPermissions reports the caller's own permissions", {}),
 "guru-27-06": ("keep", "model picked a non-existent PATCH /tags/{resourceArn}; UntagResource is the right second op", {}),
 "guru-28-04": ("keep", "query says it is deleting a group; serviceName on Group_Delete is right, model picked list/get", {}),
 "guru-29-02": ("keep", "a one-time build job is a task run; Runs_Update patches a run (archive flag only), a different resource", {}),
 "guru-29-06": ("keep", "the user-given name belongs to the task run; a run's id is system-generated", {}),
 "guru-41-02": ("keep", "keeping the old wording as a backup is UpdateVoiceTemplate's create-new-version parameter; model picked create", {}),
 "guru-44-04": ("keep", "next chunk of recent sampling results = NextToken on GetSamplingStatisticSummaries; model picked GetSamplingTargets", {}),
 "guru-44-02": ("keep", "model invented POST /GetTimeSeriesServiceStatistics, i.e. it meant the gold; output-format miss", {}),
 "guru-54-06": ("add-equiv", "the query never says per package; /search's `query` parameter has the identical description, and per-package aggregation is a projection of the same search (rule c)",
                {"equiv": [["GET", "/search"]]}),
 "guru-55-03": ("keep", "dictionary entry = lexeme; root and categoryType are on /lexeme/{id}, not /word/{id}", {}),
 "guru-55-10": ("keep", "all forms of one dictionary word = the lexeme's words list; /word/{id} returns one form", {}),
 "guru-56-06": ("keep", "1-operation document; the model returned no operations", {}),
 "guru-56-07": ("keep", "1-operation document; the model returned no operations", {}),
 "guru-56-08": ("keep", "1-operation document; the model returned no operations", {}),
 "guru-60-02": ("keep", "all peers and their state = /net/connections; /net/status is one peer", {}),
 "guru-63-05": ("keep", "query names the index page; /info is a different page", {}),
 "guru-63-03": ("review", "'make sure it responds at all' fits /liveness as well as /test; separate pages, so not an equivalent, and the gold is not clearly the best answer", {}),
 "guru-64-01": ("keep", "'my train line' is one route; the model picked by-route-type and all disruptions", {}),
 "guru-64-05": ("keep", "query names no route type; Directions_ForDirectionAndType is narrower", {}),
 "guru-64-08": ("keep", "a route id in hand -> Routes_RouteFromId; the model picked the full list and search", {}),
 "guru-65-02": ("keep", "a help article answering a question is a question page; /{pageName} is a top-level page", {}),
 "guru-65-07": ("keep", "query asks for the English top-level page; the model picked the questions list", {}),
 "guru-66-03": ("keep", "company directory credentials = LDAP; the model picked plain authn", {}),
 "guru-67-05": ("keep", "query says 'when updating a pay run'; list vs get stays different for field queries (rule 7), so GET is not equivalent", {}),
 "guru-69-10": ("keep", "heavy armor training is a proficiency; the model picked equipment", {}),
 "guru-70-01": ("keep", "creating a subscription -> addSubscription; the model picked GET endpoints", {}),
 "guru-70-06": ("keep", "what the feed has been sending = subscription events; the model picked the subscription list", {}),
 # new, claude
 "guru-32-12": ("keep", "model picked a non-existent POST on the SignalR resource; the PUT create is right", {}),
 "guru-32-16": ("keep", "query says tearing down; SignalR_Delete is right, model picked checkNameAvailability", {}),
 "guru-36-16": ("keep", "model invented a path (/v1/{parent}/evaluations.executions.scannedResources.list) meaning the gold; output-format miss", {}),
 "guru-43-15": ("keep", "which addresses are on our block list needs GetIPSet; ListIPSets returns only names and ids", {}),
 "guru-45-12": ("keep", "query says after patching tags; the sku object of IotHubResource_Update, not the valid-SKU list", {}),
 "guru-63-19": ("keep", "query says after clearing one finished scan -> /clean/{scanId}; field has no description (author note)", {}),
 "guru-69-12": ("keep", "a named feature (Action Surge) -> /api/features/{index}; the model picked class and level lists", {}),
 "guru-70-19": ("keep", "query says after deleting a spot list; the model picked the list GET", {}),
 # new, second author (never rewritten)
 "guru-29-11": ("keep", "configuring a task run -> TaskRuns_Create's taskRunName; uses spec words (author difference)", {}),
 "guru-36-20": ("keep", "query names listing evaluations and the filter parameter; the model returned no operations", {}),
 "guru-40-18": ("keep", "server instance counts per fleet are DescribeFleetCapacity; utilization reports sessions and processes", {}),
 "guru-66-12": ("keep", "query names the certificate signing request; the model picked info/status", {}),
 "guru-66-15": ("keep", "add without removing anything = POST loadPolicy (append-only); PATCH updatePolicy can delete", {}),
 "guru-69-11": ("keep", "spellcasting at a given level sits on the class-level resource; the model's level-features pick is close but not the field's home", {}),
 "guru-64-16": ("drop", "every PTV operation takes the same signature parameter; nothing points to disruption modes, so the gold cannot be the best answer", {}),
 "guru-65-14": ("drop", "every healthcare.gov operation has mediaTypeExtension and the query says 'fetching pages', not states; also a near-duplicate of guru-65-03", {}),
 "guru-67-20": ("drop", "a verbless fragment; it does not say create, and GET /Employees/{EmployeeID} fits it as well", {}),
 "guru-68-16": ("drop", "asks how to set conf; the operation a reader needs is post_dag_run, not set_dag_run_note", {}),
}
# near-duplicate dispositions for new queries (pairs at cosine >= 0.80 with the same intent)
ND = {
 "guru-65-19": ("rewrite", "near-duplicate template of guru-65-05 (0.920) and guru-65-10 (0.886): only one noun differs",
                {"new_text": "Download all HealthCare.gov article entries at once for an offline search index.",
                 "new_text_max_cosine": 0.7348}),
 "guru-35-11": ("rewrite", "same gold as guru-35-02 at 0.883",
                {"new_text": "Change the human-readable name of an existing Assured Workload, and make the write conditional so it is rejected if the workload was modified after I read it.",
                 "new_text_max_cosine": 0.7712}),
 "guru-32-14": ("drop", "same gold and same request as guru-32-04 at 0.858 (access keys for a SignalR resource); second author, so not rewritten", {}),
 "guru-29-20": ("drop", "same gold and same request as guru-29-01 at 0.823, and a noun-phrase fragment; second author, so not rewritten", {}),
}
NEW_PAIR_KEEP = {  # same-gold new pairs judged keepable
 ("guru-29-03", "guru-29-17"): "same gold but a different style (human vs existing llm); kept, as the user prefers keeping second-author queries",
}

rows = [json.loads(l) for l in open(os.path.join(VDIR, "neardup.jsonl"))]
for r in rows:
    if r.get("batch"):
        continue
    pair = (r["a"], r["b"])
    tgt = r["proposal"]["target"]
    if tgt is None:
        r["judgement"] = ("review: same gold, likely the same request" if r["same_gold"] and r["cosine"] >= 0.85
                          else "review: same gold, different detail" if r["same_gold"]
                          else "related, different gold: a hard negative, not a duplicate")
    elif pair in NEW_PAIR_KEEP:
        r["judgement"] = "keep: " + NEW_PAIR_KEEP[pair]
    elif tgt in ND and (ND[tgt][0] != "drop" or r["same_gold"]):
        r["judgement"] = f"{ND[tgt][0]} {tgt}: {ND[tgt][1]}"
    elif tgt in ANS and ANS[tgt][0] == "drop":
        r["judgement"] = f"resolved: {tgt} is dropped on answerability"
    elif r["same_gold"]:
        r["judgement"] = "review: same gold"
    else:
        r["judgement"] = "no action: different gold, a hard negative rather than a duplicate"
with open(os.path.join(VDIR, "neardup.jsonl"), "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")

ans = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(VDIR, "answerability.jsonl"))}
flag = {k for k, v in ans.items() if v["flagged"] and v["set"] in BATCH1}
missing = flag - set(ANS)
extra = set(ANS) - flag
assert not missing and not extra, (missing, extra)
dp = os.path.join(VDIR, "dispositions.jsonl")
later = [l for l in open(dp) if json.loads(l).get("batch")] if os.path.exists(dp) else []
with open(dp, "w") as f:
    for qid, (d, why, x) in ANS.items():
        a = ans[qid]
        assert a["is_new"] or d in ("keep", "add-equiv", "review"), qid
        assert not (a["author"] == "author2" and d == "rewrite"), qid
        f.write(json.dumps({"id": qid, "source": "answerability", "set": a["set"], "author": a["author"],
                            "disposition": d, "reason": why, **x}) + "\n")
    for qid, (d, why, x) in ND.items():
        f.write(json.dumps({"id": qid, "source": "neardup", "disposition": d, "reason": why, **x}) + "\n")
    f.writelines(later)
print("dispositions written:", len(ANS) + len(ND))
