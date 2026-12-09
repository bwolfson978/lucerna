import posthog from "posthog-js";
import { Markdown } from "./Markdown";

export function AssistantIntro({
  hasDraft,
  empty,
  onStart,
  onFillIn,
}: {
  hasDraft: boolean;
  empty: boolean;
  onStart: (text: string) => void;
  /** Open the scenario to type the numbers in directly. */
  onFillIn: () => void;
}) {
  const starters = hasDraft
    ? ["Run my scenario", "Explain what I've entered so far"]
    : ["How do Roth conversions work?"];
  return (
    <div className="flex flex-col gap-default">
      <div className="flex max-w-[680px] flex-col gap-3 text-[16px] leading-relaxed text-ink-soft">
        <Markdown
          text={
            hasDraft
              ? "I can see the scenario you've started. Tell me what's different, or ask me to run it."
              : "Let's map out your situation. Tell me the month and year you were born, whether you file single or jointly, your income this year, your traditional IRA or 401(k) balance, and when you plan to start drawing on it. A sentence or two is plenty. See the starter prompt below."
          }
        />
        {!hasDraft && (
          <p className="text-[15px] text-text-tertiary">
            Prefer to type the numbers in yourself?{" "}
            <button
              type="button"
              onClick={onFillIn}
              className="font-semibold text-pine underline decoration-border underline-offset-4 transition-colors duration-200 hover:decoration-pine"
            >
              Fill in your scenario
            </button>
          </p>
        )}
      </div>
      {empty && (
        <div className="flex flex-wrap gap-2">
          {starters.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => {
                posthog.capture("starter_tapped", { starter: s });
                onStart(s);
              }}
              className="min-h-[40px] rounded-full border border-border bg-white px-4 py-2 text-left text-[14.5px] font-medium text-text-primary transition-colors duration-200 hover:border-pine-mid hover:text-pine"
            >
              {s}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
