import json
import os
from pathlib import Path
from urllib.parse import urlsplit

def https_url(name, required_path=None):
    value = os.environ[name]
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise SystemExit(f"{name} must be an HTTPS URL without credentials or query")
    if required_path is not None and url.path != required_path:
        raise SystemExit(f"{name} must end in {required_path}")
    return value.rstrip("/")

https_url("SAT_APP_URL", "/sat/")
base = https_url("SAT_UPDATE_BASE_URL")
key = os.environ["TAURI_UPDATER_PUBLIC_KEY"].strip()
if not key or not os.environ.get("TAURI_SIGNING_PRIVATE_KEY"):
    raise SystemExit("Updater public and private signing keys required")
version = json.loads(Path("package.json").read_text())["version"]
config = {"version": version, "bundle": {"createUpdaterArtifacts": True},
          "plugins": {"updater": {"pubkey": key, "endpoints": [base + "/latest.json"],
                                  "requireSignedVersion": True, "allowDowngrades": False,
                                  "windows": {"installMode": "passive"}}}}
Path("src-tauri/release.generated.json").write_text(json.dumps(config), encoding="utf-8")
