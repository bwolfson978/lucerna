"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import posthog from "posthog-js";
import { IconTile } from "@lucerna/ui";
import { CopyField } from "@/components/common/CopyField";
import { MCP_SERVER_URL } from "@/lib/utils/constants";
import { cn } from "@/lib/utils";
import {
  AGENT_NAMES,
  CHATGPT_STEPS,
  CLAUDE_ADD_URL,
  OTHER_AGENTS,
  SETUP_PROMPT,
  type AgentId,
} from "./agents";

/** Agents' logos on white discs, overlapping, first on top. */
export function AgentLogos({
  agents,
  size = 22,
  className,
}: {
  agents: readonly AgentId[];
  size?: number;
  className?: string;
}) {
  return (
    <span className={cn("flex shrink-0 items-center", className)} aria-hidden="true">
      {agents.map((id, i) => (
        <span
          key={id}
          className="relative flex items-center justify-center rounded-full border border-border bg-white shadow-[0_0_0_2px_#fff]"
          style={{
            width: size,
            height: size,
            marginLeft: i === 0 ? 0 : -Math.round(size * 0.22),
            zIndex: agents.length - i,
          }}
        >
          {/* eslint-disable-next-line @next/next/no-img-element -- tiny static SVGs */}
          <img src={`/agents/${id}.svg`} alt="" width={size * 0.56} height={size * 0.56} />
        </span>
      ))}
    </span>
  );
}

type Surface = "header" | "menu" | "connect-page";
type Open = "chatgpt" | "other" | null;

function track(agent: string, surface: Surface) {
  posthog.capture("connect_agent_chosen", { agent, surface });
}

const ROW =
  "flex min-h-[60px] w-full items-center gap-3.5 rounded-[14px] border px-3 py-2.5 text-left transition-colors duration-200";
const ROW_IDLE = "border-border bg-white text-text-primary hover:border-pine-mid/40";

function RowText({ title, detail, dark }: { title: string; detail: string; dark?: boolean }) {
  return (
    <span className="flex min-w-0 flex-1 flex-col gap-0.5">
      <span className="text-[15px] font-semibold">{title}</span>
      <span
        className={cn("text-[13px] leading-snug", dark ? "text-pine-haze" : "text-text-tertiary")}
      >
        {detail}
      </span>
    </span>
  );
}

function Mark({ children }: { children: ReactNode }) {
  return <span className="flex w-[46px] shrink-0 justify-center">{children}</span>;
}

function ClaudeRow({ surface }: { surface: Surface }) {
  const [opened, setOpened] = useState(false);
  if (opened) {
    return (
      <div className="flex flex-col gap-2.5 rounded-[14px] border border-pine-haze bg-[#eef3ef] px-3 py-3">
        <div className="flex items-center gap-3.5">
          <Mark>
            <span className="relative">
              <AgentLogos agents={["claude"]} size={32} />
              <IconSealDone />
            </span>
          </Mark>
          <RowText
            title="Claude opened in a new tab"
            detail="Press Continue there, then ask about your conversions."
          />
        </div>
        <p className="text-[13px] text-text-tertiary">
          Didn&apos;t open, or using the app? Add a custom connector with this URL:
        </p>
        <CopyField value={MCP_SERVER_URL} label="server URL" />
      </div>
    );
  }
  return (
    <a
      href={CLAUDE_ADD_URL}
      target="_blank"
      rel="noopener noreferrer"
      onClick={() => {
        setOpened(true);
        track("claude", surface);
      }}
      className={cn(ROW, "border-pine-deep bg-pine-deep text-[#f5f2ea] hover:bg-pine")}
    >
      <Mark>
        <AgentLogos agents={["claude"]} size={32} />
      </Mark>
      <RowText title="Add to Claude" detail="Opens Claude with everything filled in" dark />
      <ArrowOut className="text-pine-haze" />
    </a>
  );
}

function ChatGptRow({ open, onToggle }: { open: boolean; onToggle: () => void }) {
  return (
    <div className={cn("rounded-[14px] border", open ? "border-border" : "border-transparent")}>
      <button
        type="button"
        aria-expanded={open}
        onClick={onToggle}
        className={cn(ROW, open ? "border-transparent bg-white" : ROW_IDLE)}
      >
        <Mark>
          <AgentLogos agents={["chatgpt"]} size={32} />
        </Mark>
        <RowText title="Add to ChatGPT" detail="About two minutes in ChatGPT settings" />
        <Chevron up={open} />
      </button>
      {open && (
        <div className="flex flex-col gap-3 px-4 pb-4 pt-1">
          <ol className="flex flex-col gap-2.5">
            {CHATGPT_STEPS.map((step, i) => (
              <Step key={step} n={i + 1}>
                {step}
              </Step>
            ))}
          </ol>
          <CopyField value={MCP_SERVER_URL} label="server URL" />
          <ol start={4}>
            <Step n={4}>Create, then start a new chat and ask away.</Step>
          </ol>
          <p className="border-t border-dashed border-paper-stone pt-2.5 text-[12.5px] leading-snug text-text-tertiary">
            Needs a paid ChatGPT plan for now. Once the app is in ChatGPT&apos;s directory, this
            becomes one click.
          </p>
        </div>
      )}
    </div>
  );
}

