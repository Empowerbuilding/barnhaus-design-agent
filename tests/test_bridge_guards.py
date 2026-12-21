"""Tests for bridge safety guards in core/revit_client.py and run.py.

Uses an ephemeral-port loopback HTTP server (127.0.0.1:0) as a stand-in
for the Revit bridge — never touches localhost:3000 or any live tunnel.
"""

import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import requests

import run as runner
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
        rc.set_bridge_url(self.bridge.base_url)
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
        rc._HEALTH_CACHE.update(t=0.0, ok=False)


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

    def test_expect_document_forgiving_rvt_and_case_preserves_caller_spelling(self):
        os.environ["BP_RUN"] = "project=synatschk;stage=3D;seal=abc123def456;phase=P11;dispatch=d-77"

        # Variable without .rvt, call with .rvt: allowed, caller's spelling preserved.
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        res1 = rc.call("revit.create_wall", {"x0": 0, "expect_document": "Synatschk test.rvt"})
        self.assertTrue(res1["success"])
        self.assertEqual(len(self.bridge.requests), 1)
        self.assertEqual(
            self.bridge.requests[0]["body"]["payload"].get("expect_document"),
            "Synatschk test.rvt",
        )

        # Variable with .rvt, call in different case without .rvt: allowed, caller's spelling preserved.
        self.bridge.requests.clear()
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test.rvt"
        res2 = rc.call("revit.create_wall", {"x0": 0, "expect_document": "synatschk TEST"})
        self.assertTrue(res2["success"])
        self.assertEqual(len(self.bridge.requests), 1)
        self.assertEqual(
            self.bridge.requests[0]["body"]["payload"].get("expect_document"),
            "synatschk TEST",
        )

        # Partial substring title is still refused and names both values.
        self.bridge.requests.clear()
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        bad = rc.call("revit.save_document", {"expect_document": "Synatschk"})
        self.assertFalse(bad["success"])
        self.assertEqual(len(self.bridge.requests), 0)
        self.assertIn("Synatschk", bad.get("error") or "")
        self.assertIn("Synatschk test", bad.get("error") or "")

    def test_write_call_with_no_environment_variables_set(self):
        saved_cfg = rc._CONFIGURED_ENV_URL
        saved_base = rc._BASE_URL
        saved_urls = (rc.BRIDGE_URL, rc.HEALTH_URL, rc.TOOLS_URL)
        saved_cwd = os.getcwd()
        try:
            for k in self.GUARDED_VARS:
                os.environ.pop(k, None)
            rc._CONFIGURED_ENV_URL = None
            rc._BASE_URL = "http://localhost:3000"
            rc.BRIDGE_URL = "http://localhost:3000/execute"
            rc.HEALTH_URL = "http://localhost:3000/health"
            rc.TOOLS_URL = "http://localhost:3000/tools"

            real_post = rc._SESSION.post
            posted_urls = []

            def redirect_to_standin(url, *args, **kwargs):
                posted_urls.append(url)
                return real_post(self.bridge.base_url + "/execute", *args, **kwargs)

            os.chdir(self._tmpdir.name)
            with patch.object(rc._SESSION, "post", side_effect=redirect_to_standin):
                res = rc.call("revit.create_wall", {"x0": 0})

            self.assertTrue(res["success"])
            self.assertEqual(posted_urls, ["http://localhost:3000/execute"])
            self.assertEqual(len(self.bridge.requests), 1)
            sent_payload = self.bridge.requests[0]["body"]["payload"]
            self.assertEqual(sent_payload, {"x0": 0})
            self.assertNotIn("expect_document", sent_payload)
            self.assertNotIn("run_tag", sent_payload)

            # Even when cwd holds a stale lock for localhost:3000, an untagged caller is not blocked.
            with open(os.path.join(self._tmpdir.name, "bridge_sessions.json"), "w", encoding="utf-8") as fh:
                json.dump({"channels": {"blueprint-mitch": "http://localhost:3000"}}, fh)
            os.makedirs(os.path.join(self._tmpdir.name, "projects"), exist_ok=True)
            now = time.time()
            with open(
                os.path.join(self._tmpdir.name, "projects", "bridge_lock__blueprint-mitch.json"),
                "w",
                encoding="utf-8",
            ) as fh:
                json.dump({
                    "schema": "bridge-lock/1",
                    "bridge": "blueprint-mitch",
                    "project": "synatschk",
                    "phase": "P11",
                    "dispatch_id": "d-77",
                    "taken_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7200)),
                    "expires_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 60)),
                }, fh)

            self.bridge.requests.clear()
            with patch.object(rc._SESSION, "post", side_effect=redirect_to_standin):
                res2 = rc.call("revit.create_wall", {"x0": 0})
            self.assertTrue(res2["success"])
            self.assertEqual(len(self.bridge.requests), 1)
        finally:
            os.chdir(saved_cwd)
            rc._CONFIGURED_ENV_URL = saved_cfg
            rc._BASE_URL = saved_base
            rc.BRIDGE_URL, rc.HEALTH_URL, rc.TOOLS_URL = saved_urls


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
                            bridge_url=None, taken_at=None, expires_at=None):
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

        now = time.time()
        lock_rec = {
            "schema": "bridge-lock/1",
            "bridge": bridge_name,
            "lane": bridge_name,
            "project": project,
            "phase": phase,
            "dispatch_id": dispatch_id,
            "order_seal": seal,
            "taken_at": taken_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 60)),
            "expires_at": expires_at or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 3600)),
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

    def test_real_run_tag_with_hyphen_in_part_and_unknown_dash_and_mismatch(self):
        self._write_lock_fixture(
            stage="3D",
            phase="P5-114",
            dispatch_id="d-77",
            seal="abc123def4569999",
        )
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"

        # Exact match with hyphens inside phase ('P5-114') and dispatch ('d-77').
        os.environ["BP_RUN"] = "project=synatschk;stage=3D;seal=abc123def456;phase=P5-114;dispatch=d-77"
        res_same = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res_same["success"])
        self.assertEqual(len(self.bridge.requests), 1)

        # Unknown part ('-') on BP_RUN side cannot show another run -> allowed.
        self.bridge.requests.clear()
        os.environ["BP_RUN"] = "project=synatschk;stage=3D;seal=abc123def456;phase=P5-114;dispatch=-"
        res_dash = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res_dash["success"])
        self.assertEqual(len(self.bridge.requests), 1)

        # Known differing part ('dispatch=d-78' vs 'd-77') -> refused, naming both real tags.
        self.bridge.requests.clear()
        self._write_lock_fixture(
            stage="3D",
            phase="P11",
            dispatch_id="d-77",
            seal="abc123def4569999",
        )
        os.environ["BP_RUN"] = "project=synatschk;stage=3D;seal=abc123def456;phase=P11;dispatch=d-78"
        res_diff = rc.call("revit.create_wall", {"x0": 0})
        self.assertFalse(res_diff["success"])
        self.assertEqual(len(self.bridge.requests), 0)
        err = res_diff.get("error") or ""
        self.assertIn("project=synatschk;stage=3D;seal=abc123def456;phase=P11;dispatch=d-77", err)
        self.assertIn("project=synatschk;stage=3D;seal=abc123def456;phase=P11;dispatch=d-78", err)

    def test_expired_lock_does_not_refuse_write(self):
        now = time.time()
        self._write_lock_fixture(
            stage="3D",
            phase="P11",
            dispatch_id="d-77",
            seal="abc123def4569999",
            taken_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7200)),
            expires_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 60)),
        )
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "project=synatschk;stage=3D;seal=abc123def456;phase=P11;dispatch=d-78"

        res = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)

    def test_lock_on_other_bridge_for_same_document_does_not_refuse_write(self):
        # 'blueprint-michael' sorts alphabetically before 'blueprint-mitch' and names the same document.
        self._write_lock_fixture(
            bridge_name="blueprint-michael",
            project="synatschk",
            doc="Synatschk test",
            stage="3D",
            phase="P11",
            dispatch_id="d-99",
            seal="abc123def4569999",
            bridge_url="http://127.0.0.1:59999",
        )
        self._write_lock_fixture(
            bridge_name="blueprint-mitch",
            project="synatschk",
            doc="Synatschk test",
            stage="3D",
            phase="P11",
            dispatch_id="d-77",
            seal="abc123def4569999",
            bridge_url=self.bridge.base_url,
        )
        os.environ["REVIT_EXPECT_DOCUMENT"] = "Synatschk test"
        os.environ["BP_RUN"] = "project=synatschk;stage=3D;seal=abc123def456;phase=P11;dispatch=d-77"

        res = rc.call("revit.create_wall", {"x0": 0})
        self.assertTrue(res["success"])
        self.assertEqual(len(self.bridge.requests), 1)


