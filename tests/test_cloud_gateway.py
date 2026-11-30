"""Preserve the installed cloud-canvas bridge while updating older plugins."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest import mock

import test_gateway as fixture


class CloudGatewayTests(unittest.TestCase):
    def test_first_password_setup_stays_on_the_authenticated_website(self):
        self.client.responses[("GET", "/api/account")] = {"profile": {"id": "alice", "hasPassword": False, "canSetPassword": True}}
        response = self.gateway.handle("GET", "/api/account")
        profile = json.loads(response[2])["profile"]
        self.assertFalse(profile["canSetPassword"])
        self.assertTrue(profile["passwordSetupOnWeb"])

    def test_browser_login_capability_is_advertised_without_forwarding_embedded_google_redirects(self):
        self.client.responses[("GET", "/api/auth/session")] = {"enabled": True, "user": self.client.user, "providers": {"google": True}}
        response = self.gateway.handle("GET", "/api/auth/session")
        self.assertEqual(json.loads(response[2])["providers"], {"google": False, "browserLogin": True})
        with self.assertRaises(fixture.GatewayError):
            self.gateway.handle("GET", "/api/auth/google/start")

    def test_browser_status_uses_private_local_routes_with_attempt_scoped_cancellation(self):
        attempt = "browser-attempt-123456"
        from types import SimpleNamespace
        cancelled = []
        self.gateway._browser_login = SimpleNamespace(
            start=lambda value: {"attemptId": value, "status": "starting"},
            status=lambda value: {"attemptId": value, "status": "pending"},
            cancel=lambda value=None: cancelled.append(value))
        for action in ("start", "status", "cancel"):
            response = self.gateway.handle("POST", "/krita/auth/browser/" + action, json.dumps({"attemptId": attempt}).encode())
            self.assertEqual(response[0], 200)
        self.assertEqual(cancelled, [attempt])
        self.assertEqual(self.client.calls, [])
        for action in ("start", "status", "cancel"):
            with self.assertRaises(fixture.GatewayError):
                self.gateway.handle("GET", "/krita/auth/browser/" + action)

    def setUp(self):
        self.fixture = fixture.GatewayTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.gateway = self.fixture.gateway
        self.client = self.fixture.client

    def test_state_reads_and_revision_saves_go_to_cloud(self):
        self.client.responses[("GET", "/api/state")] = {"revision": 7, "nodes": [], "edges": []}
        response = self.gateway.handle("GET", "/api/state", browser_canvas="11111111-1111-4111-8111-111111111111")
        self.assertEqual(json.loads(response[2])["revision"], 7)
        self.assertEqual(self.client.canvas_calls[-1], ("GET", "/api/state", "11111111-1111-4111-8111-111111111111"))
        self.assertIn("11111111-1111-4111-8111-111111111111", self.gateway.cloud_canvas_ids)
        payload = {"expectedRevision": 7, "nodes": [], "edges": []}
        self.client.responses[("PUT", "/api/state")] = {"revision": 8}
        response = self.gateway.handle("PUT", "/api/state", json.dumps(payload).encode(), browser_canvas="11111111-1111-4111-8111-111111111111")
        self.assertEqual(json.loads(response[2])["revision"], 8)
        self.assertEqual(self.client.calls[-1][2], payload)

    def test_revision_conflict_is_returned_to_webpage(self):
        self.client.responses[("PUT", "/api/state")] = (409, {"error": "版本冲突"})
        response = self.gateway.handle("PUT", "/api/state", b'{"expectedRevision":1}')
        self.assertEqual(response[0], 409)
        self.assertEqual(json.loads(response[2])["error"], "版本冲突")
        self.assertEqual(len(self.client.calls), 1)

    def test_cloud_library_registers_remote_documents(self):
        self.client.responses[("GET", "/api/canvases")] = {"canvases": [{"id": "22222222-2222-4222-8222-222222222222"}]}
        with mock.patch.object(self.gateway, "_migrate_legacy") as migrate:
            response = self.gateway.handle("GET", "/api/canvases")
        self.assertEqual(json.loads(response[2])["canvases"][0]["id"], "22222222-2222-4222-8222-222222222222")
        self.assertIn("22222222-2222-4222-8222-222222222222", self.gateway.cloud_canvas_ids)
        migrate.assert_called_once()

    def test_account_switch_removes_previous_cloud_document_access(self):
        self.gateway.cloud_canvas_ids.add("alice-private")
        self.client.user_id = "bob"
        self.client.user = {"id": "bob"}
        self.gateway._sync_identity()
        self.assertNotIn("alice-private", self.gateway.cloud_canvas_ids)
        with self.assertRaises(fixture.GatewayError):
            self.gateway.handle("GET", "/krita/events", browser_canvas="alice-private")

    def test_wrong_state_methods_are_rejected_before_request(self):
        for path in ("/api/state", "/api/canvases"):
            with self.assertRaises(fixture.GatewayError):
                self.gateway.handle("DELETE", path)
        self.assertEqual(self.client.calls, [])

    def test_delete_trash_restore_preserve_revision_and_clear_native_selection(self):
        alternate = "22222222-2222-4222-8222-222222222222"
        for deleted, fallback in (("default", alternate), (alternate, "default")):
            with self.subTest(deleted=deleted):
                path = "/api/canvases/" + deleted
                live = {"id": deleted, "revision": 3, "deletedAt": None}
                trash = dict(live, deletedAt="2026-11-29T10:00:00.000Z")
                self.gateway.cloud_canvas_ids.add(deleted)
                self.gateway.handle("POST", "/krita/selection", b'{"assetId":"image"}', browser_canvas=deleted)
                payload = b'{"expectedRevision":3}'
                self.client.responses[("DELETE", path)] = (409, {"code": "STATE_CONFLICT"})
                self.assertEqual(self.gateway.handle("DELETE", path, payload, browser_canvas=deleted)[0], 409)
                self.assertEqual(self.gateway.selected_asset, "image")
                self.client.responses[("DELETE", path)] = {"removed": True, "canvas": trash, "nextCanvasId": fallback}
                result = self.gateway.handle("DELETE", path, payload, "alice", True, deleted)
                self.assertEqual(json.loads(result[2])["canvas"], trash)
                self.assertEqual(self.client.calls[-1], ("DELETE", path, {"expectedRevision": 3}))
                self.assertEqual(self.gateway.active_canvas, fallback)
                self.assertIsNone(self.gateway.selected_asset)
                self.client.responses[("GET", "/api/canvases?view=trash")] = {"canvases": [trash], "defaultCanvasId": fallback}
                self.gateway.handle("GET", "/api/canvases?view=trash", browser_canvas=fallback)
                with self.assertRaises(fixture.GatewayError):
                    self.gateway.handle("GET", "/krita/events", browser_canvas=deleted)
                restore = {"expectedRevision": 3, "expectedDeletedAt": trash["deletedAt"]}
                self.client.responses[("POST", path + "/restore")] = dict(live, revision=4)
                result = self.gateway.handle("POST", path + "/restore", json.dumps(restore).encode(), "alice", True, fallback)
                self.assertEqual(json.loads(result[2])["revision"], 4)
                self.assertEqual(self.client.calls[-1], ("POST", path + "/restore", restore))
                self.assertEqual(self.gateway.handle("GET", "/krita/events", browser_canvas=deleted)[0], 200)

    def test_updated_workbench_routes_require_the_site_method_and_current_account(self):
        uid = "11111111-1111-4111-8111-111111111111"
        routes = [("DELETE", "/api/canvases/" + uid), ("POST", "/api/canvases/default/restore"),
                  ("PATCH", "/api/account/profile"), ("PATCH", "/api/account/preferences"),
                  ("GET", "/api/tools"), ("GET", "/api/video/config"), ("GET", "/api/video/jobs?scope=all"),
                  ("POST", "/api/video/assets"), ("POST", "/api/video/generate"),
                  ("POST", "/api/video/jobs/" + uid + "/cancel"), ("POST", "/api/video/jobs/" + uid + "/resume"),
                  ("POST", "/api/3d/assets"), ("POST", "/api/3d/quote"), ("POST", "/api/3d/generate"),
                  ("POST", "/api/tool-library/cmf-region-analysis"), ("GET", "/api/tool-library/cmf-region-analysis/" + uid),
                  ("POST", "/api/tool-library/cmf-region-analysis/" + uid + "/cancel")]
        for method, path in routes:
            with self.subTest(method=method, path=path):
                self.gateway.handle(method, path, browser_user="alice", enforce_user=True, browser_canvas=uid)
                self.assertEqual(self.client.canvas_calls[-1], (method, path, uid))
                before = len(self.client.calls)
                for wrong in {"GET", "HEAD", "POST", "PATCH", "PUT", "DELETE"} - {method}:
                    with self.assertRaises(fixture.GatewayError):
                        self.gateway.handle(wrong, path, browser_user="alice", enforce_user=True)
                with self.assertRaises(fixture.GatewayError):
                    self.gateway.handle(method, path, browser_user="bob", enforce_user=True)
                self.assertEqual(len(self.client.calls), before)
        for path in ("/api/canvases/invalid", "/api/canvases/" + uid + "/purge", "/api/3d/admin"):
            with self.assertRaises(fixture.GatewayError):
                self.gateway.handle("DELETE", path)

    def test_canvas_organization_and_temporary_styles_keep_cloud_context_and_methods(self):
        canvas = "22222222-2222-4222-8222-222222222222"
        run = "11111111-1111-4111-8111-111111111111"
        routes = {
            "/api/canvas/organize": {"GET", "POST"},
            "/api/canvas/organize/" + run: {"GET"},
            "/api/canvas/organize/" + run + "/cancel": {"POST"},
            "/api/canvas/styles?nodeIds=one,two": {"GET", "POST"},
            "/api/canvas/styles/" + run: {"GET"},
            "/api/canvas/styles/" + run + "/cancel": {"POST"},
            "/api/canvas/styles/" + run + "/save": {"POST"},
        }
        payload = {"clientRequestId": "request-12345678", "expectedRevision": 7, "nodeIds": ["one", "two"]}
        for path, methods in routes.items():
            for method in methods:
                with self.subTest(path=path, method=method):
                    body = json.dumps(payload).encode() if method == "POST" else None
                    self.gateway.handle(method, path, body, browser_user="alice", enforce_user=True, browser_canvas=canvas)
                    self.assertEqual(self.client.canvas_calls[-1], (method, path, canvas))
                    self.assertEqual(self.client.calls[-1][2], payload if body else None)
            before = len(self.client.calls)
            for wrong in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"} - methods:
                with self.assertRaises(fixture.GatewayError):
                    self.gateway.handle(wrong, path, browser_user="alice", enforce_user=True, browser_canvas=canvas)
            with self.assertRaises(fixture.GatewayError):
                self.gateway.handle(next(iter(methods)), path, browser_user="bob", enforce_user=True, browser_canvas=canvas)
            self.assertEqual(len(self.client.calls), before)
        for path in ("/api/canvas/styles/invalid", "/api/canvas/organize/" + run + "/save",
                     "/api/canvas/styles/" + run + "/delete", "/api/canvas/admin"):
            with self.assertRaises(fixture.GatewayError):
                self.gateway.handle("POST", path)
        with self.assertRaises(fixture.GatewayError):
            self.gateway.handle("GET", "/api/canvas/styles", browser_canvas="foreign-private-canvas")

    def test_legacy_migration_is_restartable_and_never_overwrites_default(self):
        spec = importlib.util.spec_from_file_location("mori_migration_fixture",
            Path(__file__).resolve().parents[1] / "mori_krita/canvas_sync.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        key = self.gateway._account_key()
        local = {"name": "Legacy", "nodes": [{"id": "one", "type": "image", "position": {"x": 0, "y": 0},
            "data": {"label": "preserve"}}], "edges": [], "expectedRevision": 0}
        self.gateway.store.put(key, local)
        original = self.gateway.store._path(key).read_bytes()
        calls = []
        def request(method, path, value, canvas_id):
            calls.append((method, path, value, canvas_id))
            if path == "/api/canvases":
                return {"id": "new-cloud-copy"}
            if method == "GET":
                return {"revision": 0, "nodes": [], "edges": []}
            self.assertEqual(canvas_id, "new-cloud-copy")
            self.assertEqual(value["expectedRevision"], 0)
            return {"revision": 1}
        migration = module.LegacyCanvasMigration(self.gateway.store)
        self.assertEqual(migration.run(key, request, lambda: None), 1)
        self.assertEqual(migration.run(key, request, lambda: None), 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.gateway.store._path(key).read_bytes(), original)
