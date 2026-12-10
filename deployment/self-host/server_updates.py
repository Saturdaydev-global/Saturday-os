#!/usr/bin/env python3
"""Host-only signed release detection and restricted Compose update command."""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import zipfile

import release_registry as registry
from self_host import Installation, atomic, project_lock, verify_bundle, run
from dokploy_deploy import DokployDeployment


def trusted_file(path):
    registry.require(path.is_absolute() and path == path.resolve(), "Use an absolute trusted file path")
    info = path.stat()
    parent = path.parent.stat()
    registry.require(parent.st_uid == os.geteuid() and not parent.st_mode & 0o022,
                     "Update trust directory must be private to the host operator")
    registry.require(path.is_file() and not path.is_symlink()
                     and info.st_uid == os.geteuid() and not info.st_mode & 0o022,
                     "Update trust configuration must be owned by the host operator")
    return path


def unpack(data, checksum, directory):
    registry.require(hashlib.sha256(data).hexdigest() == checksum, "Package checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        registry.require(len(names) == len(set(names)) and len(names) <= 100
                         and sum(entry.file_size for entry in entries) <= registry.MAX_BUNDLE,
                         "Invalid package archive")
        for entry in entries:
            name = entry.filename
            mode = entry.external_attr >> 16
            registry.require(re.fullmatch(r"[A-Za-z0-9_.-]+", name)
                             and name not in (".", "..") and not entry.is_dir()
                             and stat.S_IFMT(mode) in (0, stat.S_IFREG), "Unsafe package entry")
            (directory / name).write_bytes(archive.read(entry))
    return verify_bundle(directory)


def record(state, status, **fields):
    status_file = state / "update-status.json"
    previous = json.loads(status_file.read_text()) if status_file.exists() else {}
    value = {"time": datetime.now(timezone.utc).isoformat(), "status": status, **fields}
    current = {**previous, **value}
    atomic(status_file, json.dumps(current) + "\n")
    with (state / "update-history.jsonl").open("a", encoding="utf-8") as history:
        history.write(json.dumps(value) + "\n")
        history.flush()
        os.fsync(history.fileno())
    # Only a bounded, sanitized projection crosses the read-only container mount.
    public_fields = ("time", "status", "available", "desktop", "min_desktop", "channel", "policy",
                     "maintenance_hour_utc", "notes", "migration_required", "security", "decision")
    projection = {key: current[key] for key in public_fields if key in current}
    public_file = state / "control/update-status.json"
    old = json.loads(public_file.read_text()).get("history", []) if public_file.exists() else []
    projection["history"] = (old + [{key: value[key] for key in ("time", "status", "available")
                                      if key in value}])[-30:]
    atomic(public_file, json.dumps(projection) + "\n", 0o444)


def execute(installation, config_path, action, approval):
    active = installation.private_state()
    state = installation.state
    config = registry.parse(trusted_file(config_path).read_bytes())
    required = {"manifest_url", "signature_url", "public_key", "channel", "policy", "maintenance_hour_utc"}
    registry.require(required <= config.keys() <= required | {"dokploy"}, "Invalid update configuration")
    source = registry.origin(config["manifest_url"])
    registry.require(registry.origin(config["signature_url"]) == source, "Signature origin mismatch")
    key = trusted_file(Path(config["public_key"]))
    data = registry.fetch(config["manifest_url"], registry.MAX_MANIFEST)
    signature = registry.fetch(config["signature_url"], 64)
    now = datetime.now(timezone.utc)
    manifest, fingerprint = registry.verify(data, signature, key, now)
    registry.require(registry.origin(manifest["bundle_url"]) == source, "Package origin mismatch")
    if action == "apply":
        registry.require(approval == fingerprint, "Approval does not identify this signed manifest")
    result = registry.decision(manifest, active, config["channel"], config["policy"], now,
                               config["maintenance_hour_utc"], approved=action == "apply")
    if active.get("extensions") and result == "apply" and action != "apply":
        result = "extension-approval-required"
    fields = {"installed": active["version"], "available": manifest["server_version"],
              "desktop": manifest["desktop_version"], "min_desktop": manifest["min_desktop_version"],
              "channel": config["channel"], "policy": config["policy"],
              "maintenance_hour_utc": config["maintenance_hour_utc"], "notes": manifest["notes"],
              "manifest_sha256": fingerprint, "migration_required": manifest["migration_required"],
              "security": manifest["security"]}
    record(state, result if action != "check" else "checked", **fields, decision=result)
    print(json.dumps({"decision": result, **fields}))
    if action == "check" or result != "apply":
        return
    installation.require_ready()
    deployment = None
    container = installation.compose("ps", "-q", "odoo", capture=True).strip()
    networks = json.loads(run(["docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", container], capture=True))
    if "dokploy" in config:
        dok = config["dokploy"]
        registry.require(set(dok) == {"api_url", "compose_id", "workspace_url", "api_key_file"}, "Invalid Dokploy configuration")
        token_file = trusted_file(Path(dok["api_key_file"]))
        registry.require(not token_file.stat().st_mode & 0o077, "Dokploy API key must be private")
        deployment = DokployDeployment(dok["api_url"], dok["compose_id"], dok["workspace_url"],
                                       token_file.read_text().strip(), installation.project, state)
    else:
        registry.require("dokploy-network" not in networks, "Dokploy requires authorized deployment integration")
    record(state, "downloading", **fields)
    payload = registry.fetch(manifest["bundle_url"], registry.MAX_BUNDLE)
    with tempfile.TemporaryDirectory(prefix="update-", dir=state) as name:
        candidate = Path(name)
        release = unpack(payload, manifest["bundle_sha256"], candidate)
        registry.require((release["version"], release["app"], release["postgres"]) ==
                         (manifest["server_version"], manifest["image"], manifest["postgres_image"]),
                         "Package metadata differs from approved release")
        expected_compose = installation.compose_file.read_text().replace(active["app"], manifest["image"])
        registry.require((candidate / "compose.yaml").read_text() == expected_compose,
                         "Compose changes beyond the approved application image require manual maintenance")
        record(state, "updating", **fields)
        snapshot = installation.upgrade(candidate, migration_required=manifest["migration_required"], deployment=deployment)
    record(state, "installed", **{**fields, "installed": manifest["server_version"],
                                  "last_successful_backup": str(snapshot)})


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path("/opt/saturday-os/state"))
    parser.add_argument("--project", default="saturday-os")
    parser.add_argument("--config", type=Path, default=Path("/etc/saturday-os/updates.json"))
    parser.add_argument("action", choices=("check", "scheduled", "apply"))
    parser.add_argument("--approve", help="Exact SHA256 from check output, required for manual apply")
    args = parser.parse_args()
    installation = Installation(args.state, args.project)
    with project_lock(installation.project):
        installation.private_state()
        try:
            execute(installation, args.config, args.action, args.approve)
        except Exception:
            record(installation.state, "failed")
            print("Update refused or failed. Inspect private installation state and maintenance marker.",
                  file=sys.stderr)
            raise SystemExit(1)


if __name__ == "__main__":
    main()
