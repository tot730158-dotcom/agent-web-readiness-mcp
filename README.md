# agent-web-readiness-mcp

[![M8ven Score](https://m8ven.ai/badge/mcp/tot730158-dotcom-agent-web-readiness-mcp-mkdnyt?v=e1928ce1ecbc530929f47e6180080e4f)](https://m8ven.ai/mcp/tot730158-dotcom-agent-web-readiness-mcp-mkdnyt?s=readme)

A zero-dependency [Model Context Protocol](https://modelcontextprotocol.io)
server that checks whether a website is ready for AI agents: `llms.txt`
validity, AI-crawler rules in `robots.txt`, and a 0–100 agent-readiness
score with prioritised fixes.

- **Python standard library only** — no `pip install`, no build step.
  Requires Python 3.10+.
- **Local tools are free and make no network requests.** You (or your
  agent) paste in the `llms.txt` / `robots.txt` content; nothing leaves
  your machine and no API key is needed.
- **One optional cloud tool** audits live domains through Apify, using
  *your own* Apify account. It only runs if you set `APIFY_TOKEN` in the
  server's environment on your machine (see below).

## Tools

| Tool | What it does | Network |
| --- | --- | --- |
| `check_llms_txt` | Validate `llms.txt` content: H1 title, blockquote summary, `##` sections, Markdown links, link descriptions, HTTPS, duplicate URLs. Returns score, checks, issues, parsed links/sections. | None |
| `audit_robots_ai` | Audit `robots.txt` content for AI crawlers (GPTBot, ChatGPT-User, OAI-SearchBot, ClaudeBot, Claude-User, anthropic-ai, PerplexityBot, Perplexity-User, Google-Extended, CCBot, Bytespider, Meta-ExternalAgent, Applebot-Extended, Amazonbot, cohere-ai): `allowed` / `blocked` / `partially_blocked` / `allowed_by_default` per crawler, plus declared sitemaps. | None |
| `score_agent_readiness` | Combine `llms.txt` + `robots.txt` content and optional boolean signals (`has_sitemap`, `has_json_ld`, `has_openapi_or_mcp`, `https`, `has_meta_description`) into a 0–100 score, grade, breakdown and recommendations. | None |
| `apify_cloud_audit` | **Optional.** Live-domain audit via the Apify Actor below: fetches the real site, checks llms.txt/sitemap/JSON-LD, and generates a draft `llms.txt` + `robots.txt` snippet. Needs `APIFY_TOKEN` in the server environment; without it, returns setup guidance. | Apify API only |

### About the optional cloud audit and your token

`apify_cloud_audit` runs the
[AI Readiness & llms.txt Fix Kit](https://apify.com/ttt_823/ai-readiness-llms-fix-kit)
Actor on **your** Apify account (pay-per-event pricing is shown on the
Actor page; error/robots-blocked rows are free).

- The token is read only from the `APIFY_TOKEN` environment variable on
  your machine, at call time. It is never hardcoded in this repo, never
  logged, and never included in tool results.
- It is sent only as the `Authorization: Bearer …` header to
  `api.apify.com`. Never paste your token into a chat with an agent —
  put it in the MCP server config's `env` block instead.
- If `APIFY_TOKEN` is unset, the tool explains how to enable it and the
  three local tools keep working for free.

Related Actor: turn documentation into retrieval-ready chunks with
[Docs to RAG Chunks](https://apify.com/ttt_823/docs-to-rag-chunks).

## Install

One command, no clone (requires [uv](https://docs.astral.sh/uv/)):

```bash
uvx --from git+https://github.com/tot730158-dotcom/agent-web-readiness-mcp agent-web-readiness-mcp
```

That speaks MCP over stdio; Ctrl-C to stop. In any MCP client config,
use `uvx` as the command with args
`["--from", "git+https://github.com/tot730158-dotcom/agent-web-readiness-mcp", "agent-web-readiness-mcp"]`.

Or clone and run directly (Python 3.10+, no dependencies):

```bash
git clone https://github.com/tot730158-dotcom/agent-web-readiness-mcp.git
cd agent-web-readiness-mcp
python3 server.py   # speaks MCP over stdio; Ctrl-C to stop
```

In the path-based snippets below, replace
`/absolute/path/to/agent-web-readiness-mcp` with your real path. The
`APIFY_TOKEN` env entry is optional — omit it entirely to use only the
free local tools.

## Glama listing

[![tot730158-dotcom/agent-web-readiness-mcp MCP server](https://glama.ai/mcp/servers/tot730158-dotcom/agent-web-readiness-mcp/badges/score.svg)](https://glama.ai/mcp/servers/tot730158-dotcom/agent-web-readiness-mcp)

This server is listed on Glama:
<https://glama.ai/mcp/servers/tot730158-dotcom/agent-web-readiness-mcp>
— browse its tools and quality score there, or test it online with
[MCP Inspector](https://glama.ai/mcp/inspector) before installing.

### Claude Desktop

Edit `claude_desktop_config.json` (Settings → Developer → Edit Config):

```json
{
  "mcpServers": {
    "agent-web-readiness": {
      "command": "python3",
      "args": ["/absolute/path/to/agent-web-readiness-mcp/server.py"],
      "env": { "APIFY_TOKEN": "your-apify-token-optional" }
    }
  }
}
```

### Cursor

Create `.cursor/mcp.json` in your project (or `~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "agent-web-readiness": {
      "command": "python3",
      "args": ["/absolute/path/to/agent-web-readiness-mcp/server.py"],
      "env": { "APIFY_TOKEN": "your-apify-token-optional" }
    }
  }
}
```

### Windsurf

Edit `~/.codeium/windsurf/mcp_config.json`:

```json
{
  "mcpServers": {
    "agent-web-readiness": {
      "command": "python3",
      "args": ["/absolute/path/to/agent-web-readiness-mcp/server.py"],
      "env": { "APIFY_TOKEN": "your-apify-token-optional" }
    }
  }
}
```

### OpenCode

Add to `opencode.json` in your project (or `~/.config/opencode/opencode.json`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "agent-web-readiness": {
      "type": "local",
      "command": ["python3", "/absolute/path/to/agent-web-readiness-mcp/server.py"],
      "environment": { "APIFY_TOKEN": "your-apify-token-optional" },
      "enabled": true
    }
  }
}
```

## Example prompts

- “Here is my llms.txt — check it and fix every issue.”
- “Audit this robots.txt: which AI crawlers can read my site?”
- “Score my agent readiness from these two files; I have a sitemap and
  JSON-LD but no OpenAPI spec.”
- “Run a cloud audit on example.com and show me the generated llms.txt
  draft.” (needs `APIFY_TOKEN`)

## Development

```bash
python3 -m unittest discover -s tests -v
```

No dependencies to install. `server.py` is the whole server; the pure
functions (`check_llms_txt`, `audit_robots_ai`, `score_agent_readiness`,
`apify_cloud_audit`) can also be imported directly.

## License

[MIT](LICENSE)

## Hosted Cloud / Batch API (Apify)

[![Apify](https://img.shields.io/badge/Apify-ttt__823-blue)](https://apify.com/ttt_823)

- [Grok PR Review](https://apify.com/ttt_823/grok-pr-review)
- [AI Readiness & llms.txt Fix Kit](https://apify.com/ttt_823/ai-readiness-llms-fix-kit)
- [Docs to RAG Chunks](https://apify.com/ttt_823/docs-to-rag-chunks)
- [Pricing & Changelog Monitor](https://apify.com/ttt_823/pricing-changelog-monitor)
- [B2B Tech-Stack & Hiring Signals](https://apify.com/ttt_823/b2b-techstack-hiring-signals)
