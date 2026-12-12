// V1 (OpenCode >= 1.18.29) implementation of the memchentic plugin.
//
// V1 calls the default export's server() and uses the returned hooks
// object. This adapter is intentionally separate from the V2 setup() in
// ./index.ts: hook names and shapes are V1's own, and nothing here tries
// to translate V2 hooks mechanically. Only the pure counting core
// (./core.ts) and the injected texts (./text.ts) are shared, so the loop
// texts and thresholds cannot drift from hooks/session-start.sh without
// scripts/check_plugin.py failing.
//
// Types below are the minimal structural shapes this file uses, taken
// from @opencode-ai/plugin@1.19.6 (Hooks / PluginInput). They are spelled
// out locally instead of importing that package so this plugin package
// depends only on @opencode/plugin, per the published-package shape in
// the OpenCode build-plugins docs.
//
// Print-text-only, like every other host: no network calls, no
// memchentic calls. The agent reaches memchentic only through its MCP
// connection; this file only checks whether that connection exists and
// injects reminder text when it does.
import { countTool, startTurn, stateFor, takeStopCheck, type SessionState } from "./core.ts";
import { CONTEXT, REMINDER } from "./text.ts";

/** Minimal V1 plugin input (PluginInput in @opencode-ai/plugin). */
export interface V1PluginInput {
  client: {
    mcp: {
      status(): Promise<unknown>;
    };
    session: {
      prompt(input: {
        path: { id: string };
        body: { parts: Array<{ type: "text"; text: string }> };
      }): Promise<unknown>;
    };
  };
}

type V1TextPart = { type: string; text?: string; [key: string]: unknown };

/** Minimal V1 hooks object (Hooks in @opencode-ai/plugin). */
export interface V1Hooks {
  dispose?: () => Promise<void>;
  event?: (input: { event: { type: string; properties?: Record<string, unknown> } }) => Promise<void>;
  "chat.message"?: (
    input: { sessionID: string },
    output: { parts: V1TextPart[] },
  ) => Promise<void>;
  "tool.execute.after"?: (input: { tool: string; sessionID: string }) => Promise<void>;
  "experimental.chat.system.transform"?: (
    input: { sessionID?: string },
    output: { system: string[] },
  ) => Promise<void>;
}

/**
 * True when a memchentic MCP server is connected.
 *
 * Asks the host for current MCP status at each injection point and fails
 * closed: any error, missing entry, or non-connected status means stay
 * silent. The check is deliberately not cached, so a server connected or
 * disconnected mid-session is honoured on the next prompt or request.
 */
async function memchenticConnected(input: V1PluginInput): Promise<boolean> {
  try {
    const result: unknown = await input.client.mcp.status();
    const data =
      result !== null && typeof result === "object" && "data" in result
        ? (result as { data: unknown }).data
        : result;
    if (data === null || typeof data !== "object") return false;
    return Object.entries(data as Record<string, unknown>).some(([name, status]) => {
      if (!name.toLowerCase().includes("memchentic")) return false;
      const value =
        status !== null && typeof status === "object" && "status" in status
          ? String((status as { status: unknown }).status)
          : String(status);
      return value === "connected";
    });
  } catch {
    return false;
  }
}

/**
 * Build the V1 hooks object. Called by server() in ./index.ts.
 */
export async function server(input: V1PluginInput): Promise<V1Hooks> {
  const sessions = new Map<string, SessionState>();

  return {
    async dispose() {
      sessions.clear();
    },

    // Pending mid-turn reminders ride the outgoing system prompt. The
    // system transform runs for every model request kind in V1 —
    // including title generation — so it only delivers pending notes
    // here; the one-time full-loop priming lives in chat.message
    // below, which title requests do not consume.
    async "experimental.chat.system.transform"(_input, output) {
      const state = stateFor(sessions, _input.sessionID ?? "default");
      if (!state.pendingReminder) return;
      if (!(await memchenticConnected(input))) return;
      output.system.push(state.pendingReminder);
      state.pendingReminder = undefined;
    },

    // SessionStart + UserPromptSubmit equivalent: on the first user
    // message of a session the full CONTEXT text rides the prompt as a
    // text part (it then persists in history, so the agent sees the
    // loop from the first primary request on); on later turns the
    // short REMINDER rides instead, so the two never stack in one
    // turn. Per-turn counters reset here either way. Priming in
    // chat.message rather than the system transform is a V1-specific
    // approximation (verified on OpenCode 1.19.6): the system
    // transform also runs for title generation, which would otherwise
    // consume the one-time prime before the first primary request.
    async "chat.message"(chatInput, output) {
      const state = stateFor(sessions, chatInput.sessionID);
      const firstTurn = !state.contextPrimed;
      startTurn(state);
      if (!(await memchenticConnected(input))) return;
      // Append to the existing text part rather than pushing a new
      // one: saved parts must carry id/sessionID/messageID, which only
      // the host fills in (verified on OpenCode 1.19.6 — a bare pushed
      // part fails part validation and loses the prompt).
      const part = output.parts.find((candidate) => candidate.type === "text" && typeof candidate.text === "string");
      if (!part) return;
      if (firstTurn) {
        part.text = `${part.text}\n\n${CONTEXT}`;
        state.contextPrimed = true;
        return;
      }
      part.text = `${part.text}\n\n${REMINDER}`;
    },

    // PostToolUse equivalent: count, and park any note as a pending
    // reminder for the next system transform. The tool output itself is
    // never touched.
    async "tool.execute.after"(toolInput) {
      const state = stateFor(sessions, toolInput.sessionID);
      const note = countTool(state, toolInput.tool);
      if (note) state.pendingReminder = note;
    },

    // Stop equivalent (best-effort approximation): on session.idle, when
    // the finished turn ran many tools and saved nothing, send the
    // capture check as a new prompt. Counter state is taken (reset)
    // before sending and the per-turn fired flag is set first, so the
    // check delivers at most once per turn and cannot loop; the next
    // real user prompt clears the flag via chat.message.
    async event({ event }) {
      if (event.type !== "session.idle") return;
      const sessionID = event.properties?.sessionID;
      if (typeof sessionID !== "string") return;
      const state = stateFor(sessions, sessionID);
      if (state.stopCheckFired) return;
      state.stopCheckFired = true;
      const check = takeStopCheck(state);
      if (!check) return;
      if (!(await memchenticConnected(input))) return;
      await input.client.session.prompt({
        path: { id: sessionID },
        body: { parts: [{ type: "text", text: check }] },
      });
    },
  };
}
