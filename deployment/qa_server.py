"""Exercise a real server outage, not just Chromium page-network emulation."""
import os
from contextlib import contextmanager
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8069"


def compose(project, *args):
    return subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "compose.yaml"),
         "--project-name", project, *args],
        cwd=ROOT, check=True, text=True, capture_output=True, timeout=45,
    ).stdout.strip()


def wait_for_server():
    for _ in range(60):
        try:
            with urlopen(ORIGIN + "/web/login", timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError("Disposable Odoo did not restart")


@contextmanager
def unavailable_server(origin):
    project = os.environ.get("COMPOSE_PROJECT_NAME")
    if (os.environ.get("SAT_QA_DISPOSABLE") != "1"
            or origin != ORIGIN
            or project not in {"sat-ci", "saturday-independent-qa"}):
        raise RuntimeError("Outage test requires an explicitly disposable local QA Compose project")
    if compose(project, "port", "odoo", "8069") != "127.0.0.1:8069":
        raise RuntimeError("Disposable Odoo port does not match test origin")
    # Chromium can keep service-worker-owned network requests online when only
    # the page context is emulated offline. Stop the disposable origin itself.
    try:
        compose(project, "stop", "-t", "3", "odoo")
        try:
            with urlopen(origin + "/web/login", timeout=3):
                raise RuntimeError("QA server still reachable during outage")
        except OSError:
            pass
        yield
    finally:
        compose(project, "start", "odoo")
        wait_for_server()
