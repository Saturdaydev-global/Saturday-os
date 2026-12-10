import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
import unittest

import release_registry as registry


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.key, self.pub = root / "key.pem", root / "pub.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(self.key)], check=True)
        subprocess.run(["openssl", "pkey", "-in", str(self.key), "-pubout", "-out", str(self.pub)], check=True)
        self.now = datetime(2026, 12, 10, 2, tzinfo=timezone.utc)
        self.installed = {"version": "0.1.0", "app": "registry.test/app@sha256:" + "a" * 64,
                          "postgres": "postgres@sha256:" + "b" * 64}
        self.manifest = dict(schema=1, server_version="0.1.1", desktop_version="0.1.0",
                             channel="stable", notes="Synthetic update",
                             image="registry.test/app@sha256:" + "c" * 64,
                             postgres_image=self.installed["postgres"], odoo_major=19, postgres_major=16,
                             min_server_version="0.1.0", min_desktop_version="0.1.0",
                             migration_required=False, security=False,
                             bundle_url="https://registry.test/server.zip",
                             bundle_sha256="d" * 64, expires_at="2026-12-11T00:00:00Z")

    def sign(self, data):
        message = Path(self.temp.name) / "message"
        message.write_bytes(data)
        return subprocess.check_output(["openssl", "pkeyutl", "-sign", "-inkey", str(self.key),
                                        "-rawin", "-in", str(message)])

    def verify(self, **changes):
        data = json.dumps(dict(self.manifest, **changes)).encode()
        return registry.verify(data, self.sign(data), self.pub, self.now)

    def test_real_signature_and_tamper(self):
        data = json.dumps(self.manifest).encode()
        signature = self.sign(data)
        manifest, digest = registry.verify(data, signature, self.pub, self.now)
        self.assertEqual(manifest, self.manifest)
        self.assertEqual(digest, hashlib.sha256(data).hexdigest())
        with self.assertRaises(ValueError):
            registry.verify(data + b" ", signature, self.pub, self.now)
        with self.assertRaises(ValueError):
            registry.verify(data, bytes(64), self.pub, self.now)

    def test_expiry_and_compatibility(self):
        for changes in ({"expires_at": "2026-12-09T00:00:00Z"}, {"odoo_major": 20},
                        {"postgres_major": 17}, {"image": "registry.test/app:latest"},
                        {"min_desktop_version": "0.2.0"}, {"bundle_url": "http://registry.test/a"},
                        {"migration_required": "false"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.verify(**changes)

    def test_policy(self):
        def decide(policy="manual", approved=False, **changes):
            return registry.decision(dict(self.manifest, **changes), self.installed,
                                     "stable", policy, self.now, 2, approved)
        self.assertEqual(decide(), "approval-required")
        self.assertEqual(decide(approved=True), "apply")
        self.assertEqual(decide("scheduled"), "apply")
        self.assertEqual(decide("security"), "not-security")
        self.assertEqual(decide("security", security=True), "apply")
        self.assertEqual(decide("scheduled", migration_required=True), "manual-migration")
        self.assertEqual(decide("scheduled", True, migration_required=True), "apply")
        self.assertEqual(registry.decision(self.manifest, self.installed, "stable", "scheduled",
                                           self.now, 3), "outside-maintenance")
        self.assertEqual(decide(server_version="0.1.0", image=self.installed["app"]), "current")
        for changes in ({"server_version": "0.0.9"}, {"server_version": "0.1.0"},
                        {"channel": "beta"}, {"postgres_image": "postgres@sha256:" + "e" * 64},
                        {"min_server_version": "0.1.1"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                decide(approved=True, **changes)


if __name__ == "__main__":
    unittest.main()
