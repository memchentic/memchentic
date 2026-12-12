// Shared per-session counting core for the OpenCode plugin (V1 and V2).
//
// This mirrors count_tool() / stop_check() / the prompt mode of
// hooks/session-start.sh exactly: same tool classification, same gaps,
// same thresholds, same note texts (from ./text.ts). It is pure in-memory
// state: no network, no storage, no memchentic calls. The V1 and V2 hook
// adapters in ./index.ts and ./v1.ts only translate host events into
// these calls; the counting rules live here once.
import {
  RECALL_EVERY,
  SAVE_EVERY,
  STOP_MIN_TOOLS,
  firstToolWithoutRecallNote,
  recallGapNote,
  saveGapNote,
  stopCheckText,
} from "./text.ts";

/** Per-session state, kept in memory only and dropped on plugin unload. */
export interface SessionState {
  /** Full CONTEXT text has been injected for this session. */
  contextPrimed: boolean;
  /** Per-turn counters, reset by the prompt hook at each new turn. */
  turnTools: number;
  turnSaves: number;
  turnRecalls: number;
  /** Tool calls since the last save (mirrors since_save in the shell hook). */
  sinceSave: number;
  /** Tool calls since the last recall (mirrors since_recall). */
  sinceRecall: number;
  /** A mid-turn note waiting for the next model request. */
  pendingReminder: string | undefined;
  /** The end-of-turn stop check already fired for the current turn. */
  stopCheckFired: boolean;
}

export function newSessionState(): SessionState {
  return {
    contextPrimed: false,
    turnTools: 0,
    turnSaves: 0,
    turnRecalls: 0,
    sinceSave: 0,
    sinceRecall: 0,
    pendingReminder: undefined,
    stopCheckFired: false,
  };
}

/** Get (creating on first use) the state for one session. */
export function stateFor(sessions: Map<string, SessionState>, sessionID: string): SessionState {
  const existing = sessions.get(sessionID);
  if (existing) return existing;
  const fresh = newSessionState();
  sessions.set(sessionID, fresh);
  return fresh;
}

/**
 * Reset the per-turn counters at the start of a new user turn.
 *
 * Mirrors the shell hook's prompt mode (new_turn): turn counters restart,
 * and any pending mid-turn note or stop-check firing from the previous
 * turn is dropped so it never leaks into the new turn.
 */
export function startTurn(state: SessionState): void {
  state.turnTools = 0;
  state.turnSaves = 0;
  state.turnRecalls = 0;
  state.pendingReminder = undefined;
  state.stopCheckFired = false;
}

const SAVE_TOOL = /(?:remember|guide_write|revise)$/;
const RECALL_TOOL = /(?:find|guide_find|about_path|open|since|by_tag|browse)$/;

/**
 * Count one finished tool call, mirroring count_tool() in the shell hook.
 *
 * Tool names match by suffix, like the shell patterns: names ending in
 * remember/guide_write/revise are saves; ending in
 * find/guide_find/about_path/open/since/by_tag/browse are recalls;
 * everything else increments both gaps. Hosts expose memchentic tools
 * natively (e.g. mcp_memchentic_remember, or tools.mcp_memchentic.* in
 * Code Mode whose inner calls arrive under the tool's own name), so no
 * host-specific loading mechanics are named here.
 *
 * Returns the note to deliver on the next model request, or undefined.
 * The caller stores it as a pending reminder; tool results are never
 * mutated.
 */
export function countTool(state: SessionState, tool: string): string | undefined {
  state.turnTools += 1;
  if (SAVE_TOOL.test(tool)) {
    state.turnSaves += 1;
    state.sinceSave = 0;
    state.sinceRecall = 0;
  } else if (RECALL_TOOL.test(tool)) {
    state.turnRecalls += 1;
    state.sinceRecall = 0;
    state.sinceSave += 1;
  } else {
    state.sinceSave += 1;
    state.sinceRecall += 1;
  }
  if (state.turnTools === 1 && state.turnRecalls === 0 && state.turnSaves === 0) {
    return firstToolWithoutRecallNote();
  }
  if (state.sinceSave > 0 && state.sinceSave % SAVE_EVERY === 0) {
    return saveGapNote(state.sinceSave);
  }
  if (state.sinceRecall > 0 && state.sinceRecall % RECALL_EVERY === 0) {
    return recallGapNote(state.sinceRecall);
  }
  return undefined;
}

/**
 * End-of-turn save check, mirroring stop_check() in the shell hook.
 *
 * Returns the check text when the turn ran at least STOP_MIN_TOOLS tool
 * calls and saved nothing, and resets the turn tool counter either way.
 * The caller delivers the text at most once per turn (guarded by
 * stopCheckFired) and must not let the delivery start a loop.
 */
export function takeStopCheck(state: SessionState): string | undefined {
  const check =
    state.turnTools >= STOP_MIN_TOOLS && state.turnSaves === 0
      ? stopCheckText(state.turnTools)
      : undefined;
  state.turnTools = 0;
  return check;
}
