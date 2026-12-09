import type {
  AgentEvent,
  DoneEvent,
  ErrorEvent,
  McpToolResult,
  PartEvent,
  ResultEvent,
} from "@lucerna/ui";
import type { OptimizationResult, ScenarioInput } from "@/lib/types";
import type { ScenarioDraft } from "@/lib/scenario/draft";

/**
 * Server-sent events from POST /api/agent and the parts they carry, generated from the
 * backend's models (backend/app/agent/events.py).
 */
export type { AgentEvent, McpToolResult };

/** Something the assistant asked the UI to display. Numbers inside come from the engine. */
export type AgentPart =
  | PartEvent["part"]
  /** Parts saved by earlier versions, still in stored conversations. */
  | { kind: "result_headline"; result_id: string }
  | { kind: "bracket_fill"; result_id: string }
  | { kind: "balance_comparison"; result_id: string }
  | { kind: "scenario_compare"; result_id: string; base_result_id: string; label: string };

/** Why the assistant stopped: the server's codes, and "network" when it couldn't be reached. */
export type AgentErrorCode = ErrorEvent["code"] | "network";

/**
 * What the conversation takes in: the server's events, plus what the page adds itself. It
 * reports "network" when the server can't be reached, and adds results from a saved
 * scenario or a results link, which may have been stored before results carried display
 * data.
 */
export type ConversationEvent =
  | Exclude<AgentEvent, ResultEvent | ErrorEvent>
  | (Omit<ResultEvent, "result"> & { result: OptimizationResult })
  | (Omit<ErrorEvent, "code"> & { code: AgentErrorCode });

export type UiPart =
  | { kind: "text"; text: string }
  | AgentPart
  | { kind: "notice"; code: AgentErrorCode; message: string };

/** Why a reply got a thumbs down (backend/app/agent/feedback.py `Reason`). */
export type RatingReason =
  | "numbers_look_wrong"
  | "did_not_answer"
  | "hard_to_follow"
  | "ignored_something"
  | "something_else";

/** What the person thinks of one reply. */
export interface ReplyRating {
  value: "up" | "down";
  reason?: RatingReason;
  note?: string;
}

export interface UiMessage {
  id: string;
  role: "user" | "assistant";
  parts: UiPart[];
  /**
   * A user message only: how much of the API history came before it, so editing the
   * message can rerun the conversation from that point. Absent on replayed demo turns
   * and on conversations saved before editing existed, which can't be edited.
   */
  apiIndex?: number;
  /** A user message only: the scenario as it was when the message was sent. */
  draft?: ScenarioDraft;
  /**
   * An assistant message only: the id its rating is stored under. Absent on demo
   * replays, failed turns and conversations saved before ratings existed, which
   * show no thumbs.
   */
  traceId?: string;
  /** An assistant message only: the person's rating, if they gave one. */
  rating?: ReplyRating;
}

export interface StoredResult {
  label: string;
  input: ScenarioInput;
  /** Null after a reload when the full result didn't fit in session storage. */
  result: OptimizationResult | null;
  /** Scenario that produced a what-if result, so it can be applied. */
  draft?: ScenarioDraft;
}

export interface DemoConversation {
  persona: { name: string; age: number; occupation: string; situation: string };
  exchanges: { user: string; events: AgentEvent[] }[];
  messages: DoneEvent["messages"];
  draft: ScenarioDraft;
  source: "agent" | "scripted";
  cache_key: string;
}

/** Errors that end the assistant's help; the scenario stays editable and runnable. */
export const FALLBACK_CODES: ReadonlySet<AgentErrorCode> = new Set([
  "unavailable",
  "conversation_limit",
  "daily_limit",
  "too_long",
  "network",
]);
