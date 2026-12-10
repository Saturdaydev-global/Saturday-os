"""Create and mirror a verified backup pair, then rotate completed snapshots."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone

BACKUP = re.compile(r"saturday-\d{8}T\d{6}Z")
PAYLOADS = ("database.dump", "filestore.tar.gz")
MANIFEST = "SHA256SUMS"


def digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"Missing or invalid backup file: {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(directory: Path) -> None:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("Invalid backup directory")
    manifest = directory / MANIFEST
    digest(manifest)
    expected = {f"{digest(directory / name)}  {name}" for name in PAYLOADS}
    lines = manifest.read_text(encoding="ascii").splitlines()
    if len(lines) != len(expected) or set(lines) != expected:
        raise ValueError("Backup checksum mismatch or incomplete manifest")


def sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def mirror(source: Path, target_root: Path) -> Path:
    verify(source)
    if not BACKUP.fullmatch(source.name):
        raise ValueError("Invalid snapshot name")
    final = target_root / source.name
    if final.exists() or final.is_symlink():
        raise FileExistsError(final)
    with tempfile.TemporaryDirectory(prefix=".pending-", dir=target_root) as temporary:
        staged = Path(temporary) / "snapshot"
        staged.mkdir(mode=0o700)
        for name in (*PAYLOADS, MANIFEST, "images.json", *(("PROVENANCE.sha256",) if (source / "PROVENANCE.sha256").exists() else ())):
            original = source / name
            before = digest(original)
            with original.open("rb") as src, (staged / name).open("xb") as dst:
                shutil.copyfileobj(src, dst, 1024 * 1024)
                dst.flush()
                os.fsync(dst.fileno())
            if digest(staged / name) != before:
                raise ValueError(f"Mirror checksum mismatch: {name}")
        verify(staged)
        if (staged / "PROVENANCE.sha256").exists():
            verify_metadata(staged)
        sync_dir(staged)
        staged.rename(final)
        sync_dir(target_root)
    return final


def rotate(root: Path, keep: int) -> None:
    if keep < 1:
        raise ValueError("Retention must preserve at least one backup")
    snapshots = sorted(
        (path for path in root.iterdir()
         if BACKUP.fullmatch(path.name) and path.is_dir() and not path.is_symlink()),
        key=lambda path: path.name,
        reverse=True,
    )
    # Never delete an unrecognized, partial, or corrupt directory automatically.
    for path in snapshots:
        verify(path)
        if (path / "PROVENANCE.sha256").exists():
            verify_metadata(path)
    for path in snapshots[keep:]:
        shutil.rmtree(path)
    sync_dir(root)


def protected_root(variable: str, environment=None) -> Path:
    path = Path((os.environ if environment is None else environment)[variable])
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():
        raise ValueError(f"{variable} must be a preconfigured absolute directory")
    if path.stat().st_mode & 0o077:
        raise ValueError(f"{variable} must not be accessible to group or other users")
    return path.resolve()


def compose(*arguments: str) -> str:
    return subprocess.check_output(["docker", "compose", *arguments], text=True).strip()


def record_images(path: Path) -> None:
    images = {}
    for service in ("db", "odoo"):
        container = compose("ps", "-q", service)
        if not container or "\n" in container:
            raise ValueError(f"Expected one running {service} container")
        image_id = subprocess.check_output(
            ["docker", "inspect", "--format", "{{.Image}}", container], text=True,
        ).strip()
        refs = json.loads(subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image_id],
            text=True,
        ))
        reference = subprocess.check_output(
            ["docker", "inspect", "--format", "{{.Config.Image}}", container], text=True,
        ).strip()
        images[service] = {"image_id": image_id, "repo_digests": refs or [], "reference": reference}
    path.write_text(json.dumps(images, indent=2) + "\n", encoding="utf-8")


def verify_metadata(directory: Path) -> None:
    manifest = directory / "PROVENANCE.sha256"
    digest(manifest)
    expected = digest(directory / "images.json") + "  images.json\n"
    if manifest.read_text(encoding="ascii") != expected:
        raise ValueError("Backup image provenance checksum mismatch")


def validate_roots(environment):
    local = protected_root("SAT_BACKUP_LOCAL_ROOT", environment)
    offsite = protected_root("SAT_BACKUP_OFFSITE_ROOT", environment)
    local_keep = int(environment["SAT_BACKUP_LOCAL_KEEP"])
    offsite_keep = int(environment["SAT_BACKUP_OFFSITE_KEEP"])
    if min(local_keep, offsite_keep) < 1:
        raise ValueError("Retention must be positive")
    if not os.path.ismount(offsite) or local.stat().st_dev == offsite.stat().st_dev:
        raise ValueError("Offsite backup must be a separately mounted filesystem")
    if local in offsite.parents or offsite in local.parents:
        raise ValueError("Backup roots must not overlap")
    return local, offsite, local_keep, offsite_keep


def main(keep_stopped=False):
    os.umask(0o077)
    local, offsite, local_keep, offsite_keep = validate_roots(os.environ)
    os.environ["COMPOSE_FILE"]
    os.environ["COMPOSE_PROJECT_NAME"]
    fd = os.open(local / ".backup.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        name = datetime.now(timezone.utc).strftime("saturday-%Y%m%dT%H%M%SZ")
        snapshot = local / name
        if snapshot.exists() or snapshot.is_symlink():
            raise FileExistsError(snapshot)
        with tempfile.TemporaryDirectory(prefix=".pending-", dir=local) as temporary:
            staged = Path(temporary) / "snapshot"
            metadata = Path(temporary) / "images.json"
            record_images(metadata)
            subprocess.run(
                ["bash", str(Path(__file__).resolve().with_name("backup.sh")), str(staged),
                 *(("--keep-stopped",) if keep_stopped else ())],
                check=True,
            )
            verify(staged)
            metadata.rename(staged / "images.json")
            (staged / "PROVENANCE.sha256").write_text(
                digest(staged / "images.json") + "  images.json\n", encoding="ascii")
            verify_metadata(staged)
            for file in (*PAYLOADS, MANIFEST, "images.json", "PROVENANCE.sha256"):
                with (staged / file).open("rb") as stream:
                    os.fsync(stream.fileno())
            sync_dir(staged)
            staged.rename(snapshot)
            sync_dir(local)
        mirror(snapshot, offsite)
        rotate(local, local_keep)
        rotate(offsite, offsite_keep)
        print(f"Verified local and offsite backup completed: {name}")
        return snapshot


if __name__ == "__main__":
    main()
