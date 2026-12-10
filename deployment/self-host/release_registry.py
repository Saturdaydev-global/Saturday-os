"""Verify an explicitly promoted, detached-signature release manifest."""
import hashlib
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

MAX_MANIFEST = 65536
MAX_BUNDLE = 32 * 1024 * 1024
HEX = re.compile(r"[0-9a-f]{64}")
IMAGE = re.compile(r"[a-z0-9][a-z0-9./:_-]*@sha256:[0-9a-f]{64}")
VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def version(value):
    require(isinstance(value, str) and VERSION.fullmatch(value), "Invalid version")
    return tuple(map(int, value.split(".")))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def parse(data):
    return json.loads(data, object_pairs_hook=unique_object)


def origin(url):
    require(isinstance(url, str) and len(url) <= 2048, "Invalid HTTPS URL")
    parts = urlsplit(url)
    require(parts.scheme == "https" and parts.hostname and not parts.username
            and not parts.password and not parts.fragment, "HTTPS URL required")
    return parts.hostname.lower(), parts.port or 443


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Release endpoint must not redirect")


def fetch(url, limit):
    origin(url)
    with build_opener(NoRedirect()).open(url, timeout=30) as response:
        data = response.read(limit + 1)
    require(len(data) <= limit, "Release response exceeds size limit")
    return data


def verify(data, signature, public_key, now=None):
    require(0 < len(data) <= MAX_MANIFEST and len(signature) == 64,
            "Invalid manifest or Ed25519 signature length")
    with tempfile.TemporaryDirectory() as directory:
        message = Path(directory) / "manifest"
        proof = Path(directory) / "signature"
        message.write_bytes(data)
        proof.write_bytes(signature)
        result = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey",
                                 str(public_key), "-rawin", "-in", str(message),
                                 "-sigfile", str(proof)], capture_output=True, timeout=10)
        require(result.returncode == 0, "Release signature verification failed")
    manifest = parse(data)
    require(isinstance(manifest, dict) and set(manifest) == {
        "schema", "server_version", "desktop_version", "channel", "notes", "image",
        "postgres_image", "odoo_major", "postgres_major", "min_server_version",
        "min_desktop_version", "migration_required", "security", "bundle_url",
        "bundle_sha256", "expires_at"
    }, "Unsupported release manifest")
    require(type(manifest["schema"]) is int and manifest["schema"] == 1, "Unsupported schema")
    server = version(manifest["server_version"])
    require(version(manifest["min_server_version"]) < server, "Invalid server compatibility")
    require(version(manifest["min_desktop_version"]) <= version(manifest["desktop_version"]),
            "Invalid desktop compatibility")
    require(manifest["channel"] in ("stable", "beta"), "Invalid channel")
    require(isinstance(manifest["notes"], str) and 0 < len(manifest["notes"]) <= 16000,
            "Missing or oversized release notes")
    require(all(isinstance(manifest[k], str) and IMAGE.fullmatch(manifest[k])
                for k in ("image", "postgres_image")), "Immutable image references required")
    require(type(manifest["odoo_major"]) is int and manifest["odoo_major"] == 19
            and type(manifest["postgres_major"]) is int and manifest["postgres_major"] == 16,
            "Major platform updates are not supported")
    require(all(type(manifest[k]) is bool for k in ("migration_required", "security")),
            "Invalid release classification")
    require(isinstance(manifest["bundle_sha256"], str) and HEX.fullmatch(manifest["bundle_sha256"]),
            "Invalid package checksum")
    origin(manifest["bundle_url"])
    expiry = datetime.strptime(manifest["expires_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(expiry > (now or datetime.now(timezone.utc)), "Release manifest expired")
    return manifest, hashlib.sha256(data).hexdigest()


def decision(manifest, installed, channel, policy, now, maintenance_hour, approved=False):
    require(channel in ("stable", "beta") and policy in ("manual", "scheduled", "security"),
            "Invalid local policy")
    require(type(maintenance_hour) is int and 0 <= maintenance_hour <= 23,
            "Maintenance hour must be UTC 0–23")
    require(manifest["channel"] == channel, "Release channel mismatch")
    require(manifest["postgres_image"] == installed["postgres"], "PostgreSQL image change refused")
    current = version(installed["version"])
    candidate = version(manifest["server_version"])
    require(candidate >= current, "Release downgrade refused")
    if candidate == current:
        require(manifest["image"] == installed["app"], "Version reuse with different image refused")
        return "current"
    require(current >= version(manifest["min_server_version"]), "Intermediate server upgrade required")
    if approved:
        return "apply"
    if manifest["migration_required"]:
        return "manual-migration"
    if policy == "manual":
        return "approval-required"
    if policy == "security" and not manifest["security"]:
        return "not-security"
    if now.hour != maintenance_hour:
        return "outside-maintenance"
    return "apply"
