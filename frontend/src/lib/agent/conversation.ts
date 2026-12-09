/**
 * Conversation state: what the thread shows, the API history the backend needs,
 * and the engine results the cards render.
 *
 * The API history is opaque to the browser. It is stored exactly as the backend
 * returned it (thinking blocks and all) and sent back with the next message.
 */

import type { ScenarioDraft } from "@/lib/scenario/draft";
import { hasDisplay } from "@/lib/results/viewData";
import type { ConversationEvent, ReplyRating, StoredResult, UiMessage, UiPart } from "./types";

export interface ConversationState {
  messages: UiMessage[];
  apiMessages: unknown[];
  results: Record<string, StoredResult>;
  streaming: boolean;
  /** What the assistant is doing right now, e.g. "Running the optimizer for 2026 to 2064". */
  status: string | null;
  /** Next text delta starts a new paragraph block (a tool or card came in between). */
  breakText: boolean;
}

export const INITIAL_CONVERSATION: ConversationState = {
  messages: [],
  apiMessages: [],
  results: {},
  streaming: false,
  status: null,
  breakText: false,
};

export type ConversationAction =
  /** A replayed demo turn has no history of its own to go back to, so it can't be edited. */
  | { type: "user"; id: string; text: string; draft?: ScenarioDraft; replay?: boolean }
  /**
   * The person edited one of their messages: it and everything after it are replaced
   * by the new text, and the API history goes back to what came before it.
   */
  | { type: "edit"; messageId: string; id: string; text: string; draft?: ScenarioDraft }
  | { type: "event"; event: ConversationEvent }
  /** The person rated a reply, changed the rating, or cleared it (null). */
  | { type: "rate"; messageId: string; rating: ReplyRating | null }
  | { type: "result_loaded"; id: string; result: StoredResult["result"] }
  | { type: "load"; state: ConversationState }
  | { type: "reset" };

function updateLastAssistant(
  messages: UiMessage[],
  update: (parts: UiPart[]) => UiPart[]
): UiMessage[] {
  const last = messages[messages.length - 1];
  if (!last || last.role !== "assistant") return messages;
  return [...messages.slice(0, -1), { ...last, parts: update(last.parts) }];
}

export function conversationReducer(
  state: ConversationState,
  action: ConversationAction
): ConversationState {
  switch (action.type) {
    case "user":
      return startTurn(state, state.messages, state.apiMessages, {
        ...action,
        apiIndex: action.replay ? undefined : state.apiMessages.length,
      });
    case "edit": {
      const index = state.messages.findIndex((m) => m.id === action.messageId);
      const apiIndex = state.messages[index]?.apiIndex;
      if (index < 0 || apiIndex === undefined || state.streaming) return state;
      return startTurn(
        state,
        state.messages.slice(0, index),
        state.apiMessages.slice(0, apiIndex),
        {
          id: action.id,
          text: action.text,
          apiIndex,
          draft: action.draft,
        }
      );
    }
    case "event":
      return applyEvent(state, action.event);
    case "rate":
      return {
        ...state,
        messages: state.messages.map((m) => {
          if (m.id !== action.messageId || m.role !== "assistant" || !m.traceId) return m;
          const { rating: _previous, ...rest } = m;
          return action.rating ? { ...rest, rating: action.rating } : rest;
        }),
      };
    case "result_loaded": {
      const existing = state.results[action.id];
      if (!existing) return state;
      return {
        ...state,
        results: { ...state.results, [action.id]: { ...existing, result: action.result } },
      };
    }
    case "load":
      return { ...action.state, streaming: false, status: null, breakText: false };
    case "reset":
      return INITIAL_CONVERSATION;
  }
}

function startTurn(
  state: ConversationState,
  messages: UiMessage[],
  apiMessages: unknown[],
  turn: { id: string; text: string; apiIndex?: number; draft?: ScenarioDraft }
): ConversationState {
  const user: UiMessage = {
    id: `${turn.id}-u`,
    role: "user",
    parts: [{ kind: "text", text: turn.text }],
    ...(turn.apiIndex !== undefined ? { apiIndex: turn.apiIndex } : {}),
    ...(turn.draft ? { draft: turn.draft } : {}),
  };
  return {
    ...state,
    streaming: true,
    status: null,
    breakText: false,
    apiMessages,
    messages: [...messages, user, { id: `${turn.id}-a`, role: "assistant", parts: [] }],
  };
}

/** The message's text and where the conversation stood before it, if it can be edited. */
export function editPoint(
  state: ConversationState,
  messageId: string
): { apiMessages: unknown[]; draft?: ScenarioDraft } | null {
  const message = state.messages.find((m) => m.id === messageId);
  if (!message || message.role !== "user" || message.apiIndex === undefined) return null;
  return { apiMessages: state.apiMessages.slice(0, message.apiIndex), draft: message.draft };
}

