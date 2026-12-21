"""Tests for bridge safety guards in core/revit_client.py and run.py.

Uses an ephemeral-port loopback HTTP server (127.0.0.1:0) as a stand-in
for the Revit bridge — never touches localhost:3000 or any live tunnel.
"""

import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core import revit_client as rc


class FakeBridgeServer:
    """Ephemeral loopback HTTP stand-in for the Revit MCP bridge."""

    def __init__(self):
        self.requests = []
        self.next_execute_response = {"Status": "ok", "Result": {"ok": True}, "Message": None}
        self.health_status_code = 200
        self.health_response = {
            "status": "healthy",
            "revit_version": "2025",
            "active_document": "Synatschk test",
            "build": "test-stub",
        }
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parent.requests.append({"method": "GET", "path": self.path, "body": None})
                if self.path == "/health":
                    self._send_json(parent.health_status_code, parent.health_response)
                elif self.path == "/tools":
                    self._send_json(200, {"build": "test-stub", "count": 0, "tools": []})
                else:
                    self._send_json(404, {"error": "not found"})

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8") if length else "{}"
                parsed = json.loads(raw)
                parent.requests.append({"method": "POST", "path": self.path, "body": parsed})
                if callable(parent.next_execute_response):
                    resp = parent.next_execute_response(parsed)
                else:
                    resp = parent.next_execute_response
                self._send_json(200, resp)

            def _send_json(self, code, obj):
                data = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, fmt, *args):
                return  # silent during tests

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True
        )

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2)


class EnvGuardMixin:
    """Saves/restores environment variables and points revit_client at FakeBridgeServer."""

    GUARDED_VARS = (
        "REVIT_BRIDGE_URL",
        "REVIT_EXPECT_DOCUMENT",
        "BP_RUN",
        "BP_SESSION_KEY",
        "BP_CHANNEL",
        "REVIT_BRIDGE_CHANNEL",
        "PHASE_ROOT",
    )

    def setUp(self):
        self._saved_env = {k: os.environ.get(k) for k in self.GUARDED_VARS}
        self._saved_urls = (rc.BRIDGE_URL, rc.HEALTH_URL, rc.TOOLS_URL)
        self._tmpdir = tempfile.TemporaryDirectory()
        for k in self.GUARDED_VARS:
            os.environ.pop(k, None)
        os.environ["PHASE_ROOT"] = self._tmpdir.name
        self.bridge = FakeBridgeServer().start()
        os.environ["REVIT_BRIDGE_URL"] = self.bridge.base_url
        rc.BRIDGE_URL = self.bridge.base_url + "/execute"
        rc.HEALTH_URL = self.bridge.base_url + "/health"
        rc.TOOLS_URL = self.bridge.base_url + "/tools"
        rc.DRY_RUN = False

    def tearDown(self):
        self.bridge.stop()
        self._tmpdir.cleanup()
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        rc.BRIDGE_URL, rc.HEALTH_URL, rc.TOOLS_URL = self._saved_urls


class TestExpectDocumentAndRunTag(EnvGuardMixin, unittest.TestCase):
    """Items 1 & 2: expect_document from REVIT_EXPECT_DOCUMENT and run_tag from BP_RUN."""

    def test_write_attaches_expect_document_and_run_tag_without_mutating_caller_dict(self):
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "synatschk:3d:760738899d4d:P5-114:69233d58"
        caller_payload = {"start": {"x": 0, "y": 0, "z": 0}, "end": {"x": 10, "y": 0, "z": 0}}

        res = rc.call("revit.create_wall", caller_payload)

        self.assertTrue(res["success"])
        self.assertNotIn("expect_document", caller_payload)
        self.assertNotIn("run_tag", caller_payload)
        self.assertEqual(len(self.bridge.requests), 1)
        sent_payload = self.bridge.requests[0]["body"]["payload"]
        self.assertEqual(sent_payload.get("expect_document"), "Synatschk test")
        self.assertEqual(sent_payload.get("run_tag"), "synatschk:3d:760738899d4d:P5-114:69233d58")

    def test_read_only_command_does_not_add_expect_document_or_run_tag(self):
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "synatschk:3d:760738899d4d:P5-114:69233d58"

        res = rc.call("revit.get_document_info", {})

        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)
        sent_payload = self.bridge.requests[0]["body"]["payload"]
        self.assertNotIn("expect_document", sent_payload)
        self.assertNotIn("run_tag", sent_payload)

    def test_conflicting_expect_document_is_refused_before_sending_and_names_both(self):
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"

        res = rc.call("revit.save_document", {"expect_document": "Whaley - Engineering"})

        self.assertFalse(res["success"])
        self.assertEqual(len(self.bridge.requests), 0)
        err = res.get("error") or ""
        self.assertIn("Whaley - Engineering", err)
        self.assertIn("Synatschk test", err)

    def test_batch_execute_attaches_guards_to_write_steps_and_refuses_conflict(self):
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "run-42"
        self.bridge.next_execute_response = {
            "Status": "ok",
            "Result": {"ok": 2, "failed": 0, "results": [
                {"index": 0, "tool": "revit.set_parameter_value", "status": "ok"},
                {"index": 1, "tool": "revit.get_document_info", "status": "ok"},
            ]},
        }

        res = rc.batch_execute([
            {"tool": "set_parameter_value", "payload": {"element_id": 10, "parameter_name": "Comments", "value": "x"}},
            {"tool": "revit.get_document_info", "payload": {}},
        ])

        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)
        batch_pl = self.bridge.requests[0]["body"]["payload"]
        self.assertEqual(batch_pl.get("expect_document"), "Synatschk test")
        self.assertEqual(batch_pl.get("run_tag"), "run-42")
        self.assertEqual(batch_pl["commands"][0]["payload"].get("expect_document"), "Synatschk test")
        self.assertEqual(batch_pl["commands"][0]["payload"].get("run_tag"), "run-42")
        self.assertNotIn("expect_document", batch_pl["commands"][1]["payload"])
        self.assertNotIn("run_tag", batch_pl["commands"][1]["payload"])

        # Conflicting sub-command expect_document refuses whole batch before sending
        self.bridge.requests.clear()
        bad = rc.batch_execute([
            {"tool": "revit.set_parameter_value", "payload": {"element_id": 10, "expect_document": "Other Model"}},
        ])
        self.assertFalse(bad["success"])
        self.assertEqual(len(self.bridge.requests), 0)
        self.assertIn("Other Model", bad.get("error") or "")
        self.assertIn("Synatschk test", bad.get("error") or "")


