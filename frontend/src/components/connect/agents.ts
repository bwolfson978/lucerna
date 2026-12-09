import { MCP_SERVER_URL, SITE_URL } from "@/lib/utils/constants";

/**
 * The AI agents the site shows by name. Logos are from Lobe Icons (MIT), vendored in
 * public/agents/ (see NOTICE.txt there). Show an agent only when its maker documents that it
 * can connect to a remote MCP server.
 */
export type AgentId = "claude" | "chatgpt" | "muse" | "grok" | "gemini";

export const AGENT_NAMES: Record<AgentId, string> = {
  claude: "Claude",
  chatgpt: "ChatGPT",
  muse: "Muse",
  grok: "Grok Bot",
  gemini: "Gemini",
};

/** The marks next to "Connect your agent": two everyone knows, two personal agents. */
export const HEADER_AGENTS: readonly AgentId[] = ["claude", "chatgpt", "muse", "grok"];

/** The marks on the "Another AI agent" row. */
export const OTHER_AGENTS: readonly AgentId[] = ["muse", "grok", "gemini"];

const SERVER_NAME = "Roth Conversions Optimizer";

/**
 * Opens Claude's own "Add custom connector" form with our name and URL filled in. The person
 * still presses Continue there. Claude does not document these parameters; checked 2026-12-09.
 */
export const CLAUDE_ADD_URL =
  "https://claude.ai/customize/connectors?modal=add-custom-connector" +
  `&connectorName=${encodeURIComponent(SERVER_NAME)}` +
  `&connectorUrl=${encodeURIComponent(MCP_SERVER_URL)}`;

/** What "Another AI agent" copies: the agent reads public/agents.md and connects itself. */
export const SETUP_PROMPT = `Set up ${SERVER_NAME} for me. Read ${SITE_URL}/agents.md and follow it.`;

/** ChatGPT has no link that fills anything in until the app is in its directory. */
export const CHATGPT_STEPS = [
  "In ChatGPT, open Settings, then Apps.",
  "Under Advanced settings, turn on Developer mode.",
  `Choose Create app, name it ${SERVER_NAME} and paste this URL:`,
] as const;
