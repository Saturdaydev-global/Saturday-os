import json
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
    def test_secure_install(self):
        compose = (ROOT / "deployment/compose.yaml").read_text()
        init = (ROOT / "deployment/initialize.sh").read_text()
        workflow = (ROOT / ".github/workflows/verify.yml").read_text()
        self.assertNotIn("-i saturday_ops", compose)
        self.assertIn("SELECT 1 FROM pg_database", init)
        self.assertIn("Database saturday already exists", init)
        for item in ["SATURDAY_IMAGE_DIGEST", "POSTGRES_IMAGE_DIGEST", "ODOO_CONFIG_PATH", "pgdata:", "odoofiles:"]:
            self.assertIn(item, compose)
        for item in ["initialize.sh", "backup.sh", "restore.sh", "INSTALL-DOKPLOY.md", "RELEASE-NOTES-0.1.0.md", "LICENSING.md", "SHA256SUMS"]:
            self.assertIn(item, workflow)
