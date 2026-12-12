// memchentic plugin for OpenCode (V2 setup, with a V1 server() twin).
//
// Print-text-only, exactly like hooks/session-start.sh for Cursor and
// Claude Code: this plugin makes no network calls and never calls
// memchentic itself. It only injects the recall/capture loop text for
// the agent, and only while a memchentic MCP server is connected; with
// no connected memchentic server it stays completely silent. The agent
// reaches memchentic solely through its MCP connection.
//
// Hook mapping (Claude/Cursor -> OpenCode V2):
//   SessionStart            -> session context hook, first request only
//   UserPromptSubmit        -> session prompt hook (reminder + reset)
//   PostToolUse             -> tool execute.after hook (counting only)
//   Stop / cursor stop      -> experimental.idle hook (session.idle fallback)
//   /memchentic command     -> command transform
//   skills/*/SKILL.md       -> skill transform (files read at setup)
//
// The injected texts live in ./text.ts as verbatim copies of
// hooks/session-start.sh; scripts/check_plugin.py fails when they drift.
// Counting rules live in ./core.ts. The V1 implementation is ./v1.ts,
// exposed through server() below; the two hook adapters stay separate
// on purpose (see "Support V1" in the OpenCode server-plugin docs).
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { Plugin, Skill } from "@opencode/plugin";
import { countTool, startTurn, stateFor, takeStopCheck, type SessionState } from "./core.ts";
import { CONTEXT, REMINDER } from "./text.ts";
import { server as serverV1 } from "./v1.ts";

const SKILL_IDS = ["memchentic", "memchentic-recall", "memchentic-capture", "memchentic-tools"] as const;

interface Frontmatter {
  name?: string;
  description?: string;
  body: string;
}

