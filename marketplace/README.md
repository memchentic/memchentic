# memchentic plugin marketplace

Single-plugin marketplace for this repo. Plugin content lives under
`marketplace/plugins/memchentic/`. Host catalogs stay at the **repo root** so
Cursor and Claude Code can import `memchentic/memchentic`
directly (Cursor’s marketplace add has no subdirectory path flag).

Install the plugin and connect the **memchentic** MCP. Do not load a skill or
run `/memchentic` just to start the recall/capture habit.

The plugin supports Cursor and Claude Code, both the desktop app and the CLI.
The memchentic server also sends the loop in its MCP instructions, so any MCP
client gets the core behavior; the plugin repeats it inside the session.

- **Cursor** — alwaysApply rules plus `sessionStart`, `postToolUse` and
  `stop` hooks.
- **Claude Code** — `SessionStart`, `UserPromptSubmit`, `PostToolUse` and
  `Stop` hooks.

The tool hooks count calls and nudge the agent after a long stretch without a
recall or a save. The stop hooks end a long turn that saved nothing with one
capture check: save what the turn taught, or say nothing qualifies.

The hooks print text only. They make no network calls and need no login: the
agent reaches memchentic only through its MCP connection.

## Install — Cursor

1. Open **Dashboard → Settings → Plugins**.
2. Import: `https://github.com/memchentic/memchentic`
3. Install **memchentic**.

Or from the shell:

```shell
agent plugin marketplace add https://github.com/memchentic/memchentic.git
```

## Install — Claude Code

```shell
claude plugin marketplace add memchentic/memchentic
claude plugin install memchentic@memchentic
```

Pair with public plugins from
[`nodadyoushutup/marketplace`](https://github.com/nodadyoushutup/marketplace)
(`global`, `code`, `business-analyst`, …). Connect the **memchentic** MCP
server in the host so recall/capture tools are available.

## Layout

| Path | Role |
| --- | --- |
| `marketplace/plugins/memchentic/` | Plugin payload (rules, skills, hooks, commands) |
| `.cursor-plugin/marketplace.json` | Cursor catalog |
| `.claude-plugin/marketplace.json` | Claude Code catalog |

## Source of truth

This tree is the live home of **`memchentic`**. Edit here.
Tool contracts are the docstrings in
`application/mcp/src/memchentic/mcp/server.py`. The user-facing tool summary
is `docs/sphinx/source/mcp-tools.md`. The full user documentation lives in
the repository `memchentic/docs`.
