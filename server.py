#!/usr/bin/env python3
"""agent-web-readiness-mcp — a zero-dependency MCP server (Python stdlib only).

Local tools (free, no network, no API key):
  - check_llms_txt        Validate llms.txt content you paste in.
  - audit_robots_ai       Audit robots.txt content for AI-crawler rules.
  - score_agent_readiness Score 0-100 from llms.txt / robots.txt / signals.

Optional cloud tool:
  - apify_cloud_audit     Runs the Apify Actor
                          ttt_823/ai-readiness-llms-fix-kit against live
                          domains. Only runs if APIFY_TOKEN is set in the
                          environment on *your* machine; the token is read
                          from the environment at call time, is never
                          hardcoded, logged, or returned, and is sent only
                          as the Authorization header to api.apify.com.

Transport: MCP over stdio, newline-delimited JSON-RPC 2.0.
Run:  python3 server.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request

SERVER_NAME = "agent-web-readiness"
SERVER_VERSION = "0.1.0"
DEFAULT_PROTOCOL_VERSION = "2024-11-05"

APIFY_ACTOR_ID = "ttt_823~ai-readiness-llms-fix-kit"
APIFY_RUN_SYNC_URL = (
    "https://api.apify.com/v2/acts/" + APIFY_ACTOR_ID
    + "/run-sync-get-dataset-items"
)
APIFY_ACTOR_PAGE = "https://apify.com/ttt_823/ai-readiness-llms-fix-kit"

# AI crawlers / agents commonly declared in robots.txt.
AI_CRAWLERS = [
    "GPTBot", "ChatGPT-User", "OAI-SearchBot",
    "ClaudeBot", "Claude-User", "anthropic-ai",
    "PerplexityBot", "Perplexity-User",
    "Google-Extended", "CCBot", "Bytespider",
    "Meta-ExternalAgent", "Applebot-Extended", "Amazonbot",
    "cohere-ai",
]

_LINK_RE = re.compile(r"^\s*-\s*\[([^\]]+)\]\((https?://[^)\s]+)\)\s*(?::\s*(.*))?$")
_ANY_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")


# ---------------------------------------------------------------------------
# check_llms_txt
# ---------------------------------------------------------------------------

def check_llms_txt(content: str) -> dict:
    """Validate llms.txt content (https://llmstxt.org format). Pure/local."""
    if not isinstance(content, str) or not content.strip():
        return {
            "valid": False,
            "score": 0,
            "issues": ["No llms.txt content provided. Paste the file content "
                       "into the `content` argument (this tool makes no "
                       "network requests)."],
            "checks": {},
            "links": [],
            "sections": [],
        }

    lines = content.splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    issues: list[str] = []
    checks: dict[str, bool] = {}

    # H1 title must be the first non-empty line.
    checks["has_h1_title"] = bool(non_empty and non_empty[0].startswith("# "))
    if not checks["has_h1_title"]:
        issues.append("Missing H1 title as the first line (e.g. `# My Site`).")
    title = non_empty[0][2:].strip() if checks["has_h1_title"] else None

    # Blockquote summary.
    checks["has_blockquote_summary"] = any(
        ln.lstrip().startswith(">") for ln in lines)
    if not checks["has_blockquote_summary"]:
        issues.append("Missing blockquote summary (`> One-line description`).")

    # H2 sections and their links.
    sections: list[dict] = []
    current: dict | None = None
    links: list[dict] = []
    for ln in lines:
        if ln.startswith("## "):
            current = {"name": ln[3:].strip(), "link_count": 0}
            sections.append(current)
            continue
        m = _LINK_RE.match(ln)
        if m:
            links.append({
                "name": m.group(1).strip(),
                "url": m.group(2).strip(),
                "description": (m.group(3) or "").strip() or None,
                "section": current["name"] if current else None,
            })
            if current is not None:
                current["link_count"] += 1

    checks["has_sections"] = bool(sections)
    if not sections:
        issues.append("No `## Section` headings found.")
    checks["has_links"] = bool(links)
    if not links:
        issues.append("No Markdown list links (`- [Name](https://…): notes`).")

    described = [l for l in links if l["description"]]
    checks["links_have_descriptions"] = bool(links) and len(described) == len(links)
    if links and not checks["links_have_descriptions"]:
        issues.append(
            f"{len(links) - len(described)} of {len(links)} links have no "
            "`: description` after the URL.")

    checks["all_links_https"] = bool(links) and all(
        l["url"].startswith("https://") for l in links)
    if links and not checks["all_links_https"]:
        issues.append("Some links are not https:// URLs.")

    urls = [l["url"] for l in links]
    checks["no_duplicate_urls"] = len(urls) == len(set(urls))
    if not checks["no_duplicate_urls"]:
        issues.append("Duplicate URLs in the link list.")

    checks["has_optional_section"] = any(
        s["name"].lower() == "optional" for s in sections)

    empty_sections = [s["name"] for s in sections if s["link_count"] == 0]
    if empty_sections:
        issues.append("Sections with no links: " + ", ".join(empty_sections))

    # Weighted score.
    score = 0
    score += 25 if checks["has_h1_title"] else 0
    score += 15 if checks["has_blockquote_summary"] else 0
    score += 15 if checks["has_sections"] else 0
    score += 20 if checks["has_links"] else 0
    score += 10 if checks["links_have_descriptions"] else 0
    score += 5 if checks["all_links_https"] else 0
    score += 5 if checks["no_duplicate_urls"] and links else 0
    score += 5 if checks["has_optional_section"] else 0

    return {
        "valid": checks["has_h1_title"] and checks["has_links"],
        "score": score,
        "title": title,
        "checks": checks,
        "issues": issues,
        "link_count": len(links),
        "links": links,
        "sections": sections,
    }


# ---------------------------------------------------------------------------
# audit_robots_ai
# ---------------------------------------------------------------------------

def _parse_robots(content: str) -> tuple[list[dict], list[str]]:
    """Return (groups, sitemaps). Each group: {agents:[...], rules:[(k,v)]}."""
    groups: list[dict] = []
    sitemaps: list[str] = []
    current: dict | None = None
    seen_rule_in_group = False

    for raw in content.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "sitemap":
            sitemaps.append(value)
        elif key == "user-agent":
            if current is None or seen_rule_in_group:
                current = {"agents": [], "rules": []}
                groups.append(current)
                seen_rule_in_group = False
            current["agents"].append(value)
        elif key in ("allow", "disallow") and current is not None:
            current["rules"].append((key, value))
            seen_rule_in_group = True
    return groups, sitemaps


def _group_status(rules: list[tuple[str, str]]) -> str:
    disallows = [v for k, v in rules if k == "disallow" and v]
    allows = [v for k, v in rules if k == "allow" and v]
    if "/" in disallows and "/" not in allows:
        return "blocked"
    if not disallows:
        return "allowed"
    return "partially_blocked"


def audit_robots_ai(content: str) -> dict:
    """Audit robots.txt content for AI-crawler access. Pure/local."""
    if not isinstance(content, str) or not content.strip():
        return {
            "score": 0,
            "issues": ["No robots.txt content provided. Paste the file "
                       "content into the `content` argument (this tool "
                       "makes no network requests)."],
            "crawlers": {},
            "sitemaps": [],
        }

    groups, sitemaps = _parse_robots(content)
    by_agent: dict[str, list[tuple[str, str]]] = {}
    for g in groups:
        for agent in g["agents"]:
            by_agent.setdefault(agent.lower(), []).extend(g["rules"])
    wildcard_rules = by_agent.get("*")

    crawlers: dict[str, dict] = {}
    for name in AI_CRAWLERS:
        explicit = by_agent.get(name.lower())
        if explicit is not None:
            crawlers[name] = {"status": _group_status(explicit),
                              "source": "explicit"}
        elif wildcard_rules is not None:
            crawlers[name] = {"status": _group_status(wildcard_rules),
                              "source": "wildcard (*)"}
        else:
            crawlers[name] = {"status": "allowed_by_default",
                              "source": "not mentioned"}

    counts = {"allowed": 0, "allowed_by_default": 0,
              "partially_blocked": 0, "blocked": 0}
    for c in crawlers.values():
        counts[c["status"]] += 1
    explicit_count = sum(1 for c in crawlers.values()
                         if c["source"] == "explicit")

    issues: list[str] = []
    blocked = [n for n, c in crawlers.items() if c["status"] == "blocked"]
    if blocked:
        issues.append("Fully blocked AI crawlers: " + ", ".join(blocked))
    if explicit_count == 0:
        issues.append("No AI crawler is named explicitly; add explicit "
                      "User-agent groups so your intent is unambiguous.")
    if not sitemaps:
        issues.append("No `Sitemap:` line declared in robots.txt.")

    # Score: explicit, permissive AI access is the goal of this audit.
    total = len(AI_CRAWLERS)
    access = (counts["allowed"] + counts["allowed_by_default"]
              + 0.5 * counts["partially_blocked"]) / total
    score = round(70 * access
                  + 20 * (explicit_count / total)
                  + (10 if sitemaps else 0))

    return {
        "score": score,
        "crawlers": crawlers,
        "counts": counts,
        "explicit_ai_groups": explicit_count,
        "sitemaps": sitemaps,
        "issues": issues,
    }


# ---------------------------------------------------------------------------
# score_agent_readiness
# ---------------------------------------------------------------------------

_SIGNAL_POINTS = {
    "has_sitemap": (10, "Publish a sitemap.xml and declare it in robots.txt."),
    "has_json_ld": (10, "Add JSON-LD structured data (Organization/WebSite/Article)."),
    "has_openapi_or_mcp": (10, "Expose an OpenAPI spec or an MCP server for agents."),
    "https": (5, "Serve the site over HTTPS everywhere."),
    "has_meta_description": (5, "Add a meta description to key pages."),
}


def score_agent_readiness(args: dict) -> dict:
    """Combine local checks into a 0-100 agent-readiness score. No network."""
    args = args or {}
    llms = check_llms_txt(args.get("llms_txt") or "")
    robots = audit_robots_ai(args.get("robots_txt") or "")
    signals = args.get("signals") or {}
    if not isinstance(signals, dict):
        signals = {}
    # A declared sitemap in robots.txt counts even if the signal is absent.
    if robots.get("sitemaps"):
        signals = {**signals, "has_sitemap": True}

    breakdown = [
        {"area": "llms.txt", "points": round(0.30 * llms["score"], 1),
         "max": 30, "detail_score": llms["score"]},
        {"area": "robots.txt AI access",
         "points": round(0.30 * robots["score"], 1),
         "max": 30, "detail_score": robots["score"]},
    ]
    recommendations: list[str] = []
    recommendations.extend("llms.txt: " + i for i in llms["issues"])
    recommendations.extend("robots.txt: " + i for i in robots["issues"])

    for key, (points, advice) in _SIGNAL_POINTS.items():
        earned = points if signals.get(key) else 0
        breakdown.append({"area": key, "points": earned, "max": points,
                          "present": bool(signals.get(key))})
        if not earned:
            recommendations.append(advice)

    total = round(sum(b["points"] for b in breakdown))
    total = max(0, min(100, total))
    grade = ("A" if total >= 85 else "B" if total >= 70 else
             "C" if total >= 50 else "D" if total >= 30 else "F")

    return {
        "score": total,
        "grade": grade,
        "breakdown": breakdown,
        "recommendations": recommendations,
        "llms_txt": llms,
        "robots_txt": robots,
        "note": "Local estimate from content you provided; no network "
                "requests were made. For a live-domain audit with "
                "generated fixes, see apify_cloud_audit / " + APIFY_ACTOR_PAGE,
    }


# ---------------------------------------------------------------------------
# apify_cloud_audit (optional; needs APIFY_TOKEN in the user's environment)
# ---------------------------------------------------------------------------

def apify_cloud_audit(args: dict, token: str | None = None,
                      opener=None) -> dict:
    """Run the Apify AI-readiness Actor for live domains.

    The token comes only from the APIFY_TOKEN environment variable on the
    user's machine (or the explicit `token` parameter in tests). It is sent
    solely as the Authorization header to api.apify.com and is never
    included in the result.
    """
    args = args or {}
    domains = args.get("domains") or []
    if isinstance(domains, str):
        domains = [domains]
    domains = [str(d).strip() for d in domains if str(d).strip()]
    if not domains:
        return {"error": "Provide `domains`: a list of domains to audit, "
                         "e.g. [\"example.com\"]."}
    if len(domains) > 100:
        return {"error": "At most 100 domains per run (Actor limit)."}

    if token is None:
        token = os.environ.get("APIFY_TOKEN", "").strip()
    if not token:
        return {
            "error": "APIFY_TOKEN is not set, so the optional cloud audit "
                     "cannot run. The three local tools are free and need "
                     "no token. To enable this tool, create an Apify "
                     "account, then set APIFY_TOKEN in this MCP server's "
                     "environment on your own machine (never paste the "
                     "token into chat). Actor: " + APIFY_ACTOR_PAGE,
            "cloud_audit_available": False,
        }

    payload = {
        "domains": domains,
        "checkLlmsTxt": bool(args.get("check_llms_txt", True)),
        "generateFixes": bool(args.get("generate_fixes", True)),
        "respectRobots": bool(args.get("respect_robots", True)),
    }
    try:
        timeout = int(args.get("timeout_seconds", 180))
    except (TypeError, ValueError):
        timeout = 180
    timeout = max(10, min(300, timeout))

    request = urllib.request.Request(
        APIFY_RUN_SYNC_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
        },
        method="POST",
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        return {"error": f"Apify API returned HTTP {exc.code}.",
                "detail": detail.replace(token, "[redacted]")}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"Could not reach the Apify API: {exc}"}

    try:
        items = json.loads(body)
    except json.JSONDecodeError:
        return {"error": "Apify API returned non-JSON output.",
                "detail": body[:500].replace(token, "[redacted]")}
    return {"cloud_audit_available": True, "domains": domains,
            "results": items}


