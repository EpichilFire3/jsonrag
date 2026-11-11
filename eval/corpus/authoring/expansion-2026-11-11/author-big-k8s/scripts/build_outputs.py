"""Write queries.jsonl, query_meta.jsonl, gold_equiv.jsonl and reasons.jsonl for big_k8s slots.

Run: python3 -I build_outputs.py   (from anywhere; paths are absolute)
Validates word counts, openers, brand rate, equivalents exist in the spec and are not gold.
"""
import collections, json, os, re

QG = "/home/sahil/projects/json-rag/.research/json-rag/query-growth"
BRIEFS = os.path.join(QG, "draw/briefs/big_k8s.jsonl")
OUT = os.path.join(QG, "author-big-k8s")
OPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ops.json")

R = "/apis/resource.k8s.io"
S = "/apis/scheduling.k8s.io"
C = "/apis/coordination.k8s.io"
A = "/apis/admissionregistration.k8s.io"

# reason templates, keyed by category
WHY = {
    "version": "Same action on the same resource and scope in another API version; the query names no version.",
    "watch": "The list endpoint at the same scope and version, called with watch=true, is the replacement the deprecated /watch/ path names; the query asks to follow changes.",
    "watch1": "The namespaced or cluster list endpoint of the same version, called with watch=true and fieldSelector=metadata.name=<name>, is the replacement the deprecated single-object /watch/ path names; the query asks to follow changes to one object.",
    "watch+version": "Follow-changes variant in another API version at the same scope (list with watch=true or its deprecated /watch/ alias); the query asks to follow changes and names no version.",
    "watch1+version": "Single-object follow in another API version (deprecated /watch/.../{name} or list with watch=true filtered by fieldSelector on the name); the query asks to follow changes and names no version.",
    "proxy": "Same connect action, HTTP method and proxy sub-resource of the same object; the target sub-path goes in the path query parameter instead of the path segment, so the call reaches the same URL (alternative path).",
    "exec": "Same exec sub-resource and connect action of the same Pod; GET (WebSocket) and POST (SPDY) are alternative transports for one exec session and take the same command/container/stdin/tty parameters.",
    "fieldproxy": "Same DELETE proxy action on the same node via the alternative /proxy/{path} template, which also declares the shared path query parameter (#/parameters/path-1uBY7z8z) in the same role.",
    "fieldns": "List endpoint with watch=true at the same namespaced scope, which the deprecated /watch/ path names as its replacement; it declares the same shared namespace path parameter in the same role and the query asks to follow changes.",
    "fieldversion": "Same action on the same resource in another API version, exposing the asked field in the same role; the query names no version.",
}