/** Split a Markdown file into its frontmatter fields and body. */
function parseFrontmatter(text: string): Frontmatter {
  const match = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*\r?\n?/.exec(text);
  if (!match) return { body: text };
  const fields: Record<string, string> = {};
  const lines = match[1].split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const entry = /^([A-Za-z0-9_-]+):[ \t]*(.*)$/.exec(lines[i]);
    if (!entry) continue;
    const [, key, raw] = entry;
    if (raw === ">" || raw === ">-" || raw === "|" || raw === "|-") {
      const folded = raw.startsWith(">");
      const parts: string[] = [];
      while (i + 1 < lines.length && /^[ \t]/.test(lines[i + 1])) {
        i += 1;
        parts.push(lines[i].trim());
      }
      fields[key] = parts.join(folded ? " " : "\n");
    } else {
      fields[key] = raw.replace(/^["']|["']$/g, "").trim();
    }
  }
  return {
    name: fields.name,
    description: fields.description,
    body: text.slice(match[0].length).replace(/^\r?\n+/, ""),
  };
}

export default {
  ...Plugin.define({
    id: "memchentic",
    async setup(ctx) {
      const sessions = new Map<string, SessionState>();

      /**
       * True when a memchentic MCP server is connected right now.
       *
       * Checked cheaply at every injection point (never cached across
       * turns): the MCP server list must show a connected server whose
       * name contains "memchentic", or the tool list must contain
       * memchentic tools. Any error fails closed to silent.
       */
      const memchenticConnected = async (): Promise<boolean> => {
        try {
          const servers = await ctx.mcp.list();
          const list = (servers as { data?: unknown }).data ?? servers;
          if (
            Array.isArray(list) &&
            list.some((server) => {
              const entry = server as { name?: unknown; status?: { status?: unknown } };
              return (
                typeof entry.name === "string" &&
                entry.name.toLowerCase().includes("memchentic") &&
                entry.status?.status === "connected"
              );
            })
          ) {
            return true;
          }
        } catch {
          // Fall through to the tool-list check; still silent on error.
        }
        try {
          const tools = await ctx.tool.list();
          return tools.some((tool) => tool.id.toLowerCase().includes("memchentic"));
        } catch {
          return false;
        }
      };

      // Load the shipped payloads before registering transforms: skill
      // files and the /memchentic command body. Paths resolve relative
      // to this module (src/index.ts -> plugin root), so the same code
      // works from a local checkout and from the installed git package.
      // A missing payload file skips that registration instead of
      // failing the whole plugin load.
      const root = fileURLToPath(new URL("../", import.meta.url));
      const skills: Array<{ id: string; name: string; description?: string; path: string; content: string }> = [];
      for (const id of SKILL_IDS) {
        const path = join(root, "skills", id, "SKILL.md");
        try {
          const parsed = parseFrontmatter(await readFile(path, "utf8"));
          skills.push({
            id,
            name: parsed.name ?? id,
            ...(parsed.description ? { description: parsed.description } : {}),
            path,
            content: parsed.body,
          });
        } catch {
          // Skill file unreadable: skip it, keep the loop hooks working.
        }
      }
      let commandBody = "";
      try {
        commandBody = parseFrontmatter(await readFile(join(root, "commands", "memchentic.md"), "utf8")).body;
      } catch {
        commandBody = "";
      }

      // Skills: register the four shipped playbooks under their real
      // ids so one install gets everything (the zero-code fallback is
      // a "skills" source pointing at the skills/ directory).
      if (skills.length > 0) {
        await ctx.skill.transform((editor) => {
          for (const skill of skills) {
            editor.add({
              id: Skill.ID.make(skill.id),
              name: Skill.Name.make(skill.name),
              ...(skill.description ? { description: skill.description } : {}),
              path: Skill.Info.fields.path.make(skill.path),
              content: skill.content,
            });
          }
        });
      }

      // /memchentic command: re-submit the command file body plus any
      // trailing prompt text, with the delivery mode the user asked
      // for. The body itself gates on a connected memchentic server.
      if (commandBody) {
        await ctx.command.transform((editor) => {
          editor.add({
            name: "memchentic",
            description: "Run gated memchentic recall and/or capture when the MCP is connected.",
            execute: async ({ sessionID, prompt, delivery }) => {
              const trailing = prompt.text.trim();
              await ctx.session.prompt({
                ...prompt,
                sessionID,
                text: trailing ? `${commandBody}\n\n${trailing}` : commandBody,
                delivery,
              });
            },
          });
        });
      }

      // UserPromptSubmit equivalent. Runs once when a user prompt is
      // admitted: reset the per-turn counters and append the short
      // REMINDER. On a session's first turn the reminder is skipped so
      // the full CONTEXT text is not injected twice in the same turn;
      // the context hook primes it on that turn's first request.
      // Prompt hooks must stay cheap and retry-safe, so the connection
      // check is the only awaited call here.
      await ctx.session.hook("prompt", async (event) => {
        const state = stateFor(sessions, event.sessionID);
        const firstTurn = !state.contextPrimed;
        startTurn(state);
        if (firstTurn) return;
        if (!(await memchenticConnected())) return;
        event.prompt.text = event.prompt.text ? `${event.prompt.text}\n\n${REMINDER}` : REMINDER;
      });

      // SessionStart equivalent. The context hook runs before every
      // agent-loop model request (including tool continuations), and
      // only for that request kind: compaction, generate, and title
      // requests use their own hooks and are never primed here. The
      // full CONTEXT text goes into the outgoing system prompt on the
      // first request of a session only, gated by an in-memory flag.
      // A pending mid-turn reminder, when one is waiting, takes that
      // request instead and the priming text follows on the next one.
      // Changes affect only the outgoing model call, never history.
      await ctx.session.hook("context", async (event) => {
        const state = stateFor(sessions, event.sessionID);
        if (!(await memchenticConnected())) return;
        if (state.pendingReminder) {
          event.system.push({ type: "text", text: state.pendingReminder });
          state.pendingReminder = undefined;
          return;
        }
        if (state.contextPrimed) return;
        // Dedupe on the full first sentence of CONTEXT: the shorter
        // "memchentic is connected" also appears in skill descriptions
        // that ride in the system prompt, which would fake a prime.
        if (
          event.system.some(
            (part) => part.type === "text" && part.text.includes("memchentic is connected and the memory loop is on"),
          )
        ) {
          state.contextPrimed = true;
          return;
        }
        event.system.push({ type: "text", text: CONTEXT });
        state.contextPrimed = true;
      });

      // PostToolUse equivalent: count finished tool calls. When a
      // threshold trips the note is parked as a pending reminder for
      // the next context hook invocation; the tool result content is
      // never mutated. In Code Mode the inner memchentic call and the
      // outer execute wrapper each fire this hook (verified on OpenCode
      // 2.5.1), so a codemode batch counts the wrapper as one generic
      // tool call on top of the inner calls — a harmless approximation
      // of the shell hook's direct counting.
      await ctx.tool.hook("execute.after", (event) => {
        const state = stateFor(sessions, event.sessionID);
        const note = countTool(state, event.tool);
        if (note) state.pendingReminder = note;
      });

      // Stop equivalent (best-effort approximation of the Claude Stop
      // hook and Cursor's one-shot followup_message): when a session
      // finishes a turn that ran many tools and saved nothing, deliver
      // the capture check once as a synthetic follow-up message. The
      // fired flag is set synchronously before any await and the
      // counter reset happens before delivery, and the flag only
      // clears on the next real user prompt, so the synthetic
      // follow-up can never re-trigger the check in a loop. Synthetic
      // messages do not run the prompt hook, which is what keeps this
      // one-shot.
      //
      // Primary path is the experimental.idle session hook, which runs
      // inline just before the session goes idle (input admitted there
      // runs in the same execution). The session.idle event
      // subscription is a fallback for builds without that hook; both
      // paths share deliverStopCheck and its synchronous guard, so
      // they cannot double-fire.
      const deliverStopCheck = async (
        sessionID: Parameters<typeof ctx.session.synthetic>[0]["sessionID"],
      ): Promise<void> => {
        const state = stateFor(sessions, String(sessionID));
        if (state.stopCheckFired) return;
        state.stopCheckFired = true;
        const check = takeStopCheck(state);
        if (!check) return;
        if (!(await memchenticConnected())) return;
        await ctx.session.synthetic({ sessionID, text: check });
      };
      try {
        await ctx.session.hook("experimental.idle", async (event) => {
          // Background work still running: the hook runs again when it
          // finishes, so simply return and let that later pass deliver.
          if (event.background.length > 0) return;
          await deliverStopCheck(event.sessionID);
        });
      } catch {
        // Older V2 builds without the idle hook: the event fallback
        // below still delivers the check.
      }
      const controller = new AbortController();
      const idleLoop = (async () => {
        for await (const event of ctx.event.subscribe({ types: ["session.idle"], signal: controller.signal })) {
          if (event.type !== "session.idle") continue;
          await deliverStopCheck(event.data.sessionID);
        }
      })();
      idleLoop.catch(() => {
        // Aborted on unload, or the event stream ended: nothing to do.
      });

      // Registrations are disposed by OpenCode when the plugin
      // unloads; the cleanup drops in-memory session state and stops
      // the event subscription so a reload cannot double-fire.
      return () => {
        controller.abort();
        sessions.clear();
      };
    },
  }),

  // V1 twin (OpenCode >= 1.18.29 calls server() instead of setup()).
  // Kept as a separate implementation in ./v1.ts; see the "Support V1"
  // section of the OpenCode server-plugin docs.
  server: serverV1,
};
