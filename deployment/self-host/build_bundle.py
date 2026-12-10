import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

from extension_policy import validate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REF = re.compile(r"[a-z0-9][a-z0-9./:_-]*@sha256:[0-9a-f]{64}")
GUIDES = (
    "01-DOKPLOY.md", "02-COMPOSE-HTTPS.md", "03-WINDOWS.md", "04-PWA.md",
    "05-BUSINESS-SETUP.md", "06-BACKUP-RECOVERY.md", "07-UPDATES.md",
    "08-ROLLBACK.md", "09-TROUBLESHOOTING.md",
)


def inspect(reference):
    if not REF.fullmatch(reference):
        raise ValueError("Use an exact registry digest reference")
    subprocess.run(["docker", "pull", "--platform", "linux/amd64", reference], check=True)
    result = json.loads(subprocess.check_output(["docker", "image", "inspect", reference]))[0]
    if (result["Os"], result["Architecture"]) != ("linux", "amd64"):
        raise ValueError("Release image must be linux/amd64")
    return result


def build(output, version, revision, app, postgres):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Invalid version or source revision")
    app_info, db_info = inspect(app), inspect(postgres)
    labels = app_info["Config"]["Labels"]
    if (labels["org.opencontainers.image.version"], labels["org.opencontainers.image.revision"]) != (version, revision):
        raise ValueError("Application image provenance does not match release")
    extensions = validate(json.loads(labels.get("org.saturday.extensions", "{}")), version)
    core = labels.get("org.saturday.core.image")
    if extensions:
        if not core or not REF.fullmatch(core):
            raise ValueError("Extension image requires immutable core base")
        core_info = inspect(core)
        core_labels = core_info["Config"]["Labels"]
        if (core_labels["org.opencontainers.image.version"], core_labels["org.opencontainers.image.revision"]) != (version, revision):
            raise ValueError("Extension core provenance differs")
        base_layers = core_info["RootFS"]["Layers"]
        if not base_layers or app_info["RootFS"]["Layers"][:len(base_layers)] != base_layers:
            raise ValueError("Extension image does not reuse the exact approved core layers")
    elif core:
        raise ValueError("Unexpected core base label without extensions")
    compose = (HERE / "compose.template.yaml").read_text().replace("__APP_IMAGE__", app).replace(
        "__POSTGRES_IMAGE__", postgres).encode()
    release = dict(version=version, revision=revision, app=app, postgres=postgres,
                   architecture="linux/amd64", app_id=app_info["Id"], postgres_id=db_info["Id"],
                   compose_sha256=hashlib.sha256(compose).hexdigest())
    if extensions:
        release.update(extensions=extensions, core_image=core)
    payloads = {"compose.yaml": compose, "release.json": (json.dumps(release, indent=2) + "\n").encode()}
    sources = [HERE / "dokploy_deploy.py", HERE / "extension_policy.py", HERE / "release_registry.py", HERE / "server_updates.py", HERE / "layer_delta.py",
               HERE / "saturday-update.service", HERE / "saturday-update.timer",
               HERE / "self_host.py", HERE / "initial_admin.py", HERE / "provision_db.sh", HERE / "INSTALL.md",
               *[HERE / "guides" / name for name in GUIDES],
               *[ROOT / "deployment" / name for name in ("backup.sh", "restore.sh", "backup_cycle.py")],
               *sorted((ROOT / "deployment/systemd").glob("saturday-backup*")),
               ROOT / "docs/LICENSING.md", ROOT / "docs/EXTENSIONS.md"]
    for source in sources:
        payloads[source.name] = source.read_bytes()
    payloads["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(payloads.items())
    ).encode("ascii")
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payloads.items()):
            archive.writestr(name, data)
    print(f"Built {output.name}: {app} / {postgres}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--version", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--app", required=True)
    parser.add_argument("--postgres", required=True)
    args = parser.parse_args()
    build(args.output, args.version, args.revision, args.app, args.postgres)
