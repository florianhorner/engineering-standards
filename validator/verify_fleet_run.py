#!/usr/bin/env python3
"""Print the verified run ID before a consumer downloads a fleet report."""

import argparse
import json
import re
import subprocess
import sys


REPOSITORY = "florianhorner/engineering-standards"
WORKFLOW = "fleet-audit-monthly.yml"
WORKFLOW_ID = 307446052


def github(*args):
    return json.loads(subprocess.check_output(
        ["gh", *args], timeout=30
    ))


def verified_run_id(reviewed_sha):
    if not re.fullmatch(r"[a-f0-9]{40}", reviewed_sha):
        raise ValueError("expected the reviewed producer's full commit SHA")
    repo = github("repo", "view", f"github.com/{REPOSITORY}", "--json", "nameWithOwner,defaultBranchRef")
    if repo["nameWithOwner"] != REPOSITORY or repo["defaultBranchRef"]["name"] != "main":
        raise ValueError("unexpected repository or default branch")

    # Filtering for successes here would silently reuse a stale report after a failure.
    runs = github(
        "run", "list", "--workflow", WORKFLOW, "--event", "schedule", "--limit", "1",
        "--json", "attempt,conclusion,databaseId,event,headBranch,headSha,status,workflowDatabaseId,url",
        "--repo", f"github.com/{REPOSITORY}",
    )
    if not isinstance(runs, list) or len(runs) != 1:
        raise ValueError("expected one latest scheduled run")
    run = runs[0]
    run_id = run["databaseId"]
    if (
        type(run_id) is not int or run_id < 1
        or run["url"] != f"https://github.com/{REPOSITORY}/actions/runs/{run_id}"
        or run["workflowDatabaseId"] != WORKFLOW_ID
        or run["event"] != "schedule"
        or run["headBranch"] != repo["defaultBranchRef"]["name"]
        or run["headSha"] != reviewed_sha
        or type(run["attempt"]) is not int or run["attempt"] != 1
        or run["status"] != "completed"
        or run["conclusion"] != "success"
    ):
        raise ValueError("latest scheduled run failed provenance or completion checks")
    return run_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reviewed_sha", help="full SHA from independent review of the producer")
    try:
        print(verified_run_id(parser.parse_args().reviewed_sha))
    except (KeyError, OSError, TypeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Cannot verify fleet report source: {exc}")
