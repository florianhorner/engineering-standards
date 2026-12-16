"""Offline checks for the run selection used by fleet report consumers."""

import json
import subprocess
import unittest
from unittest.mock import patch

import verify_fleet_run as verifier


SHA = "a" * 40
REPO = {"nameWithOwner": "florianhorner/engineering-standards", "defaultBranchRef": {"name": "main"}}
RUN = {
    "databaseId": 123,
    "url": "https://github.com/florianhorner/engineering-standards/actions/runs/123",
    "workflowDatabaseId": 307446052,
    "event": "schedule",
    "headBranch": "main",
    "headSha": SHA,
    "attempt": 1,
    "status": "completed",
    "conclusion": "success",
}


class FleetRunTest(unittest.TestCase):
    def test_select_latest_scheduled_run_without_success_filter(self):
        with patch("subprocess.check_output", side_effect=[json.dumps(REPO), json.dumps([RUN])]) as gh:
            self.assertEqual(verifier.verified_run_id(SHA), 123)
        repo, runs = [call.args[0] for call in gh.call_args_list]
        self.assertEqual(repo, [
            "gh", "repo", "view", "github.com/florianhorner/engineering-standards",
            "--json", "nameWithOwner,defaultBranchRef",
        ])
        self.assertEqual(runs[-2:], ["--repo", "github.com/florianhorner/engineering-standards"])
        self.assertEqual(runs[:9], [
            "gh", "run", "list", "--workflow", "fleet-audit-monthly.yml",
            "--event", "schedule", "--limit", "1",
        ])
        self.assertNotIn("--status", runs)
        self.assertEqual(set(runs[runs.index("--json") + 1].split(",")), set(RUN))

    def test_reject_untrusted_or_incomplete_runs(self):
        for field, value in {
            "databaseId": "123", "url": "https://example.org/actions/runs/123",
            "workflowDatabaseId": 999, "event": "workflow_dispatch", "headBranch": "topic",
            "headSha": "b" * 40, "attempt": 2, "status": "queued", "conclusion": "failure",
        }.items():
            with self.subTest(field=field), patch.object(
                verifier, "github", side_effect=[REPO, [{**RUN, field: value}]]
            ), self.assertRaises(ValueError):
                verifier.verified_run_id(SHA)

        for runs in [[], [RUN, RUN], [{}], None]:
            with self.subTest(runs=runs), patch.object(
                verifier, "github", side_effect=[REPO, runs]
            ), self.assertRaises((KeyError, ValueError)):
                verifier.verified_run_id(SHA)

    def test_reject_changed_repository_branch_and_failed_lookup(self):
        for repo in [dict(REPO, nameWithOwner="other/repo"), dict(REPO, defaultBranchRef={"name": "other"})]:
            with patch.object(verifier, "github", return_value=repo), self.assertRaises(ValueError):
                verifier.verified_run_id(SHA)
        with patch.object(verifier, "github", side_effect=subprocess.CalledProcessError(1, "gh")):
            with self.assertRaises(subprocess.CalledProcessError):
                verifier.verified_run_id(SHA)
        with patch.object(verifier, "github") as gh, self.assertRaises(ValueError):
            verifier.verified_run_id("main")
        gh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
