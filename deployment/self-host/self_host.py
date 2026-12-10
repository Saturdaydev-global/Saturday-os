#!/usr/bin/env python3
import argparse
import configparser
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from uuid import UUID
from datetime import datetime, timezone

import backup_cycle
from extension_policy import plan, validate

BUNDLE = Path(__file__).resolve().parent
CONFIG = "/etc/odoo/odoo.conf"
HEX = re.compile(r"[0-9a-f]{64}")
PROJECT = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}")
IMAGE = re.compile(r"[a-z0-9][a-z0-9./:_-]*@sha256:[0-9a-f]{64}")


class Refusal(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Refusal(message)


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, content, mode=0o600):
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def digest(path):
    require(path.is_file() and not path.is_symlink(), "Invalid package file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_bundle(directory):
    manifest = directory / "SHA256SUMS"
    require(manifest.is_file() and not manifest.is_symlink(), "Missing package checksums")
    entries = {}
    for line in manifest.read_text(encoding="ascii").splitlines():
        checksum, separator, name = line.partition("  ")
        require(separator and HEX.fullmatch(checksum) and re.fullmatch(r"[A-Za-z0-9_.-]+", name)
                and name not in (".", "..", "SHA256SUMS") and name not in entries,
                "Invalid package checksum entry")
        require(digest(directory / name) == checksum, "Package checksum mismatch: " + name)
        entries[name] = checksum
    require({"compose.yaml", "release.json", "self_host.py", "initial_admin.py",
             "backup.sh", "restore.sh", "backup_cycle.py", "provision_db.sh"} <= entries.keys(),
            "Incomplete package")
    release = json.loads((directory / "release.json").read_text())
    require(re.fullmatch(r"\d+\.\d+\.\d+", release["version"])
            and re.fullmatch(r"[0-9a-f]{40}", release["revision"])
            and release["architecture"] == "linux/amd64"
            and all(re.fullmatch(r"sha256:[0-9a-f]{64}", release[k]) for k in ("app_id", "postgres_id"))
            and all(IMAGE.fullmatch(release[k]) for k in ("app", "postgres"))
            and release["compose_sha256"] == entries["compose.yaml"], "Invalid release metadata")
    extensions = validate(release.get("extensions", {}), release["version"])
    require((bool(extensions) and IMAGE.fullmatch(release.get("core_image", "")))
            or (not extensions and "core_image" not in release), "Invalid derived core metadata")
    return release


def run(command, *, capture=False, data=None, env=None):
    return subprocess.run(command, input=data, text=True, check=True,
                          stdout=subprocess.PIPE if capture else None,
                          env=env).stdout


@contextlib.contextmanager
def project_lock(project):
    path = Path("/tmp") / ("saturday-os-" + project + ".lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as lock:
        require(os.fstat(lock.fileno()).st_uid == os.geteuid(), "Project lock has another owner")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Installation:
    def __init__(self, state, project):
        require(PROJECT.fullmatch(project), "Invalid Compose project name")
        require(state.is_absolute() and state == state.resolve(), "Use an absolute non-symlink state path")
        self.state = state
        self.project = project
        self.control = state / "control"
        self.compose_file = state / "compose.yaml"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("COMPOSE_") and k not in ("SAT_STATE_DIR", "SAT_PROJECT_NAME")}
        self.env.update(COMPOSE_DISABLE_ENV_FILE="1", SAT_STATE_DIR=str(state), SAT_PROJECT_NAME=project,
                        COMPOSE_FILE=str(self.compose_file), COMPOSE_PROJECT_NAME=project)

    def compose(self, *args, capture=False, data=None, file=None):
        return run(["docker", "compose", "--project-name", self.project, "--file",
                    str(file or self.compose_file), *args], capture=capture, data=data, env=self.env)

    def project_has_resources(self):
        label = "label=com.docker.compose.project=" + self.project
        containers = run(["docker", "ps", "-aq", "--filter", label], capture=True)
        volumes = run(["docker", "volume", "ls", "-q", "--filter", label], capture=True)
        return bool(containers.strip() or volumes.strip())

    def private_state(self):
        require(self.state.is_dir() and self.state.stat().st_uid == os.geteuid()
                and not self.state.stat().st_mode & 0o077, "State must be owned by the installer and private")
        require((self.state / "project").read_text().strip() == self.project,
                "State belongs to another Compose project")
        for directory in (self.state / "secrets", self.control):
            require(directory.is_dir() and not directory.is_symlink(), "Invalid state directory")
        require(not (self.state / "secrets").stat().st_mode & 0o077, "Secret directory is not private")
        for name in ("pg-password", "pg-admin-password", "odoo.conf"):
            file = self.state / "secrets" / name
            require(file.is_file() and not file.is_symlink() and file.stat().st_uid == os.geteuid()
                    and file.stat().st_mode & 0o777 == 0o444, "Missing or unsafe credential file")
        password = (self.state / "secrets" / "pg-password").read_text().strip()
        pg_admin = (self.state / "secrets" / "pg-admin-password").read_text().strip()
        config = configparser.ConfigParser(interpolation=None)
        with (self.state / "secrets" / "odoo.conf").open() as source:
            config.read_file(source)
        options = config["options"]
        require(HEX.fullmatch(password) and options["db_password"] == password
                and HEX.fullmatch(options["admin_passwd"]) and HEX.fullmatch(pg_admin)
                and len({password, pg_admin, options["admin_passwd"]}) == 3,
                "Inconsistent installation credentials")
        expected = json.loads((self.state / "secrets/checksums.json").read_text())
        require(expected == {name: digest(self.state / "secrets" / name)
                             for name in ("pg-password", "pg-admin-password", "odoo.conf")},
                "Credential files changed; approved recovery or rotation required")
        metadata = json.loads((self.state / "release.json").read_text())
        require(digest(self.compose_file) == metadata["compose_sha256"], "Active Compose was modified")
        return metadata

    def create_state(self, bundle, release):
        require(not self.project_has_resources(), "Existing project resources without state; recovery required")
        self.state.parent.mkdir(parents=True, exist_ok=True)
        staged = Path(tempfile.mkdtemp(prefix=".saturday-install-", dir=self.state.parent))
        try:
            (staged / "secrets").mkdir(mode=0o700)
            (staged / "control").mkdir(mode=0o755)
            (staged / "control").chmod(0o755)
            # Container UIDs differ; only the explicitly mounted file is readable inside
            # each container. The host parent and secrets directory are both 0700.
            db, pg_admin, master, admin = (secrets.token_hex(32) for _ in range(4))
            atomic(staged / "secrets/pg-password", db + "\n", 0o444)
            atomic(staged / "secrets/pg-admin-password", pg_admin + "\n", 0o444)
            atomic(staged / "secrets/initial-admin", admin + "\n", 0o444)
            config = (
                "[options]\nadmin_passwd = " + master + "\ndb_password = " + db +
                "\ndb_host = db\ndb_port = 5432\ndb_user = odoo\ndb_name = saturday\n"
                "dbfilter = ^saturday$\nlist_db = False\nproxy_mode = True\n"
                "addons_path = /mnt/extra-addons\ndata_dir = /var/lib/odoo\n"
                "workers = 0\nmax_cron_threads = 1\n"
            )
            atomic(staged / "secrets/odoo.conf", config, 0o444)
            atomic(staged / "secrets/checksums.json", json.dumps({
                name: digest(staged / "secrets" / name) for name in ("pg-password", "pg-admin-password", "odoo.conf")
            }) + "\n")
            atomic(staged / "control/identity", "", 0o444)
            atomic(staged / "control/release", release["version"] + "\n" + release["revision"] + "\n", 0o444)
            atomic(staged / "project", self.project + "\n")
            atomic(staged / "compose.yaml", (bundle / "compose.yaml").read_text())
            atomic(staged / "release.json", json.dumps(release) + "\n")
            staged.rename(self.state)
            sync_dir(self.state.parent)
        finally:
            if staged.exists():
                shutil.rmtree(staged)

    def provision_database(self, bundle):
        run(["bash", str(bundle / "provision_db.sh")], env=self.env)

    def probe(self):
        value = self.compose("run", "--rm", "-T", "--no-deps", "odoo", "probe", capture=True).strip()
        return value if value == "absent" else str(UUID(value))

    def native(self, *args, data=None, extra=(), file=None):
        return self.compose("run", "--rm", "-T", "--no-deps", *extra,
                            "--entrypoint", "odoo", "odoo", *args, data=data, file=file)

    def require_ready(self):
        identity = (self.control / "identity").read_text().strip()
        require(identity and not (self.control / "maintenance").exists()
                and self.probe() == identity, "Installation is not ready")
        return identity

    def backup_config(self, local, offsite, local_keep, offsite_keep):
        self.private_state()
        values = dict(SAT_BACKUP_LOCAL_ROOT=str(local), SAT_BACKUP_OFFSITE_ROOT=str(offsite),
                      SAT_BACKUP_LOCAL_KEEP=str(local_keep), SAT_BACKUP_OFFSITE_KEEP=str(offsite_keep))
        backup_cycle.validate_roots(values)
        atomic(self.state / "backup.json", json.dumps(values) + "\n")
        print("Backup destinations and retention validated; schedule backup using the packaged units.")

    def backup(self, keep_stopped=False):
        self.private_state()
        self.require_ready()
        self.health()
        values = json.loads((self.state / "backup.json").read_text())
        environment = dict(self.env, **values)
        # Reuse the same project lock for upgrades and the scheduled backup command.
        original = dict(os.environ)
        if keep_stopped:
            atomic(self.control / "maintenance", "Pre-upgrade backup in progress\n", 0o444)
        try:
            os.environ.clear()
            os.environ.update(environment)
            snapshot = backup_cycle.main(keep_stopped=keep_stopped)
            atomic(self.control / "backup-status.json", json.dumps({"completed_at": datetime.now(timezone.utc).isoformat()}) + "\n", 0o444)
        except BaseException:
            if keep_stopped:
                self.compose("stop", "odoo")
            raise
        finally:
            os.environ.clear()
            os.environ.update(original)
        if not keep_stopped:
            self.wait_health()
        return snapshot

    def upgrade(self, bundle, migration_required=True, extension_only=False, deployment=None):
        active = self.private_state()
        self.require_ready()
        release = verify_bundle(bundle)
        additions, upgrades = plan(active.get("extensions", {}), release.get("extensions", {}), release["version"])
        old_version = tuple(map(int, active["version"].split(".")))
        new_version = tuple(map(int, release["version"].split(".")))
        if extension_only:
            require(new_version == old_version and release["revision"] == active["revision"]
                    and release.get("core_image") == active.get("core_image", active["app"])
                    and (additions or upgrades), "Extension-only update requires unchanged core and newer extension")
        else:
            require(new_version > old_version, "Upgrade requires a newer approved version")
        require(migration_required or not (additions or upgrades),
                "Extension installation or upgrade requires explicit migration approval")
        require((bundle / "compose.yaml").read_text() ==
                self.compose_file.read_text().replace(active["app"], release["app"]),
                "Unexpected Compose changes require separate maintenance")
        require(release["postgres"] == active["postgres"],
                "PostgreSQL image changes require a separately rehearsed database upgrade")
        candidate = bundle / "compose.yaml"
        self.compose("config", "--quiet", file=candidate)
        self.compose("pull", "odoo", file=candidate)
        self.check_catalog(release, candidate)
        major = self.compose("run", "--rm", "-T", "--no-deps", "--entrypoint", "python3",
                             "odoo", "-c", "import odoo.release; print(odoo.release.version_info[0])",
                             capture=True, file=candidate).strip()
        require(major == "19", "Automatic Odoo major version changes are not supported")
        if not migration_required:
            candidate_identity = self.compose("run", "--rm", "-T", "--no-deps", "odoo", "probe",
                                              capture=True, file=candidate).strip()
            require(candidate_identity == (self.control / "identity").read_text().strip(),
                    "Candidate needs an explicit migration")
        if deployment is not None:
            deployment.preflight(self.compose_file.read_text(), (self.control / "identity").read_text().strip())
        snapshot = self.backup(keep_stopped=True)
        atomic(self.control / "maintenance", "Upgrade in progress\n", 0o444)
        try:
            self.compose("stop", "odoo")
            if migration_required:
                modules = [] if extension_only else ["saturday_ops"]
                modules += upgrades
                args = []
                if modules:
                    args += ["-u", ",".join(modules)]
                if additions:
                    args += ["-i", ",".join(additions)]
                self.native("-c", CONFIG, "-d", "saturday", *args, "--without-demo=all",
                            "--max-cron-threads=0", "--stop-after-init", "--no-http", file=candidate)
            # The upstream Odoo image declares /mnt/extra-addons as an anonymous
            # volume. Compose recreation can carry the old code into a new image.
            # Remove ONLY the stopped application container, without -v.
            # The named database and filestore volumes and old anonymous volume
            # remain intact; the next container gets fresh image addon files.
            self.compose("rm", "-f", "odoo")
            atomic(self.compose_file, candidate.read_text())
            atomic(self.state / "release.json", json.dumps(release) + "\n")
            require(self.probe() == (self.control / "identity").read_text().strip(),
                    "Migration changed database identity")
            atomic(self.control / "release", release["version"] + "\n" + release["revision"] + "\n", 0o444)
            if deployment is not None:
                deployment.stage(candidate.read_text())
            (self.control / "maintenance").unlink()
            sync_dir(self.control)
            require(self.compose("run", "--rm", "-T", "--no-deps", "odoo", "ready",
                                 capture=True).strip() == (self.control / "identity").read_text().strip(),
                    "Candidate readiness mismatch before service startup")
            if deployment is None:
                self.compose("up", "-d", "--wait", "odoo")
            else:
                deployment.deploy(candidate.read_text(), (self.control / "identity").read_text().strip())
            self.health()
        except BaseException:
            atomic(self.control / "maintenance", "Upgrade failed; isolated recovery required\n", 0o444)
            self.compose("stop", "odoo")
            raise
        print("Upgrade verified; retain pre-upgrade snapshot:", snapshot)
        return snapshot

    def restore(self, bundle, snapshot):
        release = verify_bundle(bundle)
        require(self.project.startswith("restore-"), "Restore requires a new restore-* project")
        require(not self.state.exists() and not self.project_has_resources(),
                "Restore target must be completely new")
        backup_cycle.verify(snapshot)
        backup_cycle.verify_metadata(snapshot)
        images = json.loads((snapshot / "images.json").read_text())
        require(images["odoo"]["reference"] == release["app"]
                and images["db"]["reference"] == release["postgres"]
                and images["odoo"]["image_id"] == release["app_id"]
                and images["db"]["image_id"] == release["postgres_id"],
                "Recovery package does not match the backed-up image references")
        self.create_state(bundle, release)
        atomic(self.control / "maintenance", "Isolated restoration\n", 0o444)
        self.compose("pull")
        run(["bash", str(bundle / "restore.sh"), str(snapshot), "--new-instance"],
            env=dict(self.env, SAT_DB_PROVISION_SCRIPT=str(bundle / "provision_db.sh")))
        actual = self.probe()
        require(actual != "absent", "Restored database is missing")
        atomic(self.control / "identity", actual + "\n", 0o444)
        (self.state / "secrets/initial-admin").unlink()
        # Do not start the restored service or run cron on a cloned database.
        print("Isolated restore staged; inspect records and attachments through the native shell.")
        print("Maintenance remains active. No public route or automatic cutover was created.")

    def check_catalog(self, release, file=None):
        actual = json.loads(self.compose("run", "--rm", "-T", "--no-deps", "odoo",
                                         "catalog", capture=True, file=file))
        require(actual == release.get("extensions", {}), "Image extension inventory differs from package")

    def running_images(self, release):
        for service, key in (("db", "postgres_id"), ("odoo", "app_id")):
            container = self.compose("ps", "-q", service, capture=True).strip()
            require(container and "\n" not in container, "Expected one running " + service)
            image = run(["docker", "inspect", "--format", "{{.Image}}", container], capture=True).strip()
            require(image == release[key], "Running image differs from approved package")

    def health(self):
        release = self.private_state()
        self.running_images(release)
        self.compose("exec", "-T", "odoo", "python3", "/usr/local/bin/saturday-start.py", "health")
        print("Saturday OS database and application identity verified")

    def wait_health(self):
        for attempt in range(60):
            try:
                self.health()
                return
            except (Refusal, subprocess.CalledProcessError):
                if attempt == 59:
                    raise
                time.sleep(2)

    def install(self, bundle):
        release = verify_bundle(bundle)
        fresh = not self.state.exists()
        if fresh:
            self.create_state(bundle, release)
        active = self.private_state()
        require(active == release, "Use the matching installed package or explicit upgrade")
        require(not (self.control / "maintenance").exists(), "Maintenance or recovery is active")
        identity = (self.control / "identity").read_text().strip()
        if identity:
            for suffix in ("pgdata", "odoofiles"):
                volume = self.project + "_" + suffix
                run(["docker", "volume", "inspect", "--format", "{{.Name}}", volume], capture=True)
        self.compose("config", "--quiet")
        if identity:
            running = self.compose("ps", "--status", "running", "--services", capture=True).splitlines()
            if "db" in running and "odoo" in running:
                self.require_ready()
                self.wait_health()
                print("Existing installation verified; credentials and volumes unchanged.")
                return
        self.compose("pull")
        self.compose("up", "-d", "--wait", "db")
        self.check_catalog(release)
        identity = (self.control / "identity").read_text().strip()
        if fresh:
            require(not identity, "Unexpected identity on fresh installation")
            self.provision_database(bundle)
            modules = ",".join(["saturday_ops", *sorted(release.get("extensions", {}))])
            self.native("-c", CONFIG, "-d", "saturday", "-i", modules,
                        "--without-demo=all", "--max-cron-threads=0", "--stop-after-init", "--no-http")
            admin_file = self.state / "secrets/initial-admin"
            self.native("shell", "-c", CONFIG, "-d", "saturday", "--no-http",
                        "--max-cron-threads=0", data=(bundle / "initial_admin.py").read_text(),
                        extra=("-v", str(admin_file) + ":/run/saturday-initial-admin:ro"))
            actual = self.probe()
            require(actual != "absent", "Initialization did not complete")
        else:
            actual = self.probe()
            require(actual != "absent", "Database missing from existing installation; recovery required")
            if identity:
                require(identity == actual, "Database identity changed; recovery required")
        # A crash after the atomic administrator transaction can be resumed by
        # checking the actual module, administrator completion and database UUID.
        atomic(self.control / "identity", actual + "\n", 0o444)
        self.compose("up", "-d", "--wait", "odoo")
        self.health()
        print("Initial login: admin. Private initial password file:", self.state / "secrets/initial-admin")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Saturday OS private host installation")
    parser.add_argument("--state", type=Path, default=Path("/opt/saturday-os/state"))
    parser.add_argument("--project", default="saturday-os")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("install", "health", "admin", "backup"):
        commands.add_parser(name)
    backup = commands.add_parser("backup-config")
    backup.add_argument("local", type=Path)
    backup.add_argument("offsite", type=Path)
    backup.add_argument("local_keep", type=int)
    backup.add_argument("offsite_keep", type=int)
    upgrade = commands.add_parser("upgrade")
    upgrade.add_argument("bundle", type=Path)
    extensions = commands.add_parser("extensions")
    extensions.add_argument("bundle", type=Path)
    for name in ("restore", "rollback"):
        restore = commands.add_parser(name)
        restore.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    installation = Installation(args.state, args.project)
    with project_lock(installation.project):
        if args.command == "install":
            installation.install(BUNDLE)
        elif args.command == "backup-config":
            installation.backup_config(args.local, args.offsite, args.local_keep, args.offsite_keep)
        elif args.command == "backup":
            installation.backup()
        elif args.command in ("upgrade", "extensions"):
            installation.upgrade(args.bundle.resolve(), extension_only=args.command == "extensions")
        elif args.command in ("restore", "rollback"):
            installation.restore(BUNDLE, args.snapshot.resolve())
        else:
            installation.private_state()
            if args.command == "health":
                installation.health()
            else:
                installation.require_ready()
                initial = installation.state / "secrets/initial-admin"
                if initial.is_file():
                    print("Initial login: admin. Retrieve the password privately from:", initial)
                else:
                    print("Initial password file was removed; use the current administrator credentials.")
                print("If already changed, use the current password. No credentials were overwritten.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Never include a subprocess argument list or driver/configuration error.
        if isinstance(error, Refusal):
            print("Installation refused:", error, file=sys.stderr)
        else:
            print("Installation operation failed; private state was not reset.", file=sys.stderr)
        sys.exit(1)