function applyEvent(state: ConversationState, event: ConversationEvent): ConversationState {
  switch (event.type) {
    case "text_delta":
      return {
        ...state,
        status: null,
        breakText: false,
        messages: updateLastAssistant(state.messages, (parts) => {
          const last = parts[parts.length - 1];
          if (last?.kind === "text" && !state.breakText) {
            return [...parts.slice(0, -1), { kind: "text", text: last.text + event.text }];
          }
          return [...parts, { kind: "text", text: event.text }];
        }),
      };
    case "tool_start":
      return { ...state, status: event.status, breakText: true };
    case "status":
      return { ...state, status: event.text };
    case "draft":
      return state;
    case "result":
      return {
        ...state,
        results: {
          ...state.results,
          [event.result_id]: {
            label: event.label,
            input: event.result.input,
            result: event.result,
            ...(event.draft ? { draft: event.draft } : {}),
          },
        },
      };
    case "part":
      return {
        ...state,
        breakText: true,
        messages: updateLastAssistant(state.messages, (parts) => [...parts, event.part]),
      };
    case "error":
      return {
        ...state,
        breakText: true,
        messages: updateLastAssistant(state.messages, (parts) => [
          ...parts,
          { kind: "notice", code: event.code, message: event.message },
        ]),
      };
    case "done": {
      const last = state.messages[state.messages.length - 1];
      const traceId = event.trace_id;
      return {
        ...state,
        streaming: false,
        status: null,
        apiMessages: [...state.apiMessages, ...event.messages],
        messages:
          traceId && last?.role === "assistant"
            ? [...state.messages.slice(0, -1), { ...last, traceId }]
            : state.messages,
      };
    }
  }
}

/** Number of messages the user has sent in this conversation. */
/**
 * Split a text delta into word-sized chunks for the replay animation. Model
 * deltas often start with the space or newline before a word (" stops",
 * "\n- 2026"), so leading whitespace rides with the first word and joining
 * the chunks gives back the original text exactly.
 */
export function wordChunks(text: string): string[] {
  return text.match(/\s*\S+\s*/g) ?? [text];
}

export function userMessageCount(state: ConversationState): number {
  return state.messages.filter((m) => m.role === "user").length;
}

/** The latest scenario result in the conversation, if any. */
export function latestResultId(state: ConversationState): string | null {
  for (let i = state.messages.length - 1; i >= 0; i--) {
    const parts = state.messages[i].parts;
    for (let j = parts.length - 1; j >= 0; j--) {
      const part = parts[j];
      if (part.kind === "result_headline" || part.kind === "scenario_compare")
        return part.result_id;
      if (part.kind === "mcp_app") {
        const id = part.tool_result.structuredContent?.result_id;
        if (typeof id === "string") return id;
      }
    }
  }
  return null;
}

// --------------------------------------------------------------------------
// Session persistence
// --------------------------------------------------------------------------

export function loadConversation(key: string): ConversationState | null {
  try {
    const raw = sessionStorage.getItem(key);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ConversationState>;
    if (!Array.isArray(parsed.messages) || !Array.isArray(parsed.apiMessages)) return null;
    // A result stored before the server sent display data is recomputed, like one that
    // didn't fit in storage.
    const results = Object.fromEntries(
      Object.entries(parsed.results ?? {}).map(([id, r]) => [
        id,
        hasDisplay(r.result) ? r : { ...r, result: null },
      ])
    );
    return { ...INITIAL_CONVERSATION, ...parsed, results, streaming: false, status: null };
  } catch {
    return null;
  }
}

/**
 * Save the conversation for this tab. Full results can be large; when they don't
 * fit, they are dropped and recomputed from their inputs on demand.
 */
export function saveConversation(key: string, state: ConversationState): void {
  const { messages, apiMessages, results } = state;
  try {
    sessionStorage.setItem(key, JSON.stringify({ messages, apiMessages, results }));
    return;
  } catch {
    // Quota exceeded: retry without result payloads.
  }
  try {
    const slim = Object.fromEntries(
      Object.entries(results).map(([id, r]) => [id, { ...r, result: null }])
    );
    sessionStorage.setItem(key, JSON.stringify({ messages, apiMessages, results: slim }));
  } catch {
    // Storage unavailable (private mode). The conversation lives for this page view.
  }
}

export function clearConversation(key: string): void {
  try {
    sessionStorage.removeItem(key);
  } catch {
    // Ignore.
  }
}
