import type { ReactNode } from "react";
import { CHART_COLORS, PALETTE } from "./colors";

// The brand's icons: a small white tile holding a glyph for what something is, with a
// round seal on its corner for the state it is in. Glyphs are drawn from the results'
// own marks (conversion bars, income bars, the dashed bar of a year still to come) on a
// 24 unit grid; seals on a 20 unit grid.

export type IconGlyph = "agent" | "inputs" | "optimizer" | "scenario" | "search";
export type IconSeal = "best" | "done" | "draft" | "lock";

const STROKE = {
  fill: "none",
  stroke: PALETTE.inkSoft,
  strokeWidth: 1.5,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

const WHITE = "#ffffff";

// Four bars across the grid, as in the logo.
const BAR_X = [2, 7.33, 12.67, 18];

const GLYPHS: Record<IconGlyph, ReactNode> = {
  // Your AI agent: the dotted frame it works in and its pointer, as computer use is drawn.
  agent: (
    <>
      <rect
        x="2.25"
        y="3.25"
        width="16"
        height="12.5"
        rx="2.6"
        {...STROKE}
        strokeLinecap="butt"
        strokeDasharray="2 2"
      />
      <path
        d="M13.2 10.6v9.9l2.7-2.6 1.9 4.1 1.9-.9-1.9-4.1 3.8-.2z"
        fill={PALETTE.pine}
        stroke={WHITE}
        strokeWidth="1"
        strokeLinejoin="round"
      />
    </>
  ),
  // The scenario's facts, one line each: set, changed, not yet given.
  inputs: (
    <>
      <circle cx="4.75" cy="7" r="1.25" fill={PALETTE.inkSoft} />
      <path d="M8.5 7H20" {...STROKE} />
      <circle cx="4.75" cy="12" r="1.25" fill={PALETTE.pineMid} />
      <path d="M8.5 12H16" {...STROKE} stroke={PALETTE.pineMid} />
      <circle cx="4.75" cy="17" r="1.25" fill={CHART_COLORS.income} />
      <path d="M8.5 17H20" {...STROKE} stroke={CHART_COLORS.income} />
    </>
  ),
  // Income bars topped up with conversions to one bracket line.
  optimizer: (
    <>
      <path d="M2 3.5h20" {...STROKE} strokeLinecap="butt" strokeDasharray="2 2" />
      {[8, 5, 3.5, 6.5].map((income, i) => (
        <g key={i}>
          <rect
            x={BAR_X[i]}
            y="6.5"
            width="4"
            height={12.5 - income}
            rx="1.2"
            fill={PALETTE.pineMid}
          />
          <rect
            x={BAR_X[i]}
            y={20 - income}
            width="4"
            height={income}
            rx="1.2"
            fill={CHART_COLORS.income}
          />
        </g>
      ))}
    </>
  ),
  // The logo's rising bars: a plan, with a year still to come.
  scenario: (
    <>
      <rect x="2" y="13" width="4" height="7" rx="1.2" fill={PALETTE.pineMid} />
      <rect x="7.33" y="9" width="4" height="11" rx="1.2" fill={PALETTE.sage} />
      <rect x="12.67" y="5" width="4" height="15" rx="1.2" fill="#b9c9bd" />
      <rect
        x="18.75"
        y="2.75"
        width="2.5"
        height="16.5"
        rx="1"
        fill="none"
        stroke={PALETTE.sage}
        strokeWidth="1.4"
        strokeDasharray="2.6 2"
      />
    </>
  ),
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6" {...STROKE} />
      <path d="M15 15l5 5" {...STROKE} />
    </>
  ),
};

const SEALS: Record<IconSeal, ReactNode> = {
  // The diamond the conversion slider puts at the most savings.
  best: (
    <>
      <circle cx="10" cy="10" r="10" fill={PALETTE.pineDeep} />
      <path d="M10 5l5 5-5 5-5-5z" fill="#b9c9bd" />
    </>
  ),
  done: (
    <>
      <circle cx="10" cy="10" r="10" fill={PALETTE.pineMid} />
      <path d="M6 10.4l2.7 2.7 5.3-5.6" {...STROKE} stroke={WHITE} strokeWidth="1.8" />
    </>
  ),
  // Not there yet: the dashed outline of the logo's fourth bar.
  draft: (
    <>
      <circle cx="10" cy="10" r="10" fill={WHITE} />
      <circle
        cx="10"
        cy="10"
        r="8.6"
        fill="none"
        stroke={PALETTE.sage}
        strokeWidth="1.6"
        strokeDasharray="3.2 2.2"
      />
    </>
  ),
  lock: (
    <>
      <circle cx="10" cy="10" r="9.5" fill={WHITE} stroke={PALETTE.stone} />
      <rect x="6.2" y="9.4" width="7.6" height="5.4" rx="1.4" fill={PALETTE.inkSoft} />
      <path d="M7.8 9.4V8a2.2 2.2 0 0 1 4.4 0v1.4" {...STROKE} />
    </>
  ),
};

interface IconTileProps {
  glyph: IconGlyph;
  seal?: IconSeal;
  /** Tile width and height in pixels; the glyph and seal scale with it. */
  size?: number;
  /** Name for screen readers. Leave it out when the words beside the tile say the same. */
  label?: string;
}

/** A glyph for what something is, in a white tile, with an optional seal for its state. */
export function IconTile({ glyph, seal, size = 44, label }: IconTileProps) {
  const scale = size / 44;
  const sealSize = Math.max(20 * scale, 12);
  const named = label ? { role: "img", "aria-label": label } : { "aria-hidden": true };
  return (
    <span
      {...named}
      data-ui="icon-tile"
      className="relative inline-flex shrink-0"
      style={{ width: size, height: size }}
    >
      <span
        className="border-border flex h-full w-full items-center justify-center border bg-white shadow-[0_8px_16px_-12px_rgba(27,67,50,0.4)]"
        style={{ borderRadius: 13 * scale }}
      >
        <svg width={26 * scale} height={26 * scale} viewBox="0 0 24 24" className="block">
          {GLYPHS[glyph]}
        </svg>
      </span>
      {seal && (
        <svg
          data-ui="icon-seal"
          width={sealSize}
          height={sealSize}
          viewBox="0 0 20 20"
          className="absolute block rounded-full shadow-[0_0_0_2px_#fff]"
          style={{ right: -6 * scale, bottom: -6 * scale }}
        >
          {SEALS[seal]}
        </svg>
      )}
    </span>
  );
}