class TestFalsyResults(EnvGuardMixin, unittest.TestCase):
    """Item 3: 0, 0.0, False, [], '' come back intact; None only when bridge gave no result."""

    def test_zero_float_zero_false_empty_list_and_empty_text_preserved(self):
        cases = [
            (0, int),
            (0.0, float),
            (False, bool),
            ([], list),
            ("", str),
        ]
        for val, expected_type in cases:
            with self.subTest(val=repr(val)):
                self.bridge.next_execute_response = {"Status": "ok", "Result": val, "Message": None}
                res = rc.call("revit.reflect_get", {"target_id": "1", "property_name": "Val"})
                self.assertTrue(res["success"])
                self.assertIsNotNone(res["result"])
                self.assertIsInstance(res["result"], expected_type)
                self.assertEqual(res["result"], val)

    def test_no_result_returns_none(self):
        for raw_resp in (
            {"Status": "ok", "Result": None, "Message": None},
            {"Status": "ok"},
            {"status": "ok", "result": None},
        ):
            with self.subTest(raw=raw_resp):
                self.bridge.next_execute_response = raw_resp
                res = rc.call("revit.get_document_info", {})
                self.assertTrue(res["success"])
                self.assertIsNone(res["result"])


class TestBridgeLock(EnvGuardMixin, unittest.TestCase):
    """Item 4: bridge lock check against BP_RUN for the same document."""

    def _write_lock_fixture(self, bridge_name="blueprint-mitch", project="synatschk",
                            doc="Synatschk test", stage="3d", phase="P9",
                            dispatch_id="99887766aabb", seal="760738899d4d1111",
                            bridge_url=None):
        root = self._tmpdir.name
        sessions_path = os.path.join(root, "bridge_sessions.json")
        sessions = {}
        if os.path.exists(sessions_path):
            with open(sessions_path, encoding="utf-8") as fh:
                sessions = json.load(fh)
        sessions.setdefault("channels", {})[bridge_name] = bridge_url or self.bridge.base_url
        with open(sessions_path, "w", encoding="utf-8") as fh:
            json.dump(sessions, fh)

        proj_dir = os.path.join(root, "projects", project)
        os.makedirs(proj_dir, exist_ok=True)
        with open(os.path.join(proj_dir, "work_order.json"), "w", encoding="utf-8") as fh:
            json.dump({"doc": doc, "stage": stage}, fh)

        lock_rec = {
            "schema": "bridge-lock/1",
            "bridge": bridge_name,
            "lane": bridge_name,
            "project": project,
            "phase": phase,
            "dispatch_id": dispatch_id,
            "order_seal": seal,
            "taken_at": "2026-12-21T20:00:00Z",
            "expires_at": "2026-12-21T22:00:00Z",
        }
        lock_file = os.path.join(root, "projects", f"bridge_lock__{bridge_name}.json")
        with open(lock_file, "w", encoding="utf-8") as fh:
            json.dump(lock_rec, fh)
        return lock_file

    def test_no_lock_allows_write_as_today(self):
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "synatschk:3d:760738899d4d:P5-114:69233d58"

        res = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)

    def test_lock_with_other_run_for_same_document_refuses_write_and_names_both_runs(self):
        self._write_lock_fixture(
            phase="P9", dispatch_id="99887766aabb", seal="760738899d4d1111"
        )
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "synatschk:3d:760738899d4d:P5-114:69233d58"

        res = rc.call("revit.create_wall", {"x0": 0})

        self.assertFalse(res["success"])
        self.assertEqual(len(self.bridge.requests), 0)
        err = res.get("error") or ""
        self.assertIn("synatschk:3d:760738899d4d:P5-114:69233d58", err)
        self.assertIn("99887766aabb", err)

        # Read-only calls still proceed
        read_res = rc.call("revit.get_document_info", {})
        self.assertTrue(read_res["success"])
        self.assertEqual(len(self.bridge.requests), 1)

    def test_lock_with_matching_bp_run_allows_write(self):
        self._write_lock_fixture(
            phase="P9", dispatch_id="99887766aabb", seal="760738899d4d1111"
        )
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "synatschk:3d:760738899d4d:P9:99887766aabb"

        res = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)

    def test_lock_for_other_document_does_not_block_write(self):
        self._write_lock_fixture(
            bridge_name="blueprint-michael",
            project="whaley",
            doc="Whaley - Engineering",
            phase="P4",
            dispatch_id="11223344ccdd",
            bridge_url="http://127.0.0.1:59999",
        )
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "synatschk:3d:760738899d4d:P5-114:69233d58"

        res = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)


if __name__ == "__main__":
    unittest.main()
