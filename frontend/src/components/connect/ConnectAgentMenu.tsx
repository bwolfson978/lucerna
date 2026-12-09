"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { IconTile } from "@lucerna/ui";
import { cn } from "@/lib/utils";
import { AgentLogos, Chevron, ConnectAgentChooser } from "./ConnectAgent";
import { HEADER_AGENTS } from "./agents";

const LABEL = "Connect your agent";

/** Closes on a tap outside `ref` or on Escape, while `open`. */
function useDismiss(open: boolean, close: () => void, ref: React.RefObject<HTMLElement | null>) {
  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) close();
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, close, ref]);
}

/** The header's first item: agents' logos and "Connect your agent", opening the chooser. */
export function ConnectAgentMenu({
  active = false,
  defaultOpen = false,
}: {
  /** On /connect: shown in pine like the current page's link. */
  active?: boolean;
  /** Starts open (Storybook, screenshots). */
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const ref = useRef<HTMLDivElement>(null);
  useDismiss(open, () => setOpen(false), ref);

  return (
    <div ref={ref} className="relative shrink-0">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls="connect-agent-menu"
        className={cn(
          "inline-flex min-h-[40px] items-center gap-2 whitespace-nowrap rounded-full py-1 pl-1.5 pr-2.5 text-[15px] font-medium transition-colors duration-200 hover:text-text-primary",
          open && "bg-[#eef3ef]",
          active || open ? "text-pine" : "text-text-secondary"
        )}
      >
        <AgentLogos agents={HEADER_AGENTS} size={20} />
        {LABEL}
        <Chevron up={open} />
      </button>
      {open && (
        <div
          id="connect-agent-menu"
          className="absolute left-1/2 top-[calc(100%+12px)] z-50 w-[400px] -translate-x-1/2 rounded-[20px] border border-border bg-white p-5 shadow-elevated"
        >
          <ConnectAgentChooser surface="header" />
        </div>
      )}
    </div>
  );
}

/** The phone menu's first item: opens the chooser as a sheet from the bottom. */
export function ConnectAgentSheetButton({ defaultOpen = false }: { defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const ref = useRef<HTMLDivElement>(null);
  useDismiss(open, () => setOpen(false), ref);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-expanded={open}
        aria-controls="connect-agent-sheet"
        className="-mx-2 mb-1 flex items-center gap-3 rounded-[14px] border border-dashed border-paper-stone px-3 py-3 text-left transition-colors duration-200 hover:bg-paper-warm"
      >
        <IconTile glyph="agent" seal="draft" size={36} />
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-body font-semibold text-text-primary">{LABEL}</span>
          <span className="text-[13px] text-text-tertiary">Claude, ChatGPT or another AI</span>
        </span>
        <AgentLogos agents={HEADER_AGENTS} size={20} />
      </button>
      {open &&
        createPortal(
          <>
            <div className="fixed inset-0 z-[60] bg-ink/30" aria-hidden="true" />
            <div
              ref={ref}
              id="connect-agent-sheet"
              role="dialog"
              aria-modal="true"
              aria-label={LABEL}
              className="fixed inset-x-0 bottom-0 z-[61] max-h-[85vh] overflow-y-auto rounded-t-[24px] bg-white px-4 pb-7 pt-2.5"
            >
              <span
                className="mx-auto mb-3 block h-1 w-10 rounded-full bg-border"
                aria-hidden="true"
              />
              <ConnectAgentChooser surface="menu" />
            </div>
          </>,
          // On <body>, so the menu's own stacking and blur don't cover the sheet.
          document.body
        )}
    </>
  );
}
