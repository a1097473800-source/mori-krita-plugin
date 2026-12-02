"""New website workflows retain private sessions and explicit bridge methods."""
import json
import unittest

import test_gateway as fixture


TASK = "11111111-1111-4111-8111-111111111111"
CANVAS = "22222222-2222-4222-8222-222222222222"


class FeatureCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.GatewayTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.gateway, self.client = self.fixture.gateway, self.fixture.client

    def test_connection_and_layer_workflows_preserve_payload_query_and_canvas(self):
        payload = {"clientRequestId": "one-explicit-submission", "sourceAssetId": "reference",
                   "scopes": ["mori:read"], "canvasIds": [CANVAS]}
        routes = (("GET", "/api/mcp/connections"), ("POST", "/api/mcp/connections"),
                  ("DELETE", "/api/mcp/connections/" + TASK),
                  ("POST", "/api/layer-extractions"),
                  ("GET", "/api/layer-extractions/" + TASK + "?refresh=1"),
                  ("POST", "/api/layer-extractions/" + TASK + "/cancel"))
        for method, path in routes:
            with self.subTest(method=method, path=path):
                body = json.dumps(payload).encode() if method == "POST" else None
                before = len(self.client.calls)
                self.gateway.handle(method, path, body, browser_user="alice", enforce_user=True,
                                    browser_canvas=CANVAS)
                self.assertEqual(len(self.client.calls), before + 1)
                self.assertEqual(self.client.calls[-1], (method, path, payload if body else None))
                self.assertEqual(self.client.canvas_calls[-1], (method, path, CANVAS))

    def test_wrong_methods_unknown_routes_and_other_accounts_never_reach_server(self):
        routes = {"/api/mcp/connections": {"GET", "POST"},
                  "/api/mcp/connections/" + TASK: {"DELETE"},
                  "/api/layer-extractions": {"POST"},
                  "/api/layer-extractions/" + TASK: {"GET"},
                  "/api/layer-extractions/" + TASK + "/cancel": {"POST"}}
        for path, allowed in routes.items():
            for method in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"} - allowed:
                with self.subTest(method=method, path=path), self.assertRaises(fixture.GatewayError):
                    self.gateway.handle(method, path, b"{}")
            with self.subTest(path=path), self.assertRaises(fixture.GatewayError) as raised:
                self.gateway.handle(next(iter(allowed)), path, browser_user="bob", enforce_user=True)
            self.assertEqual(raised.exception.status, 401)
        for path in ("/api/mcp/connections/not-an-id", "/api/mcp/authorize/" + TASK,
                     "/api/layer-extractions/" + TASK + "/save", "/api/layer-extractions/not-an-id",
                     "/api/admin/mcp", "/api/mcp/connections/" + TASK + "/extra"):
            with self.subTest(path=path), self.assertRaises(fixture.GatewayError):
                self.gateway.handle("POST", path, b"{}")
        self.assertEqual(self.client.calls, [])

    def test_connection_secret_from_an_old_account_is_discarded(self):
        self.client.responses[("POST", "/api/mcp/connections")] = {"token": "synthetic-private-token"}
        self.client.raw_hook = lambda *_: setattr(self.client, "user_id", "bob")
        with self.assertRaises(fixture.GatewayError) as raised:
            self.gateway.handle("POST", "/api/mcp/connections", b"{}",
                                browser_user="alice", enforce_user=True)
        self.assertEqual(raised.exception.status, 401)
        self.assertEqual(len(self.client.calls), 1)
