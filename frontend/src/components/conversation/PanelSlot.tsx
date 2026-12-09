"use client";

import { useEffect, useRef } from "react";
import { useMethodologyOptional } from "@/components/methodology/MethodologyContext";
import { ScenarioPanel, type ScenarioPanelProps } from "./ScenarioPanel";

/**
 * The desktop panel. The methodology sidebar takes its place while open. Opening the
 * panel (the bar's Review, the strip's arrow) closes that sidebar and brings focus to
 * the panel; hiding it returns focus to the strip.
 */
export function PanelSlot({
  revealKey,
  open,
  animate,
  onShow,
  onHide,
  ...props
}: ScenarioPanelProps & {
  revealKey: number;
  open: boolean;
  animate: boolean;
  onShow: () => void;
  onHide: () => void;
}) {
  const methodology = useMethodologyOptional();
  const closeMethodology = methodology?.closeSidebar;
  const headingRef = useRef<HTMLHeadingElement>(null);
  const stripRef = useRef<HTMLButtonElement>(null);
  const hide = () => {
    onHide();
    requestAnimationFrame(() => stripRef.current?.focus());
  };

  useEffect(() => {
    if (revealKey === 0) return;
    closeMethodology?.();
    const frame = requestAnimationFrame(() => revealPanel(headingRef.current));
    return () => cancelAnimationFrame(frame);
  }, [revealKey, closeMethodology]);

  return (
    <ScenarioPanel
      ref={headingRef}
      stripRef={stripRef}
      open={open}
      animate={animate}
      onShow={onShow}
      onHide={hide}
      hidden={methodology?.isOpen}
      {...props}
    />
  );
}

/** Focus the panel's heading, with a brief ring so the eye finds the panel. */
function revealPanel(heading: HTMLHeadingElement | null) {
  if (!heading) return;
  heading.focus();
  heading
    .closest("aside")
    ?.animate?.(
      [
        { boxShadow: "inset 0 0 0 2px rgba(45,106,79,0.35)" },
        { boxShadow: "inset 0 0 0 2px rgba(45,106,79,0)" },
      ],
      { duration: 900, easing: "ease-out" }
    );
}
