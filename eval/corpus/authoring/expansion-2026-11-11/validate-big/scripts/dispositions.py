"""Manual dispositions for every flagged query (VALIDATION.md section 2), written after reading the query,
its gold and the model's picks (show_flags.py). Writes ../dispositions.jsonl. python3 -I dispositions.py"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__)); VDIR = os.path.normpath(os.path.join(HERE, ".."))

K = "keep"
D = {
 # ---- stripe
 "big-stripe-002": (K, "Query asks to fix an existing co-owner's details; model picked create-person, gold update-person (and its people alias) is right."),
 "big-stripe-003": (K, "Turning the same retired tracker back on is exactly reactivate meter; model picked create meter."),
 "big-stripe-009": (K, "Preview of the next bill before changing anything is create_preview; both model picks are not in the spec."),
 "big-stripe-012": (K, "Weekly payouts plus a minimum balance cushion is balance settings; model picked unrelated customer/subscription calls."),
 "big-stripe-014": (K, "Narrowing meter event summaries to one customer is the gold's customer parameter; model picked balance transactions."),
 "big-stripe-015": (K, "Debits pulled from a Treasury account from outside are ReceivedDebits; model picked balance transactions and payouts."),
 "big-stripe-019": (K, "Query says outbound transfer; model picked the OutboundPayment fail helper."),
 "big-stripe-021": (K, "Renaming a plan perk is updating an entitlements feature; model picked product/price/plan updates."),
 "big-stripe-024": (K, "Registering a perk to attach to plans later is create feature; model picked create product/price."),
 "big-stripe-037": (K, "The pump test is the test-helper finalize_amount; the model's live-mode path is not in the spec."),
 "big-stripe-040": (K, "Showing a sold-out note on a shared pay link is updating the payment link; model picked Checkout Sessions."),
 "big-stripe-041": (K, "Account's own VAT number with verification status is GET /v1/tax_ids/{id}; model picked account and customer tax-ID list."),
 "big-stripe-042": (K, "Customer balance transaction and feature retrieve are both right; model picked cash balance and an invented search path."),
 "big-stripe-045": (K, "Field is in the dispute returned after submitting evidence; model picked GET dispute and refund, different actions."),
 "big-stripe-046": (K, "Second half asks for one tax number on file; model picked the list call, not retrieve."),
 "big-stripe-047": (K, "Query frames the field at bill creation; GET/update invoice are different actions (rule 7)."),
 "big-stripe-049": (K, "Path ID on updating a transfer reversal; model picked balance transaction and transfer retrieve."),
 "big-stripe-056": (K, "Changing the future phases of an existing schedule is update schedule; model picked subscription update."),
 "big-stripe-058": (K, "Promo then normal rate is a subscription schedule; model got the meter but not the schedule."),
 "big-stripe-067": (K, "Updating billing address on a saved card is PaymentMethod update; legacy card-source update is a different resource (author's rejection stands)."),
 "big-stripe-071": (K, "Versions of the self-serve plan page are portal configurations; model picked subscriptions."),
 "big-stripe-075": (K, "Model got the portal list; its cancel path is not in the spec, gold DELETE subscription is right."),
 "big-stripe-080": (K, "Perks of one product are its attached features; model returned no operations at all."),
 "big-stripe-082": (K, "Giving back part of a commission is an application fee refund; model picked charge refunds."),
 "big-stripe-083": (K, "Detaching the saved PaymentMethod is right; legacy source delete is a different resource (author's rejection stands)."),
 "big-stripe-094": (K, "Filtering promotion codes by code string and active is the list call; model picked retrieve by ID."),
 "big-stripe-095": ("rewrite", "Text describes reading a finished run later (points at retrieve), but gold is create; reframe around the create reply.",
                    "I'm about to ask for a monthly summary of the deposits sent to our bank. In the reply to that request, which part will hold the downloadable file once it's ready?"),
 "big-stripe-098": (K, "Adding one extra item to an existing subscription without touching the rest is create subscription item; model picked subscription update."),
 # ---- github
 "big-github-001": ("rewrite", "'only selected actions are allowed' reads as the selected-actions sub-resource; reword toward the repo's overall Actions policy.",
                    "Two jobs for our org: force-delete a self-hosted runner from the organization's runner list because its machine is gone, and update one repository's overall Actions policy so Actions stays enabled but only local actions may run."),
 "big-github-004": (K, "Per-user request counts split by app/token is insights user-stats; model picked billing usage."),
 "big-github-006": (K, "Query says non-secret setting, so variables not secrets; model picked the secret call."),
 "big-github-012": (K, "Check results reported against a tag are check runs for a ref; model picked workflow runs."),
 "big-github-017": (K, "Team parent field after moving a team is update team (with the legacy alias); model picked org update."),
 "big-github-018": (K, "'Value' limited to certain projects is an agents variable's repository list; model picked Copilot cloud-agent enablement."),
 "big-github-023": (K, "Query names browser-based coding workspaces, i.e. Codespaces secrets; model picked agents secrets."),
 "big-github-026": (K, "Per-person cap on open pull requests excluding drafts is the creation-cap PATCH; model picked general interaction limits."),
 "big-github-030": (K, "Own copy of someone's snippet is fork a gist; model picked create/update gist."),
 "big-github-035": (K, "Repositories a fine-grained PAT can reach is the gold; model picked installations and repos."),
 "big-github-042": (K, "Model got the Dependabot access list; its second pick is not in the spec, gold add-repository is right."),
 "big-github-043": (K, "Enabling private reporting is the gold; the model's report endpoint is a different action sharing the repo parameter."),
 "big-github-044": (K, "Org dashboard feed for the authenticated user is the gold; model picked public org events."),
 "big-github-045": (K, "Apps registered for external custom properties is the gold; model picked generic installations."),
 "big-github-047": (K, "A runner group's repository access is the gold; model picked the org-wide self-hosted-runner repo allowlist."),
 "big-github-054": (K, "Model got the user summary; its budget path (/orgs/...) is not in the spec, gold /organizations/... is right."),
 "big-github-056": (K, "Model got the list; its bulk-delete path is not in the spec, gold bulk DELETE is right."),
 "big-github-059": (K, "One org's installation for the authenticated app is the gold; model picked list all installations."),
 "big-github-067": (K, "Query says GitHub-hosted runner; model picked the self-hosted runner delete."),
 "big-github-068": (K, "Status of a codespace export is the gold; model picked codespace list/get."),
 "big-github-070": (K, "Fork PR secrets setting for private repos is the gold; model picked selected-actions."),
 "big-github-074": (K, "Gold enables one repository for Actions; model's path is not in the spec."),
 "big-github-076": (K, "Hosted website is Pages; model picked repository delete/get."),
 "big-github-078": (K, "service_account on creating an org private registry is right; model picked OIDC calls."),
 "big-github-084": (K, "Workflow access from outside the repository is the gold; model picked list calls."),
 "big-github-085": (K, "Team repository permission (with org-slug alias) is right; model picked collaborator and an invented path."),
 "big-github-089": ("rewrite", "'setting value' lets the Copilot cloud-agent repository enablement compete; say it is a shared non-secret value the agent reads.",
                    "We keep a shared, non-secret value at the organization level that the AI coding agent reads during its runs. I want to replace the full list of projects that get it."),
 "big-github-092": (K, "Org-wide enable of a security feature is the gold (closing-down notice but still live); model's picks are not in the spec."),
 "big-github-097": ("rewrite", "A bot password can also be stored as a Dependabot secret (dependabot/secrets/public-key); name the private-registry setup.",
                    "I'm adding our company's private package server to the organization's list of private registries the dependency bot can use. Its password has to be encrypted first. Where do I get the key for that?"),
 "big-github-100": (K, "Field in the reply to creating a network configuration; list/get are different actions (rule 7)."),
 # ---- k8s
 "big-k8s-001": (K, "Field in the PATCH reply; model picked list/read, different actions (rule 7)."),
 "big-k8s-003": ("rewrite", "'which workers must all start together' describes a PodGroup equally well; point at the job-level Workload that lists its groups.",
                 "I'm sending a full replacement of the scheduling record for our team's whole training job, the one that lists its groups of workers and says each group must start together. What belongs in its main settings part?"),
 "big-k8s-008": (K, "Changing one entry is PATCH; model picked PUT and list."),
 "big-k8s-016": (K, "Record of storage format per type is StorageVersion; model picked CRDs."),
 "big-k8s-018": (K, "Leader candidacy entries are LeaseCandidates; model picked ConfigMaps."),
 "big-k8s-019": (K, "Changing just one part of the HPA is PATCH; model picked list and PUT."),
 "big-k8s-022": (K, "Per-pod certificate requests in a namespace are PodCertificateRequests; model picked CSRs."),
 "big-k8s-027": (K, "Overwriting a service's reported state is PUT /status; model picked PUT on the object."),
 "big-k8s-030": (K, "Reading the result is the /status read; model picked the object read."),
 "big-k8s-037": (K, "Changing only the reported type-check result is PATCH /status; model picked object PATCH."),
 "big-k8s-040": (K, "Bundle of worker groups is a CompositePodGroup; model picked Pods."),
 "big-k8s-042": (K, "CRD PATCH is right; model's generic path is not in the spec."),
 "big-k8s-048": (K, "Timed leader claim record is a Lease; model picked a ConfigMap."),
 "big-k8s-049": (K, "Run-on-every-machine app is a DaemonSet status; model picked Pod status."),
 "big-k8s-052": (K, "Query asks for change events; model picked a plain read."),
 "big-k8s-054": (K, "Record for one service IP is an IPAddress; model picked Services and Endpoints."),
 "big-k8s-055": (K, "reclaimPolicy at StorageClass creation is right; model's picks are not in the spec."),
 "big-k8s-059": (K, "Bundle of worker groups is a CompositePodGroup; model picked Jobs."),
 "big-k8s-062": (K, "Just the reported state is the /status read; model picked list and object read."),
 "big-k8s-070": (K, "Category deciding the router is an IngressClass; model picked Ingresses."),
 "big-k8s-071": (K, "'Don't take down too many at once' guard is a PodDisruptionBudget; model picked Pod status."),
 "big-k8s-076": (K, "Creating a DeviceTaintRule is right; model picked list and an invented namespaced path."),
 "big-k8s-086": (K, "Query names one team's area; model picked the cluster-wide calls."),
 "big-k8s-088": (K, "Query asks about the status field in the PUT-object body; model picked PUT /status, a different sub-resource."),
 "big-k8s-089": (K, "Read one DeviceClass and list ResourceClaims; model picked DeviceClass list and DeviceTaintRules."),
 "big-k8s-091": (K, "Bundle of worker groups status is CompositePodGroup /status; model picked Pods."),
 "big-k8s-092": (K, "Caps on total CPU and memory are ResourceQuotas; model picked LimitRanges."),
 "big-k8s-093": (K, "Records of handed-out service addresses are IPAddresses; model's pick is not in the spec."),
 "big-k8s-094": (K, "Leader candidacy is LeaseCandidate; model picked Leases."),
 "big-k8s-097": (K, "ResourceClaims list (with v1 equivalent) is right; model's core path is not in the spec."),
 "big-k8s-098": (K, "Resources offered by rbac v1 is the group-version discovery; model picked /apis/ and /api/v1/."),
}

flagged = [json.loads(l)["id"] for l in open(os.path.join(VDIR, "answerability.jsonl")) if json.loads(l)["flagged"]]
missing = [i for i in flagged if i not in D]
extra = [i for i in D if i not in flagged]
assert not missing, missing
assert not extra, extra
with open(os.path.join(VDIR, "dispositions.jsonl"), "w") as f:
    for i in flagged:
        v = D[i]
        r = {"id": i, "disposition": v[0], "reason": v[1]}
        if v[0] == "rewrite":
            r["new_text"] = v[2]
        f.write(json.dumps(r) + "\n")
from collections import Counter
print(Counter(v[0] for v in D.values()))
