"""Keep the "jsonrag roadmap" board (github.com/users/EpichilFire3/projects/1) in step with this repository's issues.

    python scripts/project_sync.py --issue 172     # one issue, as the project-sync workflow runs it
    python scripts/project_sync.py --all           # every issue: the nightly pass, and the first backfill
    python scripts/project_sync.py --all --dry-run # print what would change, write nothing

For each issue it adds the issue to the board if it is not there and sets three fields: Status (Done when closed, In
Progress when open and labelled `in-progress`, Todo otherwise), Start (the day it was opened) and End (the day it was
closed, cleared while it is open). Days are UTC dates. A field that already holds the right value is not written again.

It calls the `gh` CLI, so it runs wherever `gh` is logged in with the `project` scope. In GitHub Actions the workflow's
own token cannot write a user's project, so `GH_TOKEN` there is the `PROJECT_TOKEN` secret: a token of the board's
owner with read and write access to projects.
"""

import argparse
import json
import subprocess
import sys
from typing import Any

OWNER = "EpichilFire3"
REPO = "EpichilFire3/jsonrag"
NUMBER = 1  # the board's number under its owner


def gh(*arguments: str) -> Any:
    """The JSON that one gh command prints."""
    result = subprocess.run(["gh", *arguments], check=True, capture_output=True, text=True)
    return json.loads(result.stdout) if result.stdout.strip() else None


def read_board() -> tuple[str, dict[str, dict[str, Any]], dict[int, dict[str, Any]]]:
    """The board's id, its fields by name and its items by issue number."""
    project = gh("project", "view", str(NUMBER), "--owner", OWNER, "--format", "json")["id"]
    fields = {
        field["name"]: field
        for field in gh("project", "field-list", str(NUMBER), "--owner", OWNER, "--format", "json")["fields"]
    }
    listed = gh("project", "item-list", str(NUMBER), "--owner", OWNER, "--limit", "5000", "--format", "json")["items"]
    items = {
        item["content"]["number"]: item
        for item in listed
        if item["content"].get("type") == "Issue" and item["content"].get("repository") == REPO
    }
    return project, fields, items


def read_issues(number: int | None) -> list[dict[str, Any]]:
    keys = "number,url,state,createdAt,closedAt,labels"
    if number is not None:
        return [gh("issue", "view", str(number), "--repo", REPO, "--json", keys)]
    return gh("issue", "list", "--repo", REPO, "--state", "all", "--limit", "5000", "--json", keys)


def want(issue: dict[str, Any]) -> dict[str, str | None]:
    """The values the board should hold for the issue."""
    labels = {label["name"] for label in issue["labels"]}
    if issue["state"] == "CLOSED":
        status = "Done"
    else:
        status = "In Progress" if "in-progress" in labels else "Todo"
    closed = issue["closedAt"] if issue["state"] == "CLOSED" else None
    return {"Status": status, "Start": issue["createdAt"][:10], "End": closed[:10] if closed else None}


def sync(
    issue: dict[str, Any],
    project: str,
    fields: dict[str, dict[str, Any]],
    items: dict[int, dict[str, Any]],
    *,
    dry_run: bool,
) -> str:
    """Add the issue if it is missing and write the fields that differ. Returns what changed, for the log."""
    changed = []
    item = items.get(issue["number"])
    if item is None and dry_run:
        item = {"id": ""}
        changed.append("added")
    elif item is None:
        added = gh("project", "item-add", str(NUMBER), "--owner", OWNER, "--url", issue["url"], "--format", "json")
        item = {"id": added["id"]}
        changed.append("added")
    held = {"Status": item.get("status"), "Start": item.get("start"), "End": item.get("end")}
    for name, value in want(issue).items():
        if held[name] == value:
            continue
        changed.append(f"{name}={value or 'cleared'}")
        if dry_run:
            continue
        field = fields[name]
        edit = ["project", "item-edit", "--project-id", project, "--id", item["id"], "--field-id", field["id"]]
        if value is None:
            edit.append("--clear")
        elif name == "Status":
            option = next(option["id"] for option in field["options"] if option["name"] == value)
            edit += ["--single-select-option-id", option]
        else:
            edit += ["--date", value]
        gh(*edit)
    return ", ".join(changed)


def main() -> None:
    parser = argparse.ArgumentParser(description="Keep the jsonrag roadmap board in step with the issues.")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--issue", type=int, help="the number of one issue")
    which.add_argument("--all", action="store_true", help="every issue of the repository")
    parser.add_argument("--dry-run", action="store_true", help="print what would change and write nothing")
    arguments = parser.parse_args()
    project, fields, items = read_board()
    for issue in read_issues(None if arguments.all else arguments.issue):
        if changed := sync(issue, project, fields, items, dry_run=arguments.dry_run):
            print(f"#{issue['number']}: {changed}")
    print(f"synced against board {NUMBER} of {OWNER}", file=sys.stderr)


if __name__ == "__main__":
    main()
