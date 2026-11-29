# Marketplace Plugin

The **Memchentic** plugin teaches your coding agent when to recall memories,
when to save them, and how entries differ from guides. Install it from
`https://github.com/memchentic/memchentic`.

Install steps: {doc}`install-marketplace`. Connect the server first:
{doc}`connect-mcp`.

Install the plugin and connect the server. The agent recalls and captures on
its own. The server already sends this loop in its MCP instructions to every
client; the plugin repeats it inside Cursor (rules plus a session-start
hook) and Claude Code (a session-start hook), in both the desktop apps and
the CLIs. The hooks print text only:
they make no network calls and need no extra login.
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
| **Hooks** (Cursor / Claude Code) | Session start: memchentic is connected, load the tools and run one `find` before the first answer. Mid-turn: tool-call counts nudge a recall or save after a long gap. End of turn: a stop check asks for a save when the turn ran many tools and saved nothing. The rules give one save trigger per memory type |
| **Skills** | Deeper playbooks for recall and capture |
| **Command** | `/memchentic` — optional quick entry point in the host |

Other general coding plugins (planners, style guides, and so on) are separate
installs if you want them — this plugin is only about Memchentic memory.
