"""No web requests, real account numbers or running Home Assistant required."""
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "cdwater"
sys.path.insert(0, str(APP))
import bootstrap

HOST = "1a2bc3de-cdwater"


class BundleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = Path(tmp.name) / "ha"
        self.config.mkdir()
        self.parent = self.config / "custom_components"
        self.target = self.parent / "cdwater"

    def test_clean_install_and_idempotent_restart(self):
        key, created = bootstrap.install(self.config, HOST)
        self.assertTrue(created)
        self.assertRegex(key, r"^[0-9a-f]{64}$")
        link = self.target / bootstrap.LINK
        self.assertEqual(link.read_bytes(), bootstrap.link(HOST, key))
        self.assertEqual(stat.S_IMODE(link.stat().st_mode), 0o600)
        files = self.snapshot()
        for p in (APP / "integration").rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts:
                self.assertEqual((self.target / p.relative_to(APP / "integration")).read_bytes(), p.read_bytes())
        extra = self.target / "user-note.txt"
        extra.write_text("unchanged")
        files = self.snapshot()
        self.assertEqual(bootstrap.install(self.config, HOST), (key, False))
        self.assertEqual(self.snapshot(), files)

    def snapshot(self):
        return {p.relative_to(self.config): (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes())
                for p in self.config.rglob("*") if p.is_file()}

    def test_independent_keys(self):
        one, _ = bootstrap.install(self.config, HOST)
        other = self.config.parent / "other"
        other.mkdir()
        two, _ = bootstrap.install(other, "local-cdwater")
        self.assertNotEqual(one, two)

    def test_previous_integration_intact(self):
        self.target.mkdir(parents=True)
        (self.target / "__init__.py").write_text("locally maintained")
        (self.parent / "other").mkdir()
        (self.parent / "other/config").write_text("keep")
        (self.config / "configuration.yaml").write_text("# test")
        original = self.snapshot()
        with self.assertRaisesRegex(RuntimeError, "已保留"):
            bootstrap.install(self.config, HOST)
        self.assertEqual(self.snapshot(), original)

    def test_empty_existing_directory_intact(self):
        self.target.mkdir(parents=True)
        with self.assertRaises(RuntimeError):
            bootstrap.install(self.config, HOST)
        self.assertFalse(list(self.target.iterdir()))

    def test_foreign_hostname_and_link_tampering(self):
        bootstrap.install(self.config, HOST)
        with self.assertRaises(RuntimeError):
            bootstrap.install(self.config, "local-cdwater")
        marker = self.target / bootstrap.LINK
        marker.write_text("raise AssertionError('do not execute me')")
        with self.assertRaises(RuntimeError):
            bootstrap.install(self.config, HOST)

    def test_symlinked_parent_and_target(self):
        external = self.config.parent / "outside"
        external.mkdir()
        self.parent.symlink_to(external, target_is_directory=True)
        with self.assertRaises(OSError):
            bootstrap.install(self.config, HOST)
        self.parent.unlink()
        self.parent.mkdir()
        self.target.symlink_to(external, target_is_directory=True)
        with self.assertRaises(OSError):
            bootstrap.install(self.config, HOST)
        self.assertEqual(list(external.iterdir()), [])

    def test_unsafe_host(self):
        for bad in ["", "bad host", "local-cdwater/other", "evil.example", "abc\n-cdwater"]:
            with self.assertRaises(RuntimeError):
                bootstrap.install(self.config, bad)
        self.assertFalse(self.parent.exists())

    def test_failure_does_not_expose_partial_files(self):
        self.parent.mkdir()
        with patch.object(bootstrap, "rename_new", side_effect=OSError("test interruption")):
            with self.assertRaises(OSError):
                bootstrap.install(self.config, HOST)
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_concurrent_install_cannot_replace_empty_directory(self):
        self.parent.mkdir()
        orig = bootstrap.rename_new
        def competing_install(fd, name):
            self.target.mkdir()
            orig(fd, name)
        with patch.object(bootstrap, "rename_new", competing_install):
            with self.assertRaises(FileExistsError):
                bootstrap.install(self.config, HOST)
        self.assertEqual(list(self.parent.iterdir()), [self.target])
        self.assertFalse(list(self.target.iterdir()))

    def test_manifest_and_schema(self):
        manifest = json.loads((APP / "integration/manifest.json").read_text())
        cfg = (APP / "config.yaml").read_text()
        self.assertEqual(manifest["domain"], "cdwater")
        self.assertTrue(manifest["config_flow"])
        self.assertIn('version: "' + manifest["version"] + '"', cfg)
        self.assertNotRegex(cfg, r"(?m)^ports:|^privileged:|^host_network: true")
        for p in (APP / "integration").rglob("*.json"):
            data = json.loads(p.read_text())
            if "config" in data:
                self.assertEqual(set(data["config"]["step"]["user"]["data"]), {"kh", "name", "scan_interval"})
        self.assertFalse((APP / "integration" / bootstrap.LINK).exists())
        self.assertEqual(len(list(APP.rglob("config.yaml"))), 1)


if __name__ == "__main__":
    unittest.main()
