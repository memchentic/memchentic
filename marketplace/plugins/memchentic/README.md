# memchentic

Agent craft for the **memchentic** MCP. Install when the memchentic MCP is (or
will be) connected. AlwaysApply rules stay lean; full tool routing loads on
demand.

## Rules (Cursor)

| Rule | Apply | Purpose |
| --- | --- | --- |
| `memchentic-recall` | always | Recall before acting (`find`, then `guide_find` / `about_path`) |
| `memchentic-capture` | always | Save entries + guides as soon as something durable is learned |

## Hooks (Cursor and Claude Code)

Each host has its own hook file, so no host parses another host's keys. Both
run `hooks/session-start.sh`, which prints text only (no network, no login).

| Host | File | Events |
| --- | --- | --- |
| Cursor | `hooks/hooks.json` | `sessionStart`, `postToolUse`, `stop` |
| Claude Code | `hooks/claude.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop` |

The session-start hook primes memchentic: it tells the agent the tools are
connected, to load them and run one `find` before its first answer, and
gives the loop in short form. The other events keep the loop running in the
turn. `UserPromptSubmit` (Claude Code) reminds the agent to recall when a
task starts. `postToolUse` counts tool calls and nudges a recall or save
after a long gap. `stop` checks the end of a turn that ran many tools and
saved nothing, and asks for a save or one line saying nothing qualifies. The
stop check runs once per turn. The rules carry the save triggers, one per
memory type. Claude Code does not load Cursor rules, so the hook text carries
the same loop there.

No per-session skill load and no `/memchentic` are required to start the
habit.

## Hooks (OpenCode)

OpenCode has no marketplace catalog format; the plugin is a package with a
`package.json` entrypoint (`src/index.ts`) installable from a git
subdirectory. Tested with V2 (OpenCode 2.5.1). One package also carries a
V1 twin for OpenCode **1.18.29 or newer** (the object entrypoint with both
`setup()` and `server()`): V2 uses `setup()`, V1 uses `server()`, kept as
separate implementations in `src/index.ts` and `src/v1.ts` over the shared
counting core in `src/core.ts`. The V1 hooks were verified against real
1.18.29 and 1.19.6 hosts via a local plugin file; the V1 package-installer
route was not verifiable in the sandbox used for development, so treat V1
as best-effort until it is exercised end-to-end from the published git spec. The injected texts in `src/text.ts` are verbatim
copies of `hooks/session-start.sh`; `scripts/check_plugin.py` fails when
they drift. The plugin makes no network calls and never calls memchentic
itself — it only checks that a memchentic MCP server is connected and
injects text when it is. With no connected memchentic MCP it stays silent.

```shell
opencode plugin add 'github:memchentic/memchentic#main::path:marketplace/plugins/memchentic'
```

or in `opencode.json(c)` (V2; on V1 the same entry under the `plugin` key):

```jsonc
{ "plugins": ["github:memchentic/memchentic#main::path:marketplace/plugins/memchentic"] }
```

Then connect the memchentic MCP server as usual — the plugin alone does
nothing without it.

| Cursor / Claude Code event | OpenCode V2 | OpenCode V1 |
| --- | --- | --- |
| `sessionStart` / `SessionStart` (full loop) | session `context` hook, first agent-loop request of a session only | first `chat.message` (the V1 system transform also runs for title generation, which would consume the prime) |
| `UserPromptSubmit` (short reminder, new turn) | session `prompt` hook (also resets per-turn counters) | `chat.message` |
| `postToolUse` / `PostToolUse` (counting, gap nudges) | tool `execute.after` hook → pending reminder on the next model request | `tool.execute.after` → pending reminder on the next system transform |
| `stop` / `Stop` (end-of-turn save check) | `experimental.idle` session hook (with a `session.idle` event fallback) → one synthetic follow-up message | `session.idle` event → one prompt follow-up |

Approximations, honestly: OpenCode has no blocking Stop hook, so the
end-of-turn check is a best-effort one-shot follow-up message (closest to
Cursor's `followup_message`), fired at most once per turn and never looped.
The first turn of a session gets the full loop text in the system prompt
and not the short reminder on the prompt, so the two never stack in one
turn. Skills and the `/memchentic` command are registered by the V2
`setup()`; on V1 the loop hooks work and the skills can be pointed at
directly with a `skills` source for this plugin's `skills/` directory.

## Skills (deeper playbooks)

| Skill | Purpose |
| --- | --- |
| `memchentic` | Index / gate (explicit entry when unsure which playbook) |
| `memchentic-recall` | Recall playbook |
| `memchentic-capture` | Capture playbook (types, write targets, refuse) |
| `memchentic-tools` | Full MCP tool routing by job (all 18 tools) |

## Commands

- `/memchentic` → optional quick entry: gate, then recall and/or capture

## Mental model

```text
you (me)
  ├── personal        private entries/guides
  └── groups[]         shared spaces you belong to
        └── entries / guides
```

- **Entry** — something worth keeping (`remember` / `revise` / `forget`).
- **Guide** — something worth re-teaching next session (`guide_write` /
  `guide_find`; duplicate content strengthens confidence).
- **Find** returns entry digests; **`guide_find`** returns guides; **`open`**
  loads the full body.
- Omit `space_id` on writes → **personal**. Shared writes use `group`,
  `visibility="shared"`, or `space_id`. Admin key is a real user (personal
  default + can create groups); prefer per-user key/JWT for agents.

### Entry types

Closed enum on `remember` (default `note`): `fact`, `preference`, `decision`,
`instruction`, `feedback`, `insight`, `note`. Labels for filter/recall — not
separate pipelines. Meanings and the pick map → skill `memchentic-capture`.

Guides are not an entry type.

## Design notes

The loop is always on while the MCP is connected: recall with `find` (and
`guide_find` / `about_path`) before acting, and `remember` / `guide_write` as
soon as something durable is learned, with no per-turn limit. The server
repeats the loop in its MCP instructions and adds a nudge to tool results
after a stretch without saves. Prefer a connected memchentic MCP when it is ready; do not invent
tool calls when it is disconnected. Never store secrets.
