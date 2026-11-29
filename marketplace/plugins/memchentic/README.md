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