class TestRunnerBridgeSessions(EnvGuardMixin, unittest.TestCase):
    """Item 5: run.py resolves bridge from bridge_sessions.json for its session and checks /health."""

    def _run_main(self, argv):
        """Invoke run.main() in-process while blocking any non-127.0.0.1 HTTP traffic."""
        real_request = rc._SESSION.request

        def guarded_request(method, url, *args, **kwargs):
            if not url.startswith("http://127.0.0.1:"):
                raise requests.exceptions.ConnectionError("non-test loopback blocked")
            return real_request(method, url, *args, **kwargs)

        buf = io.StringIO()
        code = 0
        with patch.object(rc._SESSION, "request", side_effect=guarded_request), \
             patch.object(sys, "argv", ["run.py"] + list(argv)), \
             redirect_stdout(buf):
            try:
                runner.main()
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 1
        return code, buf.getvalue().strip()

    def test_runner_uses_session_from_bridge_sessions_json(self):
        os.environ.pop("REVIT_BRIDGE_URL", None)
        os.environ["BP_SESSION_KEY"] = "agent:main:portal:channel:blueprint-michael"
        sessions_path = os.path.join(self._tmpdir.name, "bridge_sessions.json")
        with open(sessions_path, "w", encoding="utf-8") as fh:
            json.dump({
                "channels": {
                    "blueprint-mitch": "http://127.0.0.1:59998",
                    "blueprint-michael": self.bridge.base_url,
                }
            }, fh)
        self.bridge.next_execute_response = {"Status": "ok", "Result": {"id": 42, "category": "Walls"}}

        code, out = self._run_main(["inspect", "42"])

        self.assertEqual(code, 0, msg=out)
        paths = [r["path"] for r in self.bridge.requests]
        self.assertIn("/health", paths)
        self.assertIn("/execute", paths)

    def test_runner_stops_with_one_sentence_when_session_missing_from_bridge_sessions(self):
        os.environ.pop("REVIT_BRIDGE_URL", None)
        os.environ["BP_SESSION_KEY"] = "agent:main:portal:channel:blueprint-michael"
        sessions_path = os.path.join(self._tmpdir.name, "bridge_sessions.json")
        with open(sessions_path, "w", encoding="utf-8") as fh:
            json.dump({"channels": {"blueprint-mitch": self.bridge.base_url}}, fh)

        code, out = self._run_main(["inspect", "42"])

        self.assertNotEqual(code, 0)
        self.assertEqual(len(self.bridge.requests), 0)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, msg=f"expected one clear sentence, got: {out!r}")
        self.assertIn("blueprint-michael", lines[0])
        self.assertIn("bridge_sessions.json", lines[0])

    def test_runner_stops_with_one_sentence_when_bridge_fails_health(self):
        os.environ.pop("REVIT_BRIDGE_URL", None)
        self.bridge.health_status_code = 503
        self.bridge.health_response = {"status": "unhealthy"}
        sessions_path = os.path.join(self._tmpdir.name, "bridge_sessions.json")
        with open(sessions_path, "w", encoding="utf-8") as fh:
            json.dump({"channels": {"blueprint-mitch": self.bridge.base_url}}, fh)

        code, out = self._run_main(["inspect", "42"])

        self.assertNotEqual(code, 0)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, msg=f"expected one clear sentence, got: {out!r}")
        self.assertIn("/health", lines[0])
        self.assertIn(self.bridge.base_url, lines[0])

    def test_runner_keeps_working_when_revit_bridge_url_is_set(self):
        # No bridge_sessions.json in PHASE_ROOT; REVIT_BRIDGE_URL is set.
        os.environ["REVIT_BRIDGE_URL"] = self.bridge.base_url
        self.bridge.next_execute_response = {"Status": "ok", "Result": {"id": 7}}

        code, out = self._run_main(["inspect", "7"])

        self.assertEqual(code, 0, msg=out)
        paths = [r["path"] for r in self.bridge.requests]
        self.assertIn("/health", paths)
        self.assertIn("/execute", paths)

    def test_runner_stops_with_one_sentence_when_bridge_sessions_file_absent(self):
        os.environ.pop("REVIT_BRIDGE_URL", None)

        code, out = self._run_main(["--channel", "blueprint-mitch", "inspect", "7"])

        self.assertNotEqual(code, 0)
        self.assertEqual(len(self.bridge.requests), 0)
        lines = [ln for ln in out.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, msg=f"expected one clear sentence, got: {out!r}")
        self.assertIn("bridge_sessions.json", lines[0])
        self.assertIn("blueprint-mitch", lines[0])

    def test_runner_stops_on_two_lanes_when_unnamed_and_uses_bp_session_key_lane_name(self):
        os.environ.pop("REVIT_BRIDGE_URL", None)
        mitch_bridge = FakeBridgeServer().start()
        try:
            sessions_path = os.path.join(self._tmpdir.name, "bridge_sessions.json")
            with open(sessions_path, "w", encoding="utf-8") as fh:
                json.dump({
                    "channels": {
                        "blueprint-mitch": mitch_bridge.base_url,
                        "blueprint-michael": self.bridge.base_url,
                    }
                }, fh)
            self.bridge.next_execute_response = {"Status": "ok", "Result": {"id": 42}}

            # Unnamed session with 2 lanes must stop in one sentence and touch neither bridge.
            code, out = self._run_main(["inspect", "42"])
            self.assertNotEqual(code, 0)
            self.assertEqual(len(mitch_bridge.requests), 0)
            self.assertEqual(len(self.bridge.requests), 0)
            lines = [ln for ln in out.splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1, msg=f"expected one clear sentence, got: {out!r}")
            self.assertIn("bridge_sessions.json", lines[0])
            self.assertIn("--channel", lines[0])
            self.assertIn("BP_SESSION_KEY", lines[0])

            # When BP_SESSION_KEY directly holds a lane name of the file, that lane is taken.
            os.environ["BP_SESSION_KEY"] = "blueprint-michael"
            code2, out2 = self._run_main(["inspect", "42"])
            self.assertEqual(code2, 0, msg=out2)
            self.assertEqual(len(mitch_bridge.requests), 0)
            paths = [r["path"] for r in self.bridge.requests]
            self.assertIn("/health", paths)
            self.assertIn("/execute", paths)
        finally:
            mitch_bridge.stop()


if __name__ == "__main__":
    unittest.main()