# ---------------------------------------------------------------------------
# MCP / JSON-RPC plumbing
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "name": "check_llms_txt",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "description": "Validate llms.txt content locally (free, no network): "
                       "H1 title, blockquote summary, sections, links, "
                       "descriptions, HTTPS, duplicates. Paste the file "
                       "content in `content`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string",
                            "description": "Full text content of llms.txt."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "audit_robots_ai",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "description": "Audit robots.txt content locally (free, no network) "
                       "for AI-crawler rules (GPTBot, ClaudeBot, "
                       "PerplexityBot, Google-Extended, CCBot, …): "
                       "allowed / blocked / partially_blocked per crawler.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "content": {"type": "string",
                            "description": "Full text content of robots.txt."},
            },
            "required": ["content"],
        },
    },
    {
        "name": "score_agent_readiness",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "description": "Score a site's agent readiness 0-100 locally (free, "
                       "no network) from llms.txt + robots.txt content and "
                       "optional boolean signals, with prioritised fixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "llms_txt": {"type": "string",
                             "description": "llms.txt content (optional)."},
                "robots_txt": {"type": "string",
                               "description": "robots.txt content (optional)."},
                "signals": {
                    "type": "object",
                    "description": "Optional booleans: has_sitemap, "
                                   "has_json_ld, has_openapi_or_mcp, https, "
                                   "has_meta_description.",
                    "properties": {
                        k: {"type": "boolean"} for k in _SIGNAL_POINTS
                    },
                    "additionalProperties": False,
                },
            },
        },
    },
    {
        "name": "apify_cloud_audit",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "description": "OPTIONAL live-domain audit via the Apify Actor "
                       "ttt_823/ai-readiness-llms-fix-kit (fetches the real "
                       "site, generates draft llms.txt + robots fixes; "
                       "pay-per-event on your own Apify account). Requires "
                       "APIFY_TOKEN set in this server's environment on "
                       "your machine. Without it, returns setup guidance; "
                       "the local tools stay free.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domains": {
                    "type": "array", "items": {"type": "string"},
                    "description": "Domains to audit, e.g. [\"example.com\"] "
                                   "(max 100).",
                },
                "check_llms_txt": {"type": "boolean", "default": True},
                "generate_fixes": {"type": "boolean", "default": True},
                "respect_robots": {"type": "boolean", "default": True},
                "timeout_seconds": {"type": "integer", "default": 180},
            },
            "required": ["domains"],
        },
    },
]

