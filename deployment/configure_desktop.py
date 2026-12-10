import json
import os
from pathlib import Path
from urllib.parse import urlsplit

def configure():
    # A single Windows client connects to any authorized HTTPS Saturday OS server.
    base = os.environ["SAT_UPDATE_BASE_URL"].strip()
    url = urlsplit(base)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise SystemExit("SAT_UPDATE_BASE_URL must be HTTPS with no credentials or query")
    key = os.environ["TAURI_UPDATER_PUBLIC_KEY"].strip()
    if not key or not os.environ.get("TAURI_SIGNING_PRIVATE_KEY"):
        raise SystemExit("Updater public and private signing keys required")
    version = json.loads(Path("src-tauri/tauri.conf.json").read_text())["version"]
    config = {"version": version, "bundle": {"createUpdaterArtifacts": True},
              "plugins": {"updater": {"pubkey": key, "endpoints": [base.rstrip("/") + "/latest.json"],
                                      "requireSignedVersion": True, "allowDowngrades": False,
                                      "windows": {"installMode": "passive"}}}}
    Path("src-tauri/release.generated.json").write_text(json.dumps(config), encoding="utf-8")

if __name__ == "__main__":
    configure()
