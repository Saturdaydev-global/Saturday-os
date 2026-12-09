import hashlib
from pathlib import Path
import tempfile
import unittest

from deployment.backup_cycle import MANIFEST, PAYLOADS, mirror, rotate, verify


def snapshot(root: Path, name: str) -> Path:
    directory = root / name
    directory.mkdir()
    lines = []
    for filename in PAYLOADS:
        data = ("synthetic " + filename).encode()
        (directory / filename).write_bytes(data)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {filename}")
    (directory / MANIFEST).write_text("\n".join(lines) + "\n", encoding="ascii")
    (directory / "images.json").write_text("{}")
    return directory


class BackupCycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.local = Path(self.tmp.name) / "local"
        self.remote = Path(self.tmp.name) / "remote"
        self.local.mkdir()
        self.remote.mkdir()

    def test_copy_pair_and_metadata(self):
        source = snapshot(self.local, "saturday-20261209T000000Z")
        target = mirror(source, self.remote)
        verify(target)
        self.assertEqual({p.name for p in target.iterdir()},
                         {*PAYLOADS, MANIFEST, "images.json"})
        self.assertEqual((target / "images.json").read_bytes(),
                         (source / "images.json").read_bytes())
        with self.assertRaises(FileExistsError):
            mirror(source, self.remote)

    def test_corrupt_or_incomplete_pair_never_published(self):
        source = snapshot(self.local, "saturday-20261209T000000Z")
        (source / "filestore.tar.gz").write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            mirror(source, self.remote)
        self.assertEqual(list(self.remote.iterdir()), [])
        (source / "filestore.tar.gz").unlink()
        with self.assertRaises(ValueError):
            mirror(source, self.remote)
        self.assertEqual(list(self.remote.iterdir()), [])

    def test_symlink_is_not_followed(self):
        source = snapshot(self.local, "saturday-20261209T000000Z")
        file = source / "database.dump"
        file.unlink()
        file.symlink_to(source / "filestore.tar.gz")
        with self.assertRaises(ValueError):
            mirror(source, self.remote)
        self.assertEqual(list(self.remote.iterdir()), [])

    def test_rotation_keeps_newest_and_ignores_unrelated(self):
        old = snapshot(self.local, "saturday-20261207T000000Z")
        recent = snapshot(self.local, "saturday-20261208T000000Z")
        latest = snapshot(self.local, "saturday-20261209T000000Z")
        unrelated = self.local / "manual-archive"
        unrelated.mkdir()
        rotate(self.local, 2)
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
        self.assertTrue(latest.exists())
        self.assertTrue(unrelated.exists())

    def test_corruption_blocks_pruning_and_zero_is_rejected(self):
        old = snapshot(self.local, "saturday-20261207T000000Z")
        latest = snapshot(self.local, "saturday-20261209T000000Z")
        (latest / MANIFEST).write_text("invalid")
        with self.assertRaises(ValueError):
            rotate(self.local, 1)
        self.assertTrue(old.exists())
        with self.assertRaises(ValueError):
            rotate(self.local, 0)


if __name__ == "__main__":
    unittest.main()
