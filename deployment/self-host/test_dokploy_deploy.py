import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from dokploy_deploy import DokployDeployment


class DokployTests(unittest.TestCase):
    def setUp(self):
        self.target = {"composeId": "example-id", "appName": "workspace", "sourceType": "raw",
                       "composeType": "docker-compose", "autoDeploy": False, "serverId": None,
                       "isolatedDeployment": False, "randomize": False, "command": "",
                       "composeStatus": "done", "composeFile": "old",
                       "env": "SAT_STATE_DIR=/opt/saturday/state\nSAT_PROJECT_NAME=workspace"}
        self.adapter = DokployDeployment("https://dokploy.invalid", "example-id",
                                        "https://workspace.invalid", "synthetic-key",
                                        "workspace", Path("/opt/saturday/state"))
        self.rows = []
        def request(method, endpoint, data=None):
            if endpoint == "compose.one":
                return dict(self.target)
            if endpoint == "deployment.allByCompose":
                return list(self.rows)
            if endpoint == "compose.update":
                self.assertEqual(set(data), {"composeFile"})
                self.target["composeFile"] = data["composeFile"]
                return self.target
            if endpoint == "compose.deploy":
                self.assertIs(data["freshVolumes"], False)
                self.rows.append({"title": data["title"], "composeId": "example-id", "status": "done"})
                return True
            self.fail("Unexpected endpoint")
        self.adapter.request = Mock(side_effect=request)
        self.adapter.identity = Mock()

    def test_exact_target_and_no_fresh_volumes(self):
        self.adapter.preflight("old", "identity")
        self.adapter.stage("new")
        self.adapter.deploy("new", "identity")
        self.assertEqual(self.target["composeFile"], "new")
        self.assertEqual(self.adapter.identity.call_count, 2)

    def test_reject_wrong_or_mutable_target(self):
        for key, value in (("appName", "other"), ("autoDeploy", True), ("serverId", "remote"),
                           ("isolatedDeployment", True), ("command", "unexpected"),
                           ("env", "SAT_STATE_DIR=/another"), ("composeFile", "unexpected")):
            old = self.target[key]
            self.target[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.adapter.preflight("old", "identity")
            self.target[key] = old
        self.rows = [{"status": "running"}]
        with self.assertRaises(ValueError):
            self.adapter.preflight("old", "identity")

    def test_failed_deploy_is_not_success(self):
        self.adapter.preflight("old", "identity")
        self.adapter.stage("new")
        original = self.adapter.request.side_effect
        def failure(method, endpoint, data=None):
            result = original(method, endpoint, data)
            if endpoint == "compose.deploy":
                self.rows[-1]["status"] = "error"
            return result
        self.adapter.request.side_effect = failure
        with self.assertRaises(ValueError):
            self.adapter.deploy("new", "identity")


if __name__ == "__main__":
    unittest.main()
