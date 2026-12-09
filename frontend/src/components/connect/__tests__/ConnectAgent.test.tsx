import { fireEvent, render, screen } from "@testing-library/react";
import posthog from "posthog-js";
import { ConnectAgentChooser } from "../ConnectAgent";
import { CLAUDE_ADD_URL, SETUP_PROMPT } from "../agents";
import { MCP_SERVER_URL, SITE_URL } from "@/lib/utils/constants";

vi.mock("posthog-js", () => ({ default: { capture: vi.fn() } }));

describe("ConnectAgentChooser", () => {
  beforeEach(() => vi.mocked(posthog.capture).mockClear());

  it("opens Claude's own add-connector form with the name and URL filled in", () => {
    const url = new URL(CLAUDE_ADD_URL);
    expect(url.origin + url.pathname).toBe("https://claude.ai/customize/connectors");
    expect(url.searchParams.get("modal")).toBe("add-custom-connector");
    expect(url.searchParams.get("connectorName")).toBe("Roth Conversions Optimizer");
    expect(url.searchParams.get("connectorUrl")).toBe(MCP_SERVER_URL);
  });

  it("links to Claude in a new tab, then says what to press there and offers the URL", () => {
    render(<ConnectAgentChooser surface="header" />);
    const link = screen.getByRole("link", { name: /Add to Claude/ });
    expect(link).toHaveAttribute("href", CLAUDE_ADD_URL);
    expect(link).toHaveAttribute("target", "_blank");

    fireEvent.click(link);

    expect(screen.getByText("Claude opened in a new tab")).toBeInTheDocument();
    expect(screen.getByText(MCP_SERVER_URL)).toBeInTheDocument();
    expect(posthog.capture).toHaveBeenCalledWith("connect_agent_chosen", {
      agent: "claude",
      surface: "header",
    });
  });

  it("shows the ChatGPT steps with the server URL, and hides them again", () => {
    render(<ConnectAgentChooser surface="menu" />);
    const row = screen.getByRole("button", { name: /Add to ChatGPT/ });

    fireEvent.click(row);
    expect(row).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText(/turn on Developer mode/)).toBeInTheDocument();
    expect(screen.getByText(MCP_SERVER_URL)).toBeInTheDocument();
    expect(posthog.capture).toHaveBeenCalledWith("connect_agent_chosen", {
      agent: "chatgpt",
      surface: "menu",
    });

    fireEvent.click(row);
    expect(row).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText(/turn on Developer mode/)).not.toBeInTheDocument();
    expect(posthog.capture).toHaveBeenCalledTimes(1);
  });

  it("copies a setup prompt that points another agent at the guide", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<ConnectAgentChooser surface="connect-page" />);

    fireEvent.click(screen.getByRole("button", { name: "Copy setup prompt for another AI agent" }));

    expect(writeText).toHaveBeenCalledWith(SETUP_PROMPT);
    expect(SETUP_PROMPT).toContain(`${SITE_URL}/agents.md`);
    expect(await screen.findByRole("button", { name: "Copied setup prompt" })).toBeInTheDocument();
    expect(screen.getByText(SETUP_PROMPT)).toBeInTheDocument();
  });

  it("keeps the prompt on screen when the clipboard is blocked", async () => {
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockRejectedValue(new Error()) } });
    render(<ConnectAgentChooser surface="connect-page" />);

    fireEvent.click(screen.getByRole("button", { name: "Copy setup prompt for another AI agent" }));

    expect(await screen.findByText(SETUP_PROMPT)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy setup prompt/ })).toBeInTheDocument();
  });

  it("links to how it works, except where asked not to, and can drop its title", () => {
    const { rerender } = render(<ConnectAgentChooser surface="header" />);
    expect(screen.getByRole("link", { name: "How it works" })).toHaveAttribute("href", "/connect");
    expect(screen.getByText("Connect your agent")).toBeInTheDocument();

    rerender(<ConnectAgentChooser surface="connect-page" howItWorks={false} bare />);
    expect(screen.queryByRole("link", { name: "How it works" })).not.toBeInTheDocument();
    expect(screen.queryByText("Connect your agent")).not.toBeInTheDocument();
  });
});
