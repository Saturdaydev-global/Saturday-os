"""Public desktop compatibility handshake against disposable Odoo, no credentials required."""
import json
import os
import unittest
from urllib.parse import urlparse
from urllib.request import urlopen

class DesktopIdentityAcceptance(unittest.TestCase):
    def test_public_identity_and_no_cache(self):
        if os.environ.get("SAT_QA_DISPOSABLE") != "1":
            raise RuntimeError("Run only against a disposable QA server")
        base = os.environ.get("SAT_QA_URL", "http://127.0.0.1:8069")
        if urlparse(base).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise RuntimeError("Refusing a non-disposable remote server")
        with urlopen(base + "/sat/api/desktop-identity", timeout=10) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("no-store", response.headers["Cache-Control"])
            data = json.load(response)
        self.assertEqual(data["product"], "saturday-os")
        self.assertEqual(data["protocol"], 1)
        self.assertRegex(data["instance"], r"^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")
        self.assertNotIn("password", data)
        self.assertNotIn("token", data)