# id -> (query, persona or None, [equiv list per gold: [(method, path, category), ...]])
D = {
"001": ("We tweaked one of the cluster-wide categories that decides which traffic router handles incoming web requests. In the reply we got back, what is that main settings section describing?",
        "Platform engineer at a media startup who just edited which router software handles one class of incoming web traffic and is reading the response.", [[]]),
"002": ("For our access audit I need every assignment that gives a person or bot powers over the entire cluster, not just one team's area. How can I pull the complete set?",
        "Security auditor at a fintech preparing a quarterly review of who holds cluster-wide permissions.", [[]]),
"003": ("I'm sending a full replacement of the scheduling description for our team's training job, the one saying which workers must all start together. What belongs in its main settings part?",
        "ML infrastructure engineer setting all-or-nothing start rules for distributed training jobs in the team's area.",
        [[("PUT", S+"/v1alpha3/namespaces/{namespace}/workloads/{name}", "fieldversion")]]),
"004": ("List every ControllerRevision across all namespaces so I can review the stored revision history behind StatefulSets and DaemonSets in the Kubernetes cluster.", None, [[]]),
"005": ("Delete all Workload objects in one namespace with a single call, using the scheduling.k8s.io v1alpha3 API.", None, [[]]),
"006": ("Partially update an existing ResourceClaimTemplate in my namespace, changing only one device request instead of resending the full object.", None,
        [[("PATCH", R+"/v1beta2/namespaces/{namespace}/resourceclaimtemplates/{name}", "version")]]),
"007": ("Create a ConfigMap in a given Kubernetes namespace that holds a few key-value configuration entries for my application.", None, [[]]),
"008": ("I only want to change one entry in a saved settings bundle our app reads at startup. How do I tell the request which bundle I mean?",
        "Junior backend developer adjusting one value in the stored settings bundle their service reads, in their team's area.", [[]]),
"009": ("Remove every LeaseCandidate in a namespace at once via coordination.k8s.io/v1beta1.", None, [[]]),
"010": ("Patch a namespaced RBAC Role to add the list verb on secrets without sending back the entire rule set.", None, [[]]),
"011": ("When proxying a DELETE call to a node through the API server, what does the path query parameter control?", None,
        [[("DELETE", "/api/v1/nodes/{name}/proxy/{path}", "fieldproxy")]]),
"012": ("We're shutting down staging. Can I wipe out every rule that routes outside web traffic to our services in that one area, all at once rather than one by one?",
        "Developer tearing down a staging environment that lives in its own area of the cluster.", [[]]),
"013": ("One rule decides how the Kubernetes control plane prioritizes requests coming from our CI bot. I'd like to keep an eye on that single rule and hear the moment anyone edits it.",
        "SRE investigating request throttling who wants live notice when one request-classification rule changes.",
        [[("GET", "/apis/flowcontrol.apiserver.k8s.io/v1/flowschemas", "watch1")]]),
"014": ("My script keeps following changes to the in-cluster firewall rules for a single team's area. Which part of the request address picks that area, and what is it meant to be?",
        "Security engineer building a script that follows firewall-rule changes for one team's area of the cluster.",
        [[("GET", "/apis/networking.k8s.io/v1/namespaces/{namespace}/networkpolicies", "fieldns")]]),
"015": ("We still have a pile of those old-style controllers that keep N copies of an app running in one project area. Can I delete them all in one go?",
        "Developer cleaning up legacy workloads left over from years ago in one project's area.", [[]]),
"016": ("During our upgrade, I want to be pinged whenever the record of which format the servers use to save one specific type of object changes.",
        "Cluster operator running a control plane upgrade who tracks how one object type is stored.",
        [[("GET", "/apis/internal.apiserver.k8s.io/v1alpha1/storageversions", "watch1")]]),
"017": ("My controller needs to overwrite the progress report on one of the rules that marks hardware devices as off-limits, leaving the rule's own settings untouched. What should it call?",
        "Developer writing a controller that reports how many devices each hardware-quarantine rule has affected.",
        [[("PUT", R+"/v1/devicetaintrules/{name}/status", "version"),
          ("PUT", R+"/v1beta2/devicetaintrules/{name}/status", "version")]]),
"018": ("In our test area I want to clear out every entry where app instances put themselves forward to become leader, then keep an eye on that area to see which ones come back.",
        "Developer testing leader election behaviour in a disposable test area of the cluster.",
        [[("DELETE", C+"/v1beta1/namespaces/{namespace}/leasecandidates", "version")],
         [("GET", C+"/v1alpha2/namespaces/{namespace}/leasecandidates", "watch"),
          ("GET", C+"/v1beta1/watch/namespaces/{namespace}/leasecandidates", "watch+version"),
          ("GET", C+"/v1beta1/namespaces/{namespace}/leasecandidates", "watch+version")]]),
"019": ("Our autoscaler for the checkout service only reacts to CPU. I want it to also scale on memory, changing just that part rather than rewriting the whole thing.",
        "Backend engineer whose checkout service runs out of memory before CPU and wants its auto-sizing tuned.", [[]]),
"020": ("Replace the status subresource of a PersistentVolumeClaim from a custom storage controller to record its phase and bound capacity.", None, [[]]),
"021": ("I want one view of all the app-copy groups our rollouts leave behind, across every team's area in the cluster, so I can spot stale ones.",
        "Platform engineer hunting for stale leftovers from old rollouts across all teams.", [[]]),
"022": ("In our payments area, I'd like a live feed of every new request our app instances make to be issued their own certificate.",
        "Security engineer monitoring how workloads in the payments area obtain their own certificates.",
        [[("GET", "/apis/certificates.k8s.io/v1/namespaces/{namespace}/podcertificaterequests", "watch"),
          ("GET", "/apis/certificates.k8s.io/v1beta1/watch/namespaces/{namespace}/podcertificaterequests", "watch+version"),
          ("GET", "/apis/certificates.k8s.io/v1beta1/namespaces/{namespace}/podcertificaterequests", "watch+version")]]),
"023": ("What does the shardSelector query parameter do when listing EvictionRequests across all namespaces, and what expression syntax does it accept?", None, [[]]),
"024": ("Change the CPU and memory requests of a running Pod's containers in place by replacing its resize subresource.", None, [[]]),
"025": ("Using autoscaling/v1, patch a HorizontalPodAutoscaler to raise maxReplicas and also patch its status to set currentReplicas.", None, [[], []]),
"026": ("We plug an extra metrics service into the control plane. I want to be alerted live whenever its registration entry gets changed.",
        "Operator of a cluster with an add-on metrics server who wants alerts when its registration is altered.",
        [[("GET", "/apis/apiregistration.k8s.io/v1/apiservices", "watch1")]]),
"027": ("I wrote a small tool that hands out external IPs to our services. After it picks one, how does it overwrite the service's reported state so the address shows up?",
        "Engineer on bare-metal hardware writing a homemade load balancer that assigns external IPs.", [[]]),
"028": ("Stream add, update and delete events for StorageVersionMigration objects using the storagemigration.k8s.io/v1 API.", None,
        [[("GET", "/apis/storagemigration.k8s.io/v1/storageversionmigrations", "watch")]]),
"029": ("Get a stream of change notifications for all IPAddress objects in the networking API group.", None,
        [[("GET", "/apis/networking.k8s.io/v1/ipaddresses", "watch")]]),
"030": ("I asked the cluster to work out how much of a hardware pool is free, and now I want the result. How do I say which of my requests I'm checking on?",
        "Capacity planner who submitted a one-off request for the free capacity of a GPU pool and is reading its outcome.", [[]]),
"031": ("Before my tool touches any network settings, I want it to ask the server which kinds of networking objects its current stable networking version supports.",
        "Tool author whose CLI should check what networking features a customer's cluster supports.", [[]]),
"032": ("I need to see all the shared bundles of trusted root certificates that the cluster publishes for everyone to use.",
        "Security engineer reviewing which trust anchors are distributed cluster-wide.",
        [[("GET", "/apis/certificates.k8s.io/v1beta1/clustertrustbundles", "version")]]),
"033": ("When creating a Kubernetes Secret with immutable set to true, what does that prevent, and can I still edit its metadata afterwards?", None, [[]]),
"034": ("Patch the renewTime of a coordination Lease in a namespace to extend leadership without replacing the whole object.", None, [[]]),
"035": ("Partially update a RoleBinding in my namespace to add another ServiceAccount as a subject.", None, [[]]),
"036": ("Create a Pod in my namespace, then send a PATCH through the API server's service proxy to a specific path on a Service.", None,
        [[], [("PATCH", "/api/v1/namespaces/{namespace}/services/{name}/proxy", "proxy")]]),
"037": ("Our tooling records whether each expression-based rule that vets incoming objects passed its type check. I want to change only that reported result on one rule, sending just the changed bits.",
        "Developer of a policy linter that writes type-check results back onto the cluster's validation rules.", [[]]),
"038": ("We're shipping a new image tag for our web app. I'd like to change just that one line in its rollout definition instead of sending the whole thing back.",
        "Release engineer bumping the image version of a web app in their team's area.", [[]]),
"039": ("Patch a PodGroup in a namespace through scheduling.k8s.io/v1alpha3 to change part of its spec.", None, [[]]),
"040": ("I'm following one of those bundles of worker groups our job controller creates together, and I want live updates whenever that particular bundle changes.",
        "Batch platform engineer debugging a multi-group distributed job in their team's area.",
        [[("GET", S+"/v1alpha3/namespaces/{namespace}/compositepodgroups", "watch1"),
          ("GET", S+"/v1beta1/watch/namespaces/{namespace}/compositepodgroups/{name}", "watch1+version"),
          ("GET", S+"/v1beta1/namespaces/{namespace}/compositepodgroups", "watch1+version")]]),
"041": ("With admissionregistration.k8s.io/v1beta1, create a MutatingAdmissionPolicy and then delete all existing MutatingAdmissionPolicyBindings.", None, [[], []]),
"042": ("We added our own custom object type to our Kubernetes cluster. I need to tweak its definition, like adding a short alias, without resubmitting the whole thing.",
        "Operator author who registered a custom object type and wants to add a short name for it.", [[]]),
"043": ("I'm writing a fake-machine simulator for testing. It needs to overwrite the entire health report that one worker machine shows to the cluster.",
        "Test engineer building a simulator of worker machines for scale testing.", [[]]),
"044": ("List all ValidatingAdmissionPolicy objects defined in the cluster.", None, [[]]),
"045": ("Using resource.k8s.io/v1beta2, read a ResourceSlice by name and replace a namespaced ResourceClaim with an updated copy.", None, [[], []]),
"046": ("During a control plane upgrade I need to add a tag to one of the internal records tracking how the servers encode a type of object, without resending the whole record.",
        "Cluster operator repairing an internal storage-format record by hand during an upgrade.", [[]]),
"047": ("Watch core/v1 Events in a single namespace and stream each change as it happens.", None,
        [[("GET", "/api/v1/namespaces/{namespace}/events", "watch")]]),
"048": ("Our app picks a leader through a timed claim record in its project area. I want to look at that record to see who holds it right now.",
        "Backend developer debugging leader election in their service's area.", [[]]),
"049": ("I'm testing a controller and need to overwrite the reported progress counts on one of our run-on-every-machine apps without touching its definition.",
        "Developer testing a custom controller for per-machine agent apps.", [[]]),
"050": ("I want to remove one of the jobs that rewrites stored objects into the newer format. How do I say which job to remove?",
        "Cluster operator cleaning up finished data-rewrite jobs after an upgrade.",
        [[("DELETE", "/apis/storagemigration.k8s.io/v1beta1/storageversionmigrations/{name}", "fieldversion")]]),
"051": ("I want a live feed of changes to every app that runs a copy on each machine, across all teams' areas in the cluster.",
        "Observability engineer building a dashboard of per-machine agent apps.",
        [[("GET", "/apis/apps/v1/daemonsets", "watch")]]),
"052": ("Watch a single Pod by name in a namespace and receive change events as it updates.", None,
        [[("GET", "/api/v1/namespaces/{namespace}/pods", "watch1")]]),
"053": ("In our test area, the old single-list records of which addresses sit behind each service got stuck, not the newer split-up ones. Can I clear them all out in one shot?",
        "Developer whose test area has stale backend address lists for its services.", [[]]),
"054": ("One internal service IP in our Kubernetes cluster looks like something grabbed it. How do I look up the record for that single address to see who owns it?",
        "Network engineer chasing an IP conflict on internal service addresses.", [[]]),
"055": ("When I set up a new disk type for the team, what decides whether a disk gets thrown away or kept after someone deletes their volume, and what's the default?",
        "Storage admin defining a new disk type for teams to request volumes from.", [[]]),
"056": ("Send a PATCH request through the API server proxy to a specific path on a Pod's HTTP server.", None,
        [[("PATCH", "/api/v1/namespaces/{namespace}/pods/{name}/proxy", "proxy")]]),
"057": ("POST a JSON body through the Service proxy to a sub-path of my Service, and separately watch PersistentVolumeClaims in that namespace for changes.", None,
        [[("POST", "/api/v1/namespaces/{namespace}/services/{name}/proxy", "proxy")],
         [("GET", "/api/v1/namespaces/{namespace}/persistentvolumeclaims", "watch")]]),
"058": ("Patch an EvictionRequest in my namespace, then watch all EvictionRequests in that namespace for updates.", None,
        [[], [("GET", "/apis/lifecycle.k8s.io/v1alpha1/namespaces/{namespace}/evictionrequests", "watch")]]),
"059": ("I want to swap out the full definition of one bundle of worker groups our batch controller made, sending a complete new copy.",
        "Batch platform engineer correcting a multi-group job definition by hand.",
        [[("PUT", S+"/v1alpha3/namespaces/{namespace}/compositepodgroups/{name}", "version")]]),
"060": ("When deleting a Namespace, how do the preconditions in the delete options work, for example requiring a specific uid or resourceVersion?", None, [[]]),
"061": ("Which path parameter identifies the PriorityLevelConfiguration when reading its status?", None, [[]]),
"062": ("I want to see just the reported state of one internal record about how a type of object is saved, to check that all servers agree.",
        "Cluster operator verifying storage-format agreement across servers before finishing an upgrade.", [[]]),
"063": ("When fetching logs from a multi-container Kubernetes Pod, how do I choose which container's output to read, and what is the default?", None, [[]]),
"064": ("I need to stick an extra tag on one of our worker machines so certain jobs land there, changing only that and nothing else.",
        "Ops engineer steering GPU jobs onto one particular worker machine.", [[]]),
"065": ("Explain the shardSelector parameter for listing ReplicationControllers across all namespaces: what format does it expect?", None, [[]]),
"066": ("Create a ResourceClaimTemplate in a namespace so each Pod that references it gets its own generated ResourceClaim.", None,
        [[("POST", R+"/v1beta2/namespaces/{namespace}/resourceclaimtemplates", "version")]]),
"067": ("Retrieve every Secret in the cluster across all namespaces in one list call.", None, [[]]),
"068": ("We added an extra range of internal service addresses last month and don't need it anymore. How do I remove that range?",
        "Network admin cleaning up an extra internal address range added for a migration.", [[]]),
"069": ("I want to be told as soon as anyone adds or edits one of the expression-based rules that rewrite objects as they come in, not the webhook kind.",
        "Security engineer monitoring changes to in-cluster rules that alter submitted objects.",
        [[("GET", A+"/v1beta1/mutatingadmissionpolicies", "watch"),
          ("GET", A+"/v1/mutatingadmissionpolicies", "watch+version"),
          ("GET", A+"/v1/watch/mutatingadmissionpolicies", "watch+version"),
          ("GET", A+"/v1alpha1/mutatingadmissionpolicies", "watch+version"),
          ("GET", A+"/v1alpha1/watch/mutatingadmissionpolicies", "watch+version")]]),
"070": ("Let me know live whenever someone edits the 'public' category that decides which router handles incoming web traffic in our cluster.",
        "Platform engineer guarding the shared web-entry configuration of the cluster.",
        [[("GET", "/apis/networking.k8s.io/v1/ingressclasses", "watch1")]]),
"071": ("My tool overwrites the reported state of one of our 'don't take down too many at once' guards. What is supposed to go in that state part?",
        "Developer writing a controller that computes how many app copies may be disrupted.", [[]]),
"072": ("Run a command inside a container of a Kubernetes Pod, then evict that Pod while respecting its PodDisruptionBudget.", None,
        [[("GET", "/api/v1/namespaces/{namespace}/pods/{name}/exec", "exec")], []]),
"073": ("Delete all DeviceClasses in the cluster with one request.", None,
        [[("DELETE", R+"/v1beta2/deviceclasses", "version")]]),
"074": ("Replace the full contents of a ConfigMap, and also remove a decommissioned Node from the cluster.", None, [[], []]),
"075": ("After a big batch run in our research area, dozens of leftover groupings of workers meant to be scheduled together are hanging around. Can I delete them all at once?",
        "Research engineer cleaning up after a large batch run in the lab's area.",
        [[("DELETE", S+"/v1alpha3/namespaces/{namespace}/podgroups", "version")]]),
"076": ("A few of our GPUs are flaky. I want to add a rule that marks every matching device as off-limits so nothing new gets placed on them.",
        "ML platform engineer quarantining faulty GPUs.",
        [[("POST", R+"/v1/devicetaintrules", "version"),
          ("POST", R+"/v1beta2/devicetaintrules", "version")]]),
"077": ("Delete a single Secret by name from a namespace.", None, [[]]),
"078": ("For security monitoring, I want an alert feed whenever any team-level permission set is created or changed, in any team's area.",
        "Security engineer monitoring permission changes across every team.",
        [[("GET", "/apis/rbac.authorization.k8s.io/v1/roles", "watch")]]),
"079": ("Read one CSIStorageCapacity object by name in a namespace to check the capacity it reports.", None, [[]]),
"080": ("Add an ephemeral debug container to a running Pod by patching its ephemeral containers.", None, [[]]),
"081": ("I booked a GPU for my job. When I look up that booking, which part tells me whether a device was actually handed to me and which one?",
        "Data scientist checking whether their GPU booking was fulfilled.",
        [[("GET", R+"/v1/namespaces/{namespace}/resourceclaims/{name}", "fieldversion")]]),
"082": ("What does shardSelector do on the list call for ValidatingWebhookConfigurations?", None, [[]]),
"083": ("Get the API resources available in the resource.k8s.io/v1 group version.", None, [[]]),
"084": ("Read a single APIService registration by name from apiregistration.k8s.io.", None, [[]]),
"085": ("Delete one ReplicaSet in a namespace with propagationPolicy Foreground so its pods are removed first.", None, [[]]),
"086": ("In our shop team's area, I want a running feed of every change to the auto-sizing rules, including the memory thresholds they scale on.",
        "SRE for a web shop who tracks autoscaling changes in the shop team's area.",
        [[("GET", "/apis/autoscaling/v2/namespaces/{namespace}/horizontalpodautoscalers", "watch")]]),
"087": ("Replace the status of a PersistentVolume, for example to mark its phase as Released.", None, [[]]),
"088": ("When replacing a DaemonSet with PUT, what is the status field in the request body, and who populates it?", None, [[]]),
"089": ("Show me the definition of our 'gpu' hardware category, and also every hardware request made in all the teams' areas.",
        "Platform engineer auditing GPU demand across the cluster.",
        [[("GET", R+"/v1beta2/deviceclasses/{name}", "version")],
         [("GET", R+"/v1beta2/resourceclaims", "version")]]),
"090": ("What goes in spec when replacing a ServiceCIDR, and what notation do its IP blocks use?", None, [[]]),
"091": ("My controller wants to overwrite the reported progress of one bundle of worker groups, without touching what the bundle asks for.",
        "Developer of a batch scheduler plugin that reports progress for grouped jobs.",
        [[("PUT", S+"/v1alpha3/namespaces/{namespace}/compositepodgroups/{name}/status", "version")]]),
"092": ("We're lifting the usage caps on our sandbox area. Can I remove every limit on how much total CPU and memory that area may use in one go?",
        "Engineering manager opening up a sandbox area for a hackathon.", [[]]),
"093": ("In our lab cluster, I want to wipe every record of which internal service addresses are handed out, all of them at once.",
        "Lab admin resetting internal address bookkeeping on a throwaway cluster.", [[]]),
"094": ("In our team's area, show me every app instance that has currently put itself forward to become leader.",
        "Developer checking which replicas are competing for leadership.",
        [[("GET", C+"/v1alpha2/namespaces/{namespace}/leasecandidates", "version")]]),
"095": ("Watch one PodGroup by name in a namespace through scheduling.k8s.io/v1beta1 and stream its changes.", None,
        [[("GET", S+"/v1beta1/namespaces/{namespace}/podgroups", "watch1")]]),
"096": ("List Deployments in every namespace of the Kubernetes cluster.", None, [[]]),
"097": ("List the ResourceClaims that exist in one particular namespace.", None,
        [[("GET", R+"/v1/namespaces/{namespace}/resourceclaims", "version")]]),
"098": ("Before my permissions-audit script runs, it should ask the server which kinds of objects its stable version offers for defining sets of permissions and handing them out.",
        "Security tool author whose permissions-audit script adapts to what each cluster supports.", [[]]),
"099": ("After deleting all ServiceAccounts in a namespace, what values can the status field of the returned Status object take?", None, [[]]),
"100": ("Forward a DELETE request through the API server's pod proxy to the Pod's web server.", None,
        [[("DELETE", "/api/v1/namespaces/{namespace}/pods/{name}/proxy/{path}", "proxy")]]),
}