function OtherRow({ open, onOpen }: { open: boolean; onOpen: () => void }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  const copy = async () => {
    onOpen();
    try {
      await navigator.clipboard.writeText(SETUP_PROMPT);
      setCopied(true);
    } catch {
      // Clipboard blocked: the prompt shows below, selectable.
    }
  };

  const names = OTHER_AGENTS.map((id) => AGENT_NAMES[id]).join(", ");
  return (
    <div className={cn("rounded-[14px] border", open ? "border-border" : "border-transparent")}>
      <button
        type="button"
        onClick={copy}
        aria-label={copied ? "Copied setup prompt" : "Copy setup prompt for another AI agent"}
        className={cn(ROW, open ? "border-transparent bg-white" : ROW_IDLE)}
      >
        <Mark>
          <AgentLogos agents={OTHER_AGENTS} size={18} />
        </Mark>
        <RowText title="Another AI agent" detail={`${names} and others: copy a setup prompt`} />
        {open ? (
          <span className="flex min-h-[32px] items-center gap-1.5 rounded-full border border-pine-haze bg-[#eef3ef] px-3 text-[13px] font-semibold text-pine">
            {copied ? "Copied" : "Copy"}
          </span>
        ) : (
          <CopyIcon className="text-text-tertiary" />
        )}
      </button>
      {open && (
        <div className="flex flex-col gap-2.5 px-4 pb-4 pt-1">
          <p className="select-all rounded-[10px] border border-border bg-paper px-3 py-2.5 font-mono text-[12.5px] leading-relaxed text-text-primary">
            {SETUP_PROMPT}
          </p>
          <p className="text-[12.5px] leading-snug text-text-tertiary">
            Paste it into your AI agent. If it can add tools itself, it connects. If not, it walks
            you through the one step that is left.
          </p>
        </div>
      )}
    </div>
  );
}

interface ConnectAgentChooserProps {
  /** Where it is shown, for analytics. */
  surface: Surface;
  /** Hide the tile and title, when the page around it already says "connect your agent". */
  bare?: boolean;
  /** Show the "How it works" link to /connect (not on /connect itself). */
  howItWorks?: boolean;
  /** Start with a row open (Storybook, screenshots). */
  defaultOpen?: Open;
  className?: string;
}

/**
 * The three ways to bring the optimizer into an AI agent: Claude's own form filled in, the
 * steps for ChatGPT, and a prompt any other agent can follow.
 */
export function ConnectAgentChooser({
  surface,
  bare = false,
  howItWorks = true,
  defaultOpen = null,
  className,
}: ConnectAgentChooserProps) {
  const [open, setOpen] = useState<Open>(defaultOpen);
  const toggle = (row: Exclude<Open, null>) => {
    if (open !== row) track(row, surface);
    setOpen(open === row ? null : row);
  };
  return (
    <div data-ui="connect-agent" className={cn("flex flex-col gap-2.5", className)}>
      {!bare && (
        <div className="mb-1 flex items-center gap-3.5">
          <IconTile glyph="agent" seal="draft" size={44} />
          <div className="flex flex-col gap-0.5">
            <span className="text-[17px] font-semibold text-text-primary">Connect your agent</span>
            <span className="text-[13px] text-text-tertiary">
              Use the optimizer inside the AI you already talk to.
            </span>
          </div>
        </div>
      )}
      <ClaudeRow surface={surface} />
      <ChatGptRow open={open === "chatgpt"} onToggle={() => toggle("chatgpt")} />
      <OtherRow open={open === "other"} onOpen={() => open !== "other" && toggle("other")} />
      <div className="mt-1 flex items-center justify-between gap-3 border-t border-border pt-3">
        <span className="text-[13px] text-text-tertiary">Free, and no account needed.</span>
        {howItWorks && (
          <Link href="/connect" className="text-[13px] font-semibold text-pine hover:text-pine-mid">
            How it works
          </Link>
        )}
      </div>
    </div>
  );
}

function Step({ n, children }: { n: number; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2.5 text-[13.5px] leading-snug text-text-secondary">
      <span className="flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-full bg-pine font-mono text-[11px] text-white">
        {String(n).padStart(2, "0")}
      </span>
      <span className="pt-0.5">{children}</span>
    </li>
  );
}

function IconSealDone() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 20 20"
      aria-hidden="true"
      className="absolute -bottom-1 -right-1 rounded-full shadow-[0_0_0_2px_#eef3ef]"
    >
      <circle cx="10" cy="10" r="10" fill="#2d6a4f" />
      <path
        d="M6 10.4l2.7 2.7 5.3-5.6"
        fill="none"
        stroke="#fff"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

const ICON = {
  width: 16,
  height: 16,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const;

function ArrowOut({ className }: { className?: string }) {
  return (
    <svg {...ICON} className={cn("shrink-0", className)}>
      <path d="M7 17L17 7M9 7h8v8" />
    </svg>
  );
}

export function Chevron({ up, className }: { up?: boolean; className?: string }) {
  return (
    <svg {...ICON} className={cn("shrink-0 text-text-tertiary", className)}>
      <path d={up ? "M6 15l6-6 6 6" : "M6 9l6 6 6-6"} />
    </svg>
  );
}

function CopyIcon({ className }: { className?: string }) {
  return (
    <svg {...ICON} strokeWidth={1.8} className={cn("shrink-0", className)}>
      <rect x="8" y="8" width="12" height="12" rx="2.5" />
      <path d="M16 8V6.5A2.5 2.5 0 0 0 13.5 4h-7A2.5 2.5 0 0 0 4 6.5v7A2.5 2.5 0 0 0 6.5 16H8" />
    </svg>
  );
}
