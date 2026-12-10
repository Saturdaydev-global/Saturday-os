import hashlib
import importlib.util
import json
import tempfile
import sys
from unittest.mock import patch
import zipfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
class ReleasePackage(unittest.TestCase):
    def test_generic_client(self):
        code = (ROOT / "frontend/src-tauri/src/main.rs").read_text()
        conf = json.loads((ROOT / "frontend/src-tauri/tauri.conf.json").read_text())
        cap = json.loads((ROOT / "frontend/src-tauri/capabilities/setup.json").read_text())
        self.assertNotIn('env!("SAT_APP_URL")', code)
        self.assertIn('WebviewUrl::App("setup.html".into())', code)
        self.assertIn("data_directory(directory)", code)
        self.assertEqual(conf["app"]["security"]["capabilities"], ["setup"])
        self.assertEqual(cap["windows"], ["setup"])
        self.assertNotIn("remote", cap)
    def test_versioned_package(self):
        spec = importlib.util.spec_from_file_location(
            "build_bundle", ROOT / "deployment/self-host/build_bundle.py")
        builder = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', [str(ROOT / 'deployment/self-host'), *sys.path]):
            spec.loader.exec_module(builder)
        app = "example.invalid/saturday@sha256:" + "a" * 64
        postgres = "postgres@sha256:" + "b" * 64
        revision = "c" * 40
        version = "0.1.0"
        app_info = {"Id": "sha256:" + "d" * 64, "Config": {"Labels": {
            "org.opencontainers.image.version": version,
            "org.opencontainers.image.revision": revision}}}
        db_info = {"Id": "sha256:" + "e" * 64}
        # Serialization-only test. The self-host-package job pulls and runs
        # real digest references, not these synthetic fixtures.
        with tempfile.TemporaryDirectory() as directory, patch.object(
                builder, "inspect", side_effect=[app_info, db_info]):
            output = Path(directory) / "server.zip"
            builder.build(output, version, revision, app, postgres)
            with zipfile.ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertTrue(set(builder.GUIDES) <= names)
                self.assertTrue({"self_host.py", "initial_admin.py", "provision_db.sh", "backup.sh",
                                 "restore.sh", "backup_cycle.py", "saturday-backup.timer",
                                 "saturday-backup.service", "saturday-backup-alert.service",
                                 "release_registry.py", "server_updates.py", "layer_delta.py",
                                 "saturday-update.service", "saturday-update.timer", "extension_policy.py", "EXTENSIONS.md"} <= names)
                compose = archive.read("compose.yaml").decode()
                self.assertIn(app, compose)
                self.assertIn(postgres, compose)
                for forbidden in ("SATURDAY_IMAGE_DIGEST", "POSTGRES_IMAGE_DIGEST",
                                  "ODOO_CONFIG_PATH", "DB_PASSWORD", "__APP_IMAGE__", "__POSTGRES_IMAGE__"):
                    self.assertNotIn(forbidden, compose)
                self.assertNotIn("ports:", compose)
                release = json.loads(archive.read("release.json"))
                self.assertEqual(release["revision"], revision)
                self.assertEqual(release["compose_sha256"], hashlib.sha256(archive.read("compose.yaml")).hexdigest())
                manifest = archive.read("SHA256SUMS").decode().splitlines()
                self.assertEqual(set(manifest), {
                    hashlib.sha256(archive.read(name)).hexdigest() + "  " + name
                    for name in names - {"SHA256SUMS"}
                })
        workflow = (ROOT / ".github/workflows/verify.yml").read_text()
        self.assertIn("self-host-package", workflow)
        self.assertIn("deployment/self-host/rehearsal.sh", workflow)
