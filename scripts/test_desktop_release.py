from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import desktop_release as release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory(dir=release.ROOT / ".cache")
        self.root = Path(self.directory.name)
        self.addCleanup(self.directory.cleanup)
        (self.root / "desktop").mkdir()
        (self.root / "desktop/Main.cs").write_text("initial", encoding="utf-8")
        (self.root / "data").mkdir()
        (self.root / "data/careerpilot.sqlite3").write_bytes(b"private state")
        (self.root / "release").mkdir()

    def exe(self, version, content):
        path = self.root / "release" / version / "CareerPilot.exe"
        path.parent.mkdir()
        path.write_bytes(content)
        return path

    def test_fingerprint_tracks_source_not_data(self):
        first = release.fingerprint(self.root)
        (self.root / "data/careerpilot.sqlite3").write_bytes(b"changed user state")
        self.assertEqual(first, release.fingerprint(self.root))
        (self.root / "desktop/Main.cs").write_text("new source")
        self.assertNotEqual(first, release.fingerprint(self.root))

    def test_verified_switch_and_previous(self):
        a = self.exe("3.7.3", b"release A")
        b = self.exe("3.7.4", b"release B")
        release.activate(self.root, a, "3.7.3", "source1", {})
        release.activate(self.root, b, "3.7.4", "source2", release.read_state(self.root))
        state = release.read_state(self.root)
        self.assertEqual(release.validated_exe(self.root, state["active"]), b)
        self.assertEqual(release.validated_exe(self.root, state["previous"]), a)
        self.assertEqual((self.root / "release/CareerPilot.exe").read_bytes(), b"release B")
        with mock.patch.object(release, "check_exe"):
            self.assertEqual(release.rollback(self.root), a)
        self.assertTrue(release.read_state(self.root)["pinned"])
        self.assertEqual((self.root / "release/CareerPilot.exe").read_bytes(), b"release A")

    def test_bad_hash_and_outside_path_rejected(self):
        exe = self.exe("3.7.4", b"valid content")
        entry = {"path": exe.relative_to(self.root).as_posix(), "sha256": release.digest(exe)}
        self.assertEqual(release.validated_exe(self.root, entry), exe)
        exe.write_bytes(b"changed")
        self.assertIsNone(release.validated_exe(self.root, entry))
        self.assertIsNone(release.validated_exe(self.root, {"path": "release/../outside/CareerPilot.exe", "sha256": entry["sha256"]}))

    def test_failed_publish_keeps_current(self):
        exe = self.exe("3.7.3", b"working release")
        release.activate(self.root, exe, "3.7.3", "old-source", {})
        previous_state = release.read_state(self.root)
        with mock.patch.object(release, "current_version", return_value="3.7.4"), mock.patch.object(
            release.subprocess, "run", side_effect=release.subprocess.CalledProcessError(1, "test")
        ):
            with self.assertRaises((RuntimeError, release.subprocess.CalledProcessError)):
                release.publish(self.root)
        self.assertEqual(release.read_state(self.root), previous_state)
        self.assertEqual((self.root / "release/CareerPilot.exe").read_bytes(), b"working release")


if __name__ == "__main__":
    unittest.main()
