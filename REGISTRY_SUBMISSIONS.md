# Registry submission plan (draft — nothing submitted yet)

Status: **draft only. No submission, PR, claim, or account action has been
made from this repo.** Work through this list only after the GitHub repo is
public, in the order below (later registries index earlier ones).

## Preconditions (do these first)

- [ ] Push this repo to GitHub as
      `tot730158-dotcom/agent-web-readiness-mcp` (public) — the manifests
      (`server.json`, `glama.json`) already reference that owner/name.
- [ ] Decide the distribution package. `server.json` currently declares a
      PyPI package `agent-web-readiness-mcp` 0.1.0 (see `pyproject.toml`,
      console script `agent-web-readiness-mcp = server:main`). The Official
      MCP Registry validates that the declared package exists, so either
      publish 0.1.0 to PyPI first, or edit `server.json` to match whatever
      distribution is actually published. Do not submit a `server.json`
      pointing at a package that does not exist yet.
- [ ] Re-run tests green on the exact commit being submitted:
      `python3 -m unittest discover -s tests -v`
- [ ] Smoke-test the stdio server by hand (initialize → tools/list →
      tools/call for each local tool) with `APIFY_TOKEN` unset, confirming
      the local tools work with no key and no network.
- [ ] Confirm README install snippets still match reality (repo URL,
      `python3 server.py`, optional `APIFY_TOKEN`).

## 1. Official MCP Registry

- Site/docs: https://registry.modelcontextprotocol.io and the publishing
  guide in the `modelcontextprotocol/registry` GitHub repo.
- Manifest in this repo: `server.json`
  (name `io.github.tot730158-dotcom/agent-web-readiness-mcp`, which ties
  the namespace to GitHub auth for that account).
- Draft steps:
  1. Read the registry repo's current `CONTRIBUTING.md` / publishing docs
     end-to-end before starting — the flow and schema version change over
     time; verify the `$schema` URL in `server.json` is still current.
  2. Install the `mcp-publisher` CLI per the official docs.
  3. Authenticate with GitHub (`mcp-publisher login github`) as the repo
     owner so the `io.github.tot730158-dotcom/…` namespace verifies.
  4. Validate, then publish: `mcp-publisher publish` from the repo root
     (it reads `server.json`). Fix any schema errors it reports rather
     than guessing fields.
  5. Verify the listing appears via the registry API/search and that the
     version, description and package match `server.json`.
- CONTRIBUTING-check notes: registry entries are metadata-only (no code
  review of this repo), but the package must exist and the namespace must
  be provably owned; description length limits apply (current draft is
  within 100 chars). Re-check limits in the live schema at submission.

## 2. Smithery

- Site: https://smithery.ai — servers are claimed/published from the
  Smithery dashboard after connecting GitHub.
- Manifest in this repo: `smithery.yaml` (stdio start command,
  `python3 server.py`, optional `apifyToken` config → `APIFY_TOKEN` env).
- Draft steps:
  1. Read Smithery's current publishing docs; confirm `smithery.yaml`
     format (startCommand/configSchema/commandFunction) is unchanged.
  2. Sign in with GitHub, claim/publish `agent-web-readiness-mcp` from
     the public repo, and let Smithery build from `smithery.yaml`.
  3. Test the Smithery-generated install/config in one client with no
     token set (local tools must work), then optionally with a token.
  4. Fill in listing copy from the README; keep the “local tools free /
     cloud optional” distinction explicit so users are not surprised.
- CONTRIBUTING-check notes: Smithery may scan the repo and run the server
  to enumerate tools — the server must start with no env vars and answer
  `initialize`/`tools/list` without network. It does; re-verify before
  submitting. Never put a real token in `smithery.yaml` or the listing.

## 3. Glama

- Site: https://glama.ai/mcp/servers — Glama indexes public MCP repos and
  lets maintainers claim them.
- Manifest in this repo: `glama.json`
  (`maintainers: ["tot730158-dotcom"]`).
- Draft steps:
  1. Check whether the repo is already indexed; if not, use Glama's
     current “add server” flow with the GitHub repo URL.
  2. Claim the listing as the maintainer named in `glama.json` (GitHub
     auth must match that username).
  3. Review Glama's auto-generated tool list/quality checks; fix any
     flagged issue in the repo (e.g. missing license/README) rather than
     arguing with the checker. LICENSE and README are present.
- CONTRIBUTING-check notes: Glama reads `glama.json` from the repo root
  for maintainer verification; keep the username exact. Re-read Glama's
  current schema/docs at claim time in case fields changed.

## 4. PulseMCP

- Site: https://www.pulsemcp.com — directory that also ingests the
  Official MCP Registry, so do this **after** step 1.
- Draft steps:
  1. Search PulseMCP for the server name first; if the registry ingest
     already created the listing, only claim/correct it.
  2. If absent, use PulseMCP's current submit form with the GitHub repo
     URL, one-line description (reuse `server.json` description), and
     category/tags around SEO / web / developer tools as offered.
  3. Verify the listing links back to the correct repo and README.
- CONTRIBUTING-check notes: no repo manifest is required; accuracy of the
  submitted description/category is the main check. Avoid duplicate
  submissions — search first.

## 5. awesome-mcp-servers (community list)

- Repo: https://github.com/punkpeye/awesome-mcp-servers
- Draft steps:
  1. **Read that repo's live `CONTRIBUTING.md` in full before editing**
     (entry format, category list, ordering, and any badge/emoji legend
     change frequently — do not copy format from memory or from this
     file).
  2. Find the single best-fitting existing category (likely a
     search/web/SEO-adjacent section — confirm against the live list)
     and insert one entry in the list's required order (typically
     alphabetical within the category) using the exact format of
     neighbouring entries, including any language/scope markers the
     CONTRIBUTING file defines (this server is Python, local/stdio,
     with an optional cloud tool — mark it exactly as the legend says).
  3. One server per PR; keep the PR description short: what it does,
     that local tools are free/no-key, link to the repo. Do not add
     marketing copy beyond the one-line entry.
  4. Run any link/format checker the CONTRIBUTING file mentions, and
     respond to maintainer review by amending the same PR.
- CONTRIBUTING-check notes: this is the strictest of the five — wrong
  category, wrong order, or wrong entry format is the usual reason for
  rejection. If the live CONTRIBUTING requires the server to already be
  listed elsewhere (e.g. Glama/Smithery) or to meet a maturity bar,
  satisfy that first instead of opening the PR early.

## Copy block (reuse everywhere, keep consistent)

- Name: `agent-web-readiness-mcp`
- One-liner: “Check llms.txt, AI-crawler robots rules and agent readiness
  locally; optional Apify cloud audit.”
- Long description: see README intro. Always state: local tools free,
  no network, no key; cloud audit optional via the user's own
  `APIFY_TOKEN`.
- Links: GitHub repo; Apify Actors
  https://apify.com/ttt_823/ai-readiness-llms-fix-kit and
  https://apify.com/ttt_823/docs-to-rag-chunks (only where the registry
  allows related links — do not spam every field with them).

## Explicitly not done

- No registry submission, claim, PR, or form has been sent.
- No package has been published to PyPI.
- No token of any kind is stored in this repo.
