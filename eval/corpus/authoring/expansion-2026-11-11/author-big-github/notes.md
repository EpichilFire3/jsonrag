# author-big-github notes

Ticket #12. Slots: all 100 lines of `draw/briefs/big_github.jsonl` (w-big, `github_api.github.com.json`).
Author "claude" for every slot. Brief fields copied unchanged; only query, persona and equivalence sets written.

Scripts (run with `python3 -I`, kept outside the data directory):
- `scripts/ghindex.py`: `build` writes `scripts/ops.tsv` (method, path, operationId, summary, tags, deprecated, 1,272 ops);
  `grep REGEX`, `show METHOD PATH`, `ptr POINTER` look things up without reading the whole spec.
- `scripts/authored.py`: query text, personas and equivalents.
- `scripts/build_outputs.py`: writes the four JSONL files and checks word counts, persona/style, opener share and
  that every gold and equivalent operation exists in the spec.

Counts: llm op 39, human op 31, human field 15, llm field 5, llm two-op 6, human two-op 4.
Most common three-word opener: "create a new" (3/100). "GitHub" appears in 3 queries.

## Flagged slots

- big-github-010 (field `classroom_id`, `GET /classrooms/{classroom_id}`) and big-github-031
  (`GET /assignments/{assignment_id}/grades`): both are marked "Closed" in the spec. They return only 410 since
  the Classroom sunset (August 28, 2026). I wrote the closest honest query for each. Neither can answer a real request now.
- big-github-092 (`POST /orgs/{org}/{security_product}/{enablement}`): carries a closing-down notice pointing to
  code security configurations. It still works, so the query stands.
- big-github-068: `export_id` accepts only `latest`, so "the export I just started" is the honest framing.

## Equivalents (6 slots, 6 operations)

- (b) legacy team alias (`/teams/{team_id}/...` vs `/orgs/{org}/teams/{team_slug}/...`) where the query does not
  say how the team is identified: 011 (field `repo`, same parameter role), 017 (field `parent`, both return
  team-full), 085, 091, 095 (first gold only).
- (a) per-user alias: 082, where `GET /users/{username}/docker/conflicts` called with my own username returns the
  same package array as `GET /user/docker/conflicts`.

## Considered and rejected

- 015: the query gives the team's numeric ID, which pins the legacy `GET /teams/{team_id}/members/{username}`.
  The recommended successor, `GET .../memberships/{username}`, is a different resource (it adds role and
  pending state). Not counted, because when in doubt the rule says no.
- 069: `DELETE /orgs/{org}/memberships/{username}` also removes an active member, but it is a different resource
  that also cancels invitations. Not counted.
- 091: the legacy `PUT /teams/{team_id}/members/{username}` cannot set the maintainer role, so it answers only part.
- 048: force-cancel is a different action. 067: re-running a whole run is not re-running failed jobs.
- 064 vs 074 and 006/047/089 (replace the whole list) vs the single add/remove calls: batch and single (rule 3).
- 049: set cluster deployment records is a batch per cluster (rule 3).
- 086: `GET /repos/{owner}/{repo}/readme/{dir}` is a sub-resource. The query asks for the front-page README.
- 041: `GET /users/{username}/received_events` is not limited to public events, and the query asks for public only.
- Scope variants excluded because the query names the scope: org vs repo (001, 003, 026, 040, 052, 070, 096),
  org vs enterprise (037, 052, 081), user vs org (014, 021, 080, 098, 099), other user vs me (008).
- Same-named operations under different products are different resources: Actions vs Agents variables (006,
  018, 089), and Actions vs Codespaces vs Dependabot vs Agents secrets (023, 027, 042, 057, 063).
  Copilot code review settings (020, review effort) and the code review policy (037, on/off) are also different
  resources, and the queries are written to separate them.
