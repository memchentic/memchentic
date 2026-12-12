# Marketplace Plugin

The **Memchentic** plugin teaches your coding agent when to recall memories,
when to save them, and how entries differ from guides. Install it from
`https://github.com/memchentic/memchentic`.

Install steps: {doc}`install-marketplace`. Connect the server first:
{doc}`connect-mcp`.

Install the plugin and connect the server. The agent recalls and captures on
its own. The server already sends this loop in its MCP instructions to every
client; the plugin repeats it inside Cursor (rules plus a session-start
hook), Claude Code (a session-start hook), and OpenCode (a plugin package
installed from the git subdirectory; tested on OpenCode 2.5.1, with a
best-effort V1 twin for 1.18.29+), in both the desktop apps and the CLIs. The hooks print text
only: they make no network calls and need no extra login.
Do not load a skill or run `/memchentic` just to start that habit.

## What it teaches

- **Personal vs groups** — private memory by default; shared groups when you
  choose them
- **Projects** — optional labels inside a space when organising work
- **Entry vs guide** — records of what is true vs standing advice that can
  get stronger over time
- **Short results first** — search starts with summaries; open the full text
  when you need it
- **Hygiene** — spot overlaps and declared replacements; resolve carefully
- **Only when configured** — with no Memchentic server configured, or when a
  call fails, the plugin stays out of the way for that turn
- **No secrets** — do not store passwords, tokens, or private personal data in
  memories

## Pieces

| Piece | Role |
| --- | --- |
| **Rules** (Cursor) | Always-on recall and capture when a Memchentic server is configured |
| **Hooks** (Cursor / Claude Code / OpenCode) | Session start: memchentic is connected, load the tools and run one `find` before the first answer. First tool call of a turn: asks for a `find` when the turn started without one. Mid-turn: tool-call counts nudge a recall or save after a long gap. End of turn: a stop check asks for a save when the turn ran many tools and saved nothing (on OpenCode this is a one-shot follow-up message on session idle, a best-effort approximation of the stop hooks). The rules give one save trigger per memory type |

## Keep the hooks alive across plugin updates

Cursor and Claude Code load plugin hooks once per window or session, from a
versioned cache folder. A plugin update deletes that folder, so the hooks of
open windows stop until you reload them. To avoid this, install the hooks
once at a fixed path:

```bash
bash ~/.cursor/plugins/cache/memchentic-memchentic/memchentic/*/hooks/session-start.sh install
```

This copies the hook script to `~/.local/share/memchentic/hook.sh` and
registers it in `~/.cursor/hooks.json` and `~/.claude/settings.json` (the
second only when Claude Code is installed). Run it again at any time; it
replaces its own entries and keeps your other hooks. Reload open Cursor
windows and restart Claude Code sessions once. After that, the plugin hooks
only keep the installed copy up to date and print nothing, so each event runs
once, and a plugin update reaches the installed copy without a reload.
| **Skills** | Deeper playbooks for recall and capture |
| **Command** | `/memchentic` — optional quick entry point in the host |

Other general coding plugins (planners, style guides, and so on) are separate
installs if you want them — this plugin is only about Memchentic memory.