def main():
    ops = {(o["method"], o["path"]) for o in json.load(open(OPS))}
    briefs = [json.loads(l) for l in open(BRIEFS)]
    assert len(briefs) == 100 and len(D) == 100
    q, m, e, r = [], [], [], []
    problems = []
    for b in briefs:
        k = b["id"][-3:]
        text, persona, eq = D[k]
        assert (persona is None) == (b["style"] == "llm"), k
        assert len(eq) == len(b["gold_ops"]), k
        n = len(text.split())
        if not 6 <= n <= 45:
            problems.append(f"{k} words={n}")
        golds = {tuple(g) for g in b["gold_ops"]}
        eqout = []
        for g, lst in zip(b["gold_ops"], eq):
            row = []
            for meth, path, cat in lst:
                if (meth, path) not in ops:
                    problems.append(f"{k} missing op {meth} {path}")
                if (meth, path) in golds:
                    problems.append(f"{k} equiv is gold {meth} {path}")
                row.append([meth, path])
                r.append({"id": b["id"], "gold": g, "equiv": [meth, path], "reason": WHY[cat]})
            eqout.append(row)
        q.append({"id": b["id"], "workload": b["workload"], "doc": b["doc"], "style": b["style"],
                  "query": text, "gold_ops": b["gold_ops"], "gold_pointer": b["gold_pointer"]})
        m.append({"id": b["id"], "kind": b["kind"], "persona": persona, "author": b["author"] or "claude"})
        e.append({"id": b["id"], "equiv": eqout})
    for name, rows in (("queries", q), ("query_meta", m), ("gold_equiv", e), ("reasons", r)):
        with open(os.path.join(OUT, name + ".jsonl"), "w") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    # stats
    openers = collections.Counter(" ".join(x["query"].lower().split()[:3]) for x in q)
    first2 = collections.Counter(" ".join(x["query"].lower().split()[:2]) for x in q)
    brand = sum(bool(re.search(r"kubernetes|k8s\b", x["query"], re.I)) for x in q)
    styles = collections.Counter((x["style"], mm["kind"]) for x, mm in zip(q, m))
    with_eq = [x["id"] for x in e if any(x["equiv"])]
    cats = collections.Counter(c for k in D for lst in D[k][2] for _, _, c in lst)
    print("problems:", problems or "none")
    print("style x kind:", dict(styles))
    print("top 3-word openers:", openers.most_common(6))
    print("top 2-word openers:", first2.most_common(6))
    print("brand mentions:", brand, "| slots with equiv:", len(with_eq), "| equiv rows:", len(r))
    print("equiv categories:", dict(cats))


if __name__ == "__main__":
    main()
