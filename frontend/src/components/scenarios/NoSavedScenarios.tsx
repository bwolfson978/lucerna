import Link from "next/link";
import { IconTile, type IconGlyph, type IconSeal } from "@lucerna/ui";

// How a scenario reaches this page: described, optimized, kept.
const EMPTY_STEPS: { name: string; glyph: IconGlyph; seal: IconSeal }[] = [
  { name: "Describe", glyph: "inputs", seal: "draft" },
  { name: "Optimize", glyph: "optimizer", seal: "best" },
  { name: "Keep", glyph: "scenario", seal: "done" },
];

/** The My scenarios page before anything is saved: how a scenario gets here, and a way to start one. */
export function NoSavedScenarios() {
  return (
    <div className="flex flex-col items-center gap-4 rounded-md border border-border bg-white px-6 py-16 text-center shadow-[0_24px_60px_-34px_rgba(27,67,50,0.22)]">
      <ol aria-label="How a scenario gets here" className="flex items-start gap-2 sm:gap-4">
        {EMPTY_STEPS.map((step, i) => (
          <li key={step.name} className="flex items-start gap-2 sm:gap-4">
            {i > 0 && (
              <span
                aria-hidden="true"
                className="mt-7 w-5 border-t-[1.5px] border-dashed border-paper-stone sm:w-9"
              />
            )}
            <span className="flex flex-col items-center gap-3.5">
              <IconTile glyph={step.glyph} seal={step.seal} size={56} />
              <span className="eyebrow">{step.name}</span>
            </span>
          </li>
        ))}
      </ol>
      <div className="flex flex-col gap-1">
        <p className="text-[16px] font-semibold text-text-primary">No saved scenarios yet</p>
        <p className="max-w-[400px] text-body-sm text-text-secondary">
          Run the optimizer while you are signed in, or save one from Claude or ChatGPT, and it
          shows up here.
        </p>
      </div>
      <Link href="/calculator?new=1" className="btn-dark">
        Run your scenario
      </Link>
    </div>
  );
}
