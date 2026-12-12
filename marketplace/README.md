# memchentic plugin marketplace

Single-plugin marketplace for this repo. Plugin content lives under
`marketplace/plugins/memchentic/`. Host catalogs stay at the **repo root** so
Cursor and Claude Code can import `memchentic/memchentic`
directly (Cursor’s marketplace add has no subdirectory path flag).

Install the plugin and connect the **memchentic** MCP. Do not load a skill or
run `/memchentic` just to start the recall/capture habit.

The plugin supports Cursor, Claude Code, and OpenCode — both the desktop apps
and the CLIs where they have them. The memchentic server also sends the loop
in its MCP instructions, so any MCP client gets the core behavior; the plugin
repeats it inside the session.

- **Cursor** — alwaysApply rules plus `sessionStart`, `postToolUse` and `stop` hooks.
- **Claude Code** — `SessionStart`, `UserPromptSubmit`, `PostToolUse` and `Stop` hooks.
- **OpenCode** — a `package.json` plugin package (no catalog; OpenCode has
  none) with V2 `setup()` and V1 `server()` twins. Tested on OpenCode 2.5.1
  (V2); the V1 twin targets 1.18.29+ on a best-effort basis. The end-of-turn
  check is a one-shot follow-up message at session idle, a best-effort
  approximation of the Claude Stop / Cursor stop hooks.

The session-start hook primes memchentic at the start of each session. The
other hooks keep the loop running mid-turn and at the end of a turn. The
rules give one save trigger per memory type and say when to recall.

The hook prints text only. They make no network calls and need no login: the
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

## Install — OpenCode

OpenCode has no marketplace catalog format; install the plugin package from
the git subdirectory instead:

```shell
opencode plugin add 'github:memchentic/memchentic#main::path:marketplace/plugins/memchentic'
```

or in `opencode.json(c)` (V2; on V1 the same entry under the `plugin` key):

```jsonc
{ "plugins": ["github:memchentic/memchentic#main::path:marketplace/plugins/memchentic"] }
```

Then connect the **memchentic** MCP server as usual — the plugin alone does
nothing without it, and stays silent while no memchentic server is
connected.

## Layout

| Path | Role |
| --- | --- |
| `marketplace/plugins/memchentic/` | Plugin payload (rules, skills, hooks, commands) |
| `.cursor-plugin/marketplace.json` | Cursor catalog |
| `.claude-plugin/marketplace.json` | Claude Code catalog |
| `marketplace/plugins/memchentic/package.json` + `src/` | OpenCode plugin package (no catalog; installed from the git subdirectory) |

## Source of truth

This tree is the live home of **`memchentic`**. Edit here.
Tool contracts are the docstrings in
`application/mcp/src/memchentic/mcp/server.py`. The user-facing tool summary
is `docs/sphinx/source/mcp-tools.md`. The full user documentation lives in
the repository `memchentic/docs`.
