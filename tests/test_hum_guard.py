"""Tests for Arden's .hum guard + antevil-only config gate."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from server.hum_guard import Denied, HumGuard  # noqa: E402
from server.config import validate_antevil_url  # noqa: E402


class TestHumGuard(unittest.TestCase):
    def guard(self, td):
        return HumGuard("arden", audit_path=Path(td) / "hum-audit.log",
                        registered={"workspace.list", "workspace.write"})

    def test_bare_payload_refused(self):
        with tempfile.TemporaryDirectory() as td:
            g = self.guard(td)
            with self.assertRaises(Denied):
                g.decode_for_execution({"path": "."})
            with self.assertRaises(Denied):
                g.decode_for_execution(
                    {"payload": {"tool": "workspace.list",
                                 "arguments": {}}})
            self.assertTrue(g.verify())

    def test_args_hash_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as td:
            g = self.guard(td)
            env = g.make_envelope("workspace.write", {"path": "a"}, ".san")
            env["payload"]["arguments"] = {"path": "b"}
            with self.assertRaises(Denied):
                g.execute_envelope(env, lambda: "ran", approved=True)

    def test_unregistered_refused(self):
        with tempfile.TemporaryDirectory() as td:
            g = self.guard(td)
            with self.assertRaises(Denied):
                g.run("shell.run", {}, lambda: "ran", ".kun")

    def test_san_without_approval_refused_and_logged(self):
        with tempfile.TemporaryDirectory() as td:
            g = self.guard(td)
            ran = []
            with self.assertRaises(Denied):
                g.run("workspace.write", {"path": "a"},
                      lambda: ran.append(1), ".san")
            self.assertEqual(ran, [])
            self.assertTrue(g.verify())
            lines = (Path(td) / "hum-audit.log").read_text().splitlines()
            self.assertEqual(json.loads(lines[-1])["outcome"], "denied")

    def test_kun_and_approved_san_run_and_chain_verifies(self):
        with tempfile.TemporaryDirectory() as td:
            g = self.guard(td)
            self.assertEqual(
                g.run("workspace.list", {}, lambda: ["x"], ".kun"), ["x"])
            self.assertEqual(
                g.run("workspace.write", {"path": "a"}, lambda: "ok",
                      ".san", approved=True,
                      approval_fingerprint="abc"), "ok")
            self.assertTrue(g.verify())
            # Chain resumes across guard instances (restart).
            g2 = self.guard(td)
            g2.run("workspace.list", {}, lambda: [], ".kun")
            self.assertTrue(g2.verify())


class TestAntevilOnlyConfig(unittest.TestCase):
    def test_retired_port_refused(self):
        with self.assertRaises(ValueError):
            validate_antevil_url("http://127.0.0.1:" + "114" + "34")

    def test_antevil_url_ok(self):
        self.assertEqual(validate_antevil_url("http://127.0.0.1:11435/"),
                         "http://127.0.0.1:11435")


if __name__ == "__main__":
    unittest.main()