_TOOL_FUNCS = {
    "check_llms_txt": lambda a: check_llms_txt(a.get("content") or ""),
    "audit_robots_ai": lambda a: audit_robots_ai(a.get("content") or ""),
    "score_agent_readiness": score_agent_readiness,
    "apify_cloud_audit": apify_cloud_audit,
}


def handle_request(request: dict) -> dict | None:
    """Handle one JSON-RPC message. Returns a response dict or None
    (for notifications)."""
    if not isinstance(request, dict):
        return _error(None, -32600, "Invalid Request")
    method = request.get("method")
    req_id = request.get("id")
    params = request.get("params") or {}

    if method is None:
        return _error(req_id, -32600, "Invalid Request: missing method")
    if method.startswith("notifications/"):
        return None

    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion")
                               or DEFAULT_PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": "Local tools are free and make no network "
                            "requests: paste llms.txt / robots.txt content. "
                            "apify_cloud_audit is optional and needs "
                            "APIFY_TOKEN in the server environment.",
        }
        return _result(req_id, result)

    if method == "ping":
        return _result(req_id, {})

    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name not in _TOOL_FUNCS:
            return _error(req_id, -32602, f"Unknown tool: {name}")
        if not isinstance(arguments, dict):
            return _error(req_id, -32602, "arguments must be an object")
        try:
            output = _TOOL_FUNCS[name](arguments)
        except Exception as exc:  # never crash the stdio loop on a tool bug
            output = {"error": f"Tool failed: {exc}"}
        return _result(req_id, {
            "content": [{"type": "text",
                         "text": json.dumps(output, indent=2,
                                            ensure_ascii=False)}],
            "isError": bool(isinstance(output, dict) and output.get("error")),
        })

    return _error(req_id, -32601, f"Method not found: {method}")


def _result(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id,
            "error": {"code": code, "message": message}}


def main(stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            response = _error(None, -32700, "Parse error")
        else:
            response = handle_request(request)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
