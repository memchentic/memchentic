# AGENTS.md — memchentic in-repo marketplace

Single-plugin marketplace embedded in `memchentic/memchentic`.

Host catalogs (repo root — required for Cursor GitHub import):

- `.cursor-plugin/marketplace.json`
- `.claude-plugin/marketplace.json`

Plugin payload: `marketplace/plugins/memchentic/`.

Marketplace name: `memchentic`.
Plugin id: `memchentic`.

## Ownership

This plugin teaches agents how to use the **memchentic** MCP (spaces, entries,
guides, hybrid find). User docs live under `docs/sphinx/`. Portable posture /
coding / planning craft lives in
[`nodadyoushutup/marketplace`](https://github.com/nodadyoushutup/marketplace)
— install those plugins; do not fork them under `memchentic-*`.

| Keep here | Refuse / use public instead |
| --- | --- |
| memchentic tool loop, entry vs guide, space defaults | Standing posture, language standards, worktrees |
| Gated recall/capture when the memchentic MCP is connected | Portable planners / tech-lead / debugger agents |

## Plugin prefix rule

| Short key | Marketplace id | Allowed basenames |
| --- | --- | --- |
| `memchentic` | `memchentic` | `memchentic` or `memchentic-*` |

## Version bumps

Before every commit that changes shipped content under
`marketplace/plugins/memchentic/`, bump the plugin semver in both host
manifests, both root catalogs, and the OpenCode `package.json` (default
patch).

Run `python3 scripts/check_plugin.py` from the repository root before the
commit. It fails when the versioned files disagree on the plugin version, when a
URL or path in them is wrong, or when the rules, skills and hook drift apart
(including the OpenCode plugin texts in `src/text.ts` versus
`hooks/session-start.sh`).
