"""Unit tests for agent-web-readiness-mcp. Stdlib only, no network.

Run:  python3 -m unittest discover -s tests -v
"""

import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import server  # noqa: E402

GOOD_LLMS = """# Example Docs

> Documentation for Example, an agent-friendly product.

## Guides

- [Getting started](https://example.com/start): Install and first steps
- [API reference](https://example.com/api): Full HTTP API

## Optional

- [Changelog](https://example.com/changelog): Release history
"""

GOOD_ROBOTS = """User-agent: GPTBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: *
Allow: /

Sitemap: https://example.com/sitemap.xml
"""

BLOCKING_ROBOTS = """User-agent: GPTBot
Disallow: /

User-agent: *
Disallow: /private/
"""


def call_tool(name, arguments):
    resp = server.handle_request({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    })
    return json.loads(resp["result"]["content"][0]["text"]), resp["result"]


class TestCheckLlmsTxt(unittest.TestCase):
    def test_good_llms_txt_scores_high_and_valid(self):
        result = server.check_llms_txt(GOOD_LLMS)
        self.assertTrue(result["valid"])
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["link_count"], 3)
        self.assertEqual(result["title"], "Example Docs")

    def test_empty_content_is_invalid_with_guidance(self):
        result = server.check_llms_txt("")
        self.assertFalse(result["valid"])
        self.assertEqual(result["score"], 0)
        self.assertTrue(result["issues"])

    def test_missing_h1_and_descriptions_flagged(self):
        result = server.check_llms_txt(
            "## Docs\n\n- [Page](http://example.com/page)\n")
        self.assertFalse(result["checks"]["has_h1_title"])
        self.assertFalse(result["checks"]["links_have_descriptions"])
        self.assertFalse(result["checks"]["all_links_https"])
        self.assertLess(result["score"], 100)

    def test_duplicate_urls_flagged(self):
        result = server.check_llms_txt(
            "# T\n\n> S\n\n## A\n\n"
            "- [One](https://example.com/x): a\n"
            "- [Two](https://example.com/x): b\n")
        self.assertFalse(result["checks"]["no_duplicate_urls"])


class TestAuditRobotsAi(unittest.TestCase):
    def test_explicit_allow_and_sitemap(self):
        result = server.audit_robots_ai(GOOD_ROBOTS)
        self.assertEqual(result["crawlers"]["GPTBot"]["status"], "allowed")
        self.assertEqual(result["crawlers"]["GPTBot"]["source"], "explicit")
        self.assertEqual(result["crawlers"]["PerplexityBot"]["source"],
                         "wildcard (*)")
        self.assertEqual(result["sitemaps"],
                         ["https://example.com/sitemap.xml"])
        self.assertGreater(result["score"], 50)

    def test_blocked_and_partially_blocked(self):
        result = server.audit_robots_ai(BLOCKING_ROBOTS)
        self.assertEqual(result["crawlers"]["GPTBot"]["status"], "blocked")
        self.assertEqual(result["crawlers"]["ClaudeBot"]["status"],
                         "partially_blocked")
        self.assertTrue(any("GPTBot" in i for i in result["issues"]))

    def test_empty_robots_guidance(self):
        result = server.audit_robots_ai("  ")
        self.assertEqual(result["score"], 0)
        self.assertTrue(result["issues"])

    def test_not_mentioned_is_allowed_by_default(self):
        result = server.audit_robots_ai("User-agent: Googlebot\nAllow: /\n")
        self.assertEqual(result["crawlers"]["GPTBot"]["status"],
                         "allowed_by_default")


class TestScoreAgentReadiness(unittest.TestCase):
    def test_full_signals_score_high(self):
        result = server.score_agent_readiness({
            "llms_txt": GOOD_LLMS,
            "robots_txt": GOOD_ROBOTS,
            "signals": {"has_sitemap": True, "has_json_ld": True,
                        "has_openapi_or_mcp": True, "https": True,
                        "has_meta_description": True},
        })
        self.assertGreaterEqual(result["score"], 85)
        self.assertEqual(result["grade"], "A")

    def test_empty_inputs_score_low_with_recommendations(self):
        result = server.score_agent_readiness({})
        self.assertLess(result["score"], 30)
        self.assertEqual(result["grade"], "F")
        self.assertTrue(result["recommendations"])

    def test_sitemap_in_robots_counts_as_signal(self):
        result = server.score_agent_readiness({"robots_txt": GOOD_ROBOTS})
        sitemap = [b for b in result["breakdown"]
                   if b["area"] == "has_sitemap"][0]
        self.assertTrue(sitemap["present"])


class TestApifyCloudAudit(unittest.TestCase):
    def test_missing_token_returns_guidance_without_network(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            result = server.apify_cloud_audit({"domains": ["example.com"]})
        self.assertIn("APIFY_TOKEN", result["error"])
        self.assertFalse(result["cloud_audit_available"])

    def test_missing_domains_rejected(self):
        result = server.apify_cloud_audit({}, token="test-token")
        self.assertIn("domains", result["error"])

    def test_token_sent_only_as_auth_header_and_never_returned(self):
        captured = {}

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return json.dumps([{"domain": "example.com",
                                    "score": 42}]).encode()

        def fake_opener(request, timeout=None):
            captured["url"] = request.full_url
            captured["auth"] = request.get_header("Authorization")
            captured["body"] = json.loads(request.data.decode())
            return FakeResponse()

        result = server.apify_cloud_audit(
            {"domains": ["example.com"]}, token="secret-test-token",
            opener=fake_opener)
        self.assertEqual(captured["auth"], "Bearer secret-test-token")
        self.assertNotIn("secret-test-token", captured["url"])
        self.assertEqual(captured["body"]["domains"], ["example.com"])
        self.assertNotIn("secret-test-token", json.dumps(result))
        self.assertEqual(result["results"][0]["score"], 42)


class TestJsonRpc(unittest.TestCase):
    def test_initialize(self):
        resp = server.handle_request({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(resp["result"]["serverInfo"]["name"],
                         "agent-web-readiness")
        self.assertEqual(resp["result"]["protocolVersion"], "2024-11-05")

    def test_tools_list_has_four_tools(self):
        resp = server.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(names, ["check_llms_txt", "audit_robots_ai",
                                 "score_agent_readiness",
                                 "apify_cloud_audit"])

    def test_tools_call_round_trip(self):
        output, result = call_tool("check_llms_txt", {"content": GOOD_LLMS})
        self.assertTrue(output["valid"])
        self.assertFalse(result["isError"])

    def test_unknown_tool_and_method_errors(self):
        resp = server.handle_request({
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "nope", "arguments": {}}})
        self.assertEqual(resp["error"]["code"], -32602)
        resp = server.handle_request(
            {"jsonrpc": "2.0", "id": 4, "method": "bogus/method"})
        self.assertEqual(resp["error"]["code"], -32601)

    def test_notification_gets_no_response(self):
        self.assertIsNone(server.handle_request(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_stdio_main_loop(self):
        stdin = io.StringIO(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
            + "\nnot json\n")
        stdout = io.StringIO()
        self.assertEqual(server.main(stdin=stdin, stdout=stdout), 0)
        lines = [json.loads(ln) for ln in stdout.getvalue().splitlines()]
        self.assertEqual(lines[0]["result"], {})
        self.assertEqual(lines[1]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
