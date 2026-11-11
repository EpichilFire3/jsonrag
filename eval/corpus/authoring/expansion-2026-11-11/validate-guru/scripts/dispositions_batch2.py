"""Manual dispositions for batch 2 (the 200 queries on the 20 new documents). Appends rows with
"batch": 2 to ../dispositions.jsonl (replacing earlier batch-2 rows) and adds a `judgement` to the
batch-2 pairs in ../neardup.jsonl. python3 -I dispositions_batch2.py"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import VDIR, BATCH2

ANS = {
 # claude
 "guru-71-06": ("keep", "a shareable link (GET filter) plus a large batch (POST filter) is what the query asks; the model picked target lookups", {}),
 "guru-72-04": ("keep", "a curated showcase put together from others' photos is a gallery; albums (photosets) hold the owner's own photos", {}),
 "guru-73-05": ("keep", "adding a new release -> versionId on CreateApiVersion; the model picked list calls", {}),
 "guru-76-08": ("keep", "cards by legality letter = /regulation-marks/{regulation-mark}; the model picked a single card", {}),
 "guru-76-05": ("keep", "pulling back to the bench = retreat cost -> /retreats; the model picked /hp", {}),
 "guru-79-03": ("keep", "two players head to head = /playervsplayer; /playersvsplayers compares groups", {}),
 "guru-80-10": ("keep", "query says request cancellation; DELETE (and its listed equivalent) is right, the model picked get/edit", {}),
 "guru-85-04": ("keep", "query names fetching customer persons' internal IDs and updatedSince; the model returned no operations", {}),
 "guru-81-06": ("keep", "query names filtering funding accounts by country; the model returned no operations", {}),
 "guru-82-02": ("keep", "tools for one language pair = /transform/list/pair/{from}/{to}/; the model picked neighbours", {}),
 "guru-83-04": ("keep", "query asks for the tar.gz archive upload, which only the deprecated route takes (author note); /imports/images is a Syft import", {}),
 "guru-84-03": ("keep", "a monthly report of end-of-call feedback is the dashboard client-feedback list; per-meeting satisfaction is narrower", {}),
 "guru-87-03": ("keep", "a single tagged item's record is the GUID; low confidence, the ID4n record is close", {}),
 "guru-89-08": ("keep", "where one webhook sends = GET the registration by id; the model picked the list", {}),
 "guru-90-03": ("keep", "an area that groups racks is a rack group; the model picked rack roles", {}),
 "guru-90-07": ("keep", "removing a cabinet -> dcim_racks_delete's id; the model picked list/read", {}),
 "guru-80-05": ("rewrite", "'hand over that paperwork' also fits creating a number-order document; say the document is uploaded and must be attached to the one number",
                {"new_text": "I'm buying a phone number in Germany and that one number is stuck waiting on proof of a local address. I've already uploaded the document; how do I attach it to just that number on my order?",
                 "new_text_max_cosine": 0.7335}),
 "guru-85-01": ("rewrite", "XTRF has no job custom fields and 'job' reads as a task (the model's pick); name the project",
                {"new_text": "We keep a few extra details on every client project, like the cost centre and campaign name. How do I change all of those extra details on one project in a single go?",
                 "new_text_max_cosine": 0.694}),
 "guru-87-02": ("rewrite", "'register ... as a new member' points to user registration; say the login exists and the company is what must be created",
                {"new_text": "We're a small furniture maker starting to put trackable codes on our chairs. I already have a login; how do I set up our company itself on the tagging platform so codes can belong to it?",
                 "new_text_max_cosine": 0.686}),
 # second author
 "guru-71-08": ("keep", "the model invented /platform/public/evidence/{id}, meaning the gold (id is a query parameter); output-format miss", {}),
 "guru-73-03": ("keep", "'details of a particular API spec' = GetApiSpec; the model picked the spec contents", {}),
 "guru-77-08": ("keep", "query names requesting a new app key; the model picked OTP verification", {}),
 "guru-80-07": ("keep", "how many I can order, with shipping, before confirming = the order preview; the model picked addresses", {}),
 "guru-80-09": ("keep", "query names the comments list's filter parameter; the model returned no operations", {}),
 "guru-82-01": ("keep", "the model picked the gold path filled in but without {day}; also 'biggest changes in size' could mean absolute bytes", {}),
 "guru-85-10": ("keep", "clients with their names and IDs = GET /customers (also has updatedSince); /customers/ids returns ids only", {}),
 "guru-89-06": ("keep", "a fragment, but 'public storefront with branding and layout' singles out storefronts", {}),
 "guru-78-01": ("add-equiv", "POST /senders/list.json returns the same `senders` schema from the same api_key body: the same sender list under an alternative path (b)",
                {"equiv": [[], [["POST", "/senders/list.json"]]]}),
 "guru-83-01": ("add-equiv", "'up and responding right now' is answered by /health as well as ping: the same liveness check with an empty body instead of a version string (c); a judgement call",
                {"equiv": [[["GET", "/health"]]]}),
 "guru-73-04": ("drop", "a 5-word fragment ('artifact hash in the response body') that names no action; get, list, create and replace all return the hash", {}),
 "guru-79-05": ("drop", "the undocumented /homepageleaders takes the same parameters as /leaderstiles; nothing in the query singles out the gold", {}),
 "guru-79-07": ("drop", "points per game is /leagueleaders with PerMode; /homepageleaders is not the best answer", {}),
 "guru-79-08": ("drop", "'player combinations' are lineups (/leaguedashlineups, /teamdashlineups), not the on/off summary", {}),
 "guru-83-05": ("drop", "'just the vulnerability data' is GET /images/{imageDigest}/vuln/{vtype}, not get_image_metadata_by_type (author note)", {}),
 "guru-84-08": ("drop", "a 6-word fragment from a misnamed key; it does not say update, and the POST subscribe fits as well", {}),
 "guru-86-10": ("drop", "asks whether data expires; nothing points to a batch create in a group feed (author note)", {}),
}
# author2 notes asked for review of these; not flagged by the model
NOTED = {
 "guru-83-08": ("keep", "text came from a misnamed key but reads as a complete query; the model found the gold (GET /archives/rules)", {}),
}

ans = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(VDIR, "answerability.jsonl"))}
flag = {k for k, v in ans.items() if v["flagged"] and v["set"] in BATCH2}
assert flag == set(ANS), (flag - set(ANS), set(ANS) - flag)
p = os.path.join(VDIR, "dispositions.jsonl")
keep_rows = [l for l in open(p) if json.loads(l).get("batch") != 2]
with open(p, "w") as f:
    f.writelines(keep_rows)
    for src, table in (("answerability", ANS), ("author-note", NOTED)):
        for qid, (d, why, x) in table.items():
            a = ans[qid]
            assert not (a["author"] == "author2" and d == "rewrite"), qid
            f.write(json.dumps({"id": qid, "source": src, "set": a["set"], "author": a["author"],
                                "disposition": d, "reason": why, **x, "batch": 2}) + "\n")
nd = [json.loads(l) for l in open(os.path.join(VDIR, "neardup.jsonl"))]
for r in nd:
    if r.get("batch") == 2:
        r["judgement"] = ("no action: different gold, a hard negative rather than a duplicate" if not r["same_gold"]
                          else "review: same gold")
with open(os.path.join(VDIR, "neardup.jsonl"), "w") as f:
    for r in nd:
        f.write(json.dumps(r) + "\n")
print("batch-2 dispositions:", len(ANS) + len(NOTED))
