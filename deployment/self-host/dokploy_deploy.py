"""Restricted host-only Dokploy Raw Compose deployment adapter."""
import json
import re
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener
from uuid import uuid4

from release_registry import NoRedirect, fetch, origin, require


class DokployDeployment:
    def __init__(self, api_url, compose_id, workspace_url, token, project, state):
        origin(api_url)
        origin(workspace_url)
        for url in (api_url, workspace_url):
            parts = urlsplit(url)
            require(parts.path in ("", "/") and not parts.query, "Use an HTTPS origin only")
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", compose_id), "Invalid Dokploy service ID")
        require(token and not any(c.isspace() for c in token), "Invalid Dokploy API credential")
        self.api = api_url.rstrip("/") + "/api/"
        self.workspace = workspace_url.rstrip("/")
        self.compose_id = compose_id
        self.project = project
        self.state = state
        self.token = token
        self.old = None
        self.title = "Saturday OS approved update " + uuid4().hex

    def request(self, method, endpoint, data=None):
        require(endpoint in ("compose.one", "compose.update", "compose.deploy",
                             "deployment.allByCompose"), "Unsupported Dokploy operation")
        url = self.api + endpoint
        headers = {"x-api-key": self.token, "Accept": "application/json"}
        if method == "GET":
            url += "?" + urlencode({"composeId": self.compose_id})
            payload = None
        else:
            headers["Content-Type"] = "application/json"
            payload = json.dumps({"composeId": self.compose_id, **data}).encode()
        with build_opener(NoRedirect()).open(Request(url, data=payload, headers=headers,
                                                    method=method), timeout=20) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
        require(len(raw) <= 2 * 1024 * 1024, "Dokploy response too large")
        return json.loads(raw)

    def target(self, expected):
        target = self.request("GET", "compose.one")
        require(target.get("composeId") == self.compose_id and target.get("appName") == self.project
                and target.get("sourceType") == "raw" and target.get("composeType") == "docker-compose"
                and target.get("autoDeploy") is False and target.get("serverId") is None
                and target.get("isolatedDeployment") is False and target.get("randomize") is False
                and not target.get("command"), "Dokploy target must be local, fixed, Raw Compose and manual")
        require(target.get("composeFile", "").strip() == expected.strip(),
                "Dokploy Raw Compose differs from the approved local file")
        lines = [line.strip() for line in target.get("env", "").splitlines() if line.strip()]
        require(len(lines) == 2 and set(lines) == {
            "SAT_STATE_DIR=" + str(self.state), "SAT_PROJECT_NAME=" + self.project},
            "Dokploy environment differs from this workspace")
        require(target.get("composeStatus") == "done", "Dokploy is not ready for an update")
        return target

    def deployments(self):
        rows = self.request("GET", "deployment.allByCompose")
        require(isinstance(rows, list), "Invalid Dokploy deployment history")
        return rows

    def identity(self, expected):
        value = json.loads(fetch(self.workspace + "/sat/api/desktop-identity", 8192))
        require(value.get("product") == "saturday-os" and value.get("protocol") == 1
                and value.get("instance") == expected, "HTTPS route identifies another workspace")

    def preflight(self, active, identity):
        self.target(active)
        require(not any(row.get("status") == "running" for row in self.deployments()),
                "Another Dokploy deployment is running")
        self.identity(identity)
        self.old = active

    def stage(self, candidate):
        require(self.old is not None, "Dokploy preflight required")
        self.target(self.old)
        require(not any(row.get("status") == "running" for row in self.deployments()),
                "Another Dokploy deployment is running")
        self.request("POST", "compose.update", {"composeFile": candidate})
        self.target(candidate)

    def deploy(self, candidate, identity):
        # Never request fresh volumes or accept a free-form command.
        accepted = self.request("POST", "compose.deploy", {"title": self.title, "freshVolumes": False})
        require(accepted is True, "Dokploy deployment request not accepted")
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            matches = [row for row in self.deployments()
                       if row.get("title") == self.title and row.get("composeId") == self.compose_id]
            require(len(matches) <= 1, "Ambiguous Dokploy deployment")
            if matches:
                status = matches[0].get("status")
                require(status in ("running", "done"), "Dokploy deployment failed")
                if status == "done":
                    self.target(candidate)
                    self.identity(identity)
                    return
            time.sleep(3)
        raise ValueError("Dokploy deployment timed out; inspect maintenance state")
