"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import situationResults from "../../../../shared/fixtures/landing-situations.json";
import { useInView, usePrefersReducedMotion } from "@/hooks/useInView";
import { cn } from "@/lib/utils";

type SituationId = keyof typeof situationResults;

interface Situation {
  id: SituationId;
  label: string;
  /** Opens the sentence that explains the chart: "<lead> converts $599K to Roth..." */
  lead: string;
  /** Age required withdrawals begin, the last milestone on the timeline. */
  rmdAge: number;
}

// Copy for the four illustrative households. Their numbers come from the engine
// (backend/scripts/generate_landing_situations.py writes the JSON imported above).
export const SITUATIONS: Situation[] = [
  {
    id: "early-retirement",
    label: "Early retirement",
    lead: "Retired at 55, this couple",
    rmdAge: 75,
  },
  {
    id: "before-social-security",
    label: "Before Social Security",
    lead: "Retired at 63, this couple",
    rmdAge: 73,
  },
  {
    id: "part-time",
    label: "Part-time work",
    lead: "Consulting part-time from 58, this couple",
    rmdAge: 75,
  },
  {
    id: "career-break",
    label: "Career break",
    lead: "On a two-year career break at 44, this saver",
    rmdAge: 75,
  },
];

// Taxable income scale shared by all four households, so bars compare across them.
const TAXABLE_MAX = 130_000;
// Auto-advance between situations until the visitor picks one.
const CYCLE_MS = 6500;
const COUNT_MS = 700;
const MOVE =
  "transition-all duration-[600ms] ease-[cubic-bezier(0.2,0.7,0.2,1)] motion-reduce:transition-none";
const CONVERSION_FILL = "bg-gradient-to-b from-pine-mid to-sage";
const INCOME_FILL = "bg-paper-stone";

function formatDollars(n: number): string {
  return `$${Math.round(n).toLocaleString("en-US")}`;
}

function formatShort(n: number): string {
  return n >= 1_000_000 ? `$${(n / 1_000_000).toFixed(2)}M` : `$${Math.round(n / 1000)}K`;
}

/** A small mark in the sentence that matches what it names in the chart. */
function Swatch({ className }: { className: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn("mr-1.5 inline-block h-[0.8em] align-[-0.05em]", className)}
    />
  );
}

/** The savings figure counts from the previous household's value to this one. */
function useCountUp(target: number, reduced: boolean): number {
  const [shown, setShown] = useState(target);
  const shownRef = useRef(target);
  useEffect(() => {
    const from = shownRef.current;
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      const t = reduced ? 1 : Math.min(1, (now - start) / COUNT_MS);
      const value = from + (target - from) * (1 - Math.pow(1 - t, 3));
      shownRef.current = value;
      setShown(value);
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, reduced]);
  return shown;
}

/**
 * Landing hero: pick a life situation and read, in one sentence whose colours are the
 * chart's legend, how much the optimizer converts and when; the chart stacks each
 * year's conversion on the household's other taxable income against the bracket
 * lines, and the payoff sits right under it.
 */
export function HeroWindowTimeline() {
  const [ref, inView] = useInView<HTMLDivElement>(0.3);
  const reduced = usePrefersReducedMotion();
  const [selected, setSelected] = useState<SituationId>("early-retirement");
  const [picked, setPicked] = useState(false);
  const [paused, setPaused] = useState(false);
  const situation = SITUATIONS.find((s) => s.id === selected) ?? SITUATIONS[0];
  const result = situationResults[situation.id];
  const shownSavings = useCountUp(result.estimated_lifetime_tax_savings, reduced);

  // Bars and the window grow in each time a household is shown.
  const [grownFor, setGrownFor] = useState<SituationId | null>(null);
  const grown = reduced || grownFor === situation.id;
  useEffect(() => {
    if (!inView || reduced) return;
    let raf = requestAnimationFrame(() => {
      raf = requestAnimationFrame(() => setGrownFor(situation.id));
    });
    return () => cancelAnimationFrame(raf);
  }, [inView, reduced, situation.id]);

  // Step through the situations on its own until the visitor picks one.
  useEffect(() => {
    if (!inView || reduced || picked || paused) return;
    const id = setInterval(() => {
      setSelected((current) => {
        const i = SITUATIONS.findIndex((s) => s.id === current);
        return SITUATIONS[(i + 1) % SITUATIONS.length].id;
      });
    }, CYCLE_MS);
    return () => clearInterval(id);
  }, [inView, reduced, picked, paused]);

  const startAge = result.start_age;
  const endAge = situation.rmdAge + 4;
  const span = endAge - startAge + 1;
  const pct = (age: number) => ((age - startAge) / span) * 100;
  const slot = 100 / span;
  const height = (v: number) => (grown ? `${(v / TAXABLE_MAX) * 100}%` : "0%");

  const converting = result.converted_by_year
    .map((amount, i) => ({ age: startAge + i, amount }))
    .filter((y) => y.amount > 0);
  const firstAge = converting[0].age;
  const lastAge = converting[converting.length - 1].age;
  // The axis names only the ages the sentence names; a last age right next to the
  // first would print on top of it.
  const ticks = [firstAge, ...(lastAge - firstAge >= 3 ? [lastAge] : [])];

  const gain = (result.after_tax_wealth_with / result.after_tax_wealth_without - 1) * 100;

  return (
    <div
      ref={ref}
      onPointerEnter={() => setPaused(true)}
      onPointerLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className="rounded-[20px] border border-border bg-white p-3.5 shadow-card sm:p-7"
    >
      <div
        role="group"
        aria-label="Life situation"
        className="flex flex-wrap justify-center gap-1.5 sm:gap-2"
      >
        {SITUATIONS.map((s) => {
          const on = s.id === situation.id;
          return (
            <button
              key={s.id}
              type="button"
              aria-pressed={on}
              onClick={() => {
                setPicked(true);
                setSelected(s.id);
              }}
              className={cn(
                "min-h-[44px] rounded-full border px-3.5 text-[13.5px] font-medium transition-colors duration-200 sm:px-[18px] sm:text-[14px]",
                on
                  ? "border-pine-deep bg-pine-deep text-[#f5f2ea]"
                  : "border-border bg-white text-text-secondary hover:border-pine-mid hover:text-pine"
              )}
            >
              {s.label}
            </button>
          );
        })}
      </div>

      <div className="mt-4 flex flex-col gap-4 sm:mt-6 lg:flex-row lg:gap-10">
        <div className="contents lg:flex lg:w-[400px] lg:flex-none lg:flex-col lg:gap-6">
          <p
            aria-live="polite"
            className="order-1 font-serif text-[17px] leading-[1.45] text-text-primary sm:text-[21px] lg:text-[23px]"
          >
            {situation.lead} converts{" "}
            <strong className="whitespace-nowrap font-bold text-pine">
              <Swatch className={cn("w-[7px] rounded-t-[2px]", CONVERSION_FILL)} />
              {formatShort(result.total_converted)} to Roth
            </strong>{" "}
            from {firstAge} to {lastAge}, filling low tax brackets above their{" "}
            <strong className="whitespace-nowrap font-bold text-text-secondary">
              <Swatch className={cn("w-[7px] rounded-t-[2px]", INCOME_FILL)} />
              other income
            </strong>
            , before{" "}
            <strong className="whitespace-nowrap font-bold text-[#c2410c]">
              <Swatch className="w-[2px] bg-ember" />
              required withdrawals
            </strong>{" "}
            begin at {situation.rmdAge}.
          </p>

          <div className="order-3 grid grid-cols-2 items-end gap-3 border-t border-border pt-3 [font-variant-numeric:lining-nums_tabular-nums] sm:gap-6 sm:pt-4">
            <div>
              <div className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-[#3d5a4c] sm:text-[11px]">
                Lifetime tax saved by converting
              </div>
              <div className="mt-1 font-serif text-[30px] font-bold leading-[1.05] tracking-[-0.02em] text-pine-mid sm:text-[40px]">
                {formatDollars(shownSavings)}
              </div>
            </div>
            <div className="text-right">
              <div className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-[#3d5a4c] sm:text-[11px]">
                After-tax wealth
              </div>
              <div className="mt-1.5 flex flex-wrap items-baseline justify-end gap-x-1.5 gap-y-0.5">
                <span className="font-serif text-[15px] text-text-secondary sm:text-[19px]">
                  <span className="sr-only">Without conversions </span>
                  {formatShort(result.after_tax_wealth_without)}
                </span>
                <span aria-hidden="true" className="text-pine-mid">
                  →
                </span>
                <span className="font-serif text-[19px] font-bold text-text-primary sm:text-[24px]">
                  <span className="sr-only">with conversions </span>
                  {formatShort(result.after_tax_wealth_with)}
                </span>
                <span className="rounded-full bg-pine-mid/[0.14] px-2 py-0.5 text-[12px] font-semibold text-pine sm:text-[13px]">
                  +{gain.toFixed(1)}%
                </span>
              </div>
            </div>
          </div>

          <div className="order-4 flex gap-2 sm:gap-2.5 lg:mt-auto">
            <Link
              href="/calculator"
              className="btn-pill flex-[1.35] whitespace-nowrap bg-pine px-2.5 text-[14px] text-[#f5f2ea] hover:bg-pine-deep sm:flex-none sm:px-6 sm:text-[15px]"
            >
              Try your own numbers
            </Link>
            <Link
              href="/demo"
              className="btn-pill flex-1 whitespace-nowrap border-pine-mid/30 bg-white px-2.5 text-[14px] text-pine hover:border-pine-mid sm:flex-none sm:px-6 sm:text-[15px]"
            >
              See an example
            </Link>
          </div>
        </div>

        <div
          role="img"
          aria-label={`${situation.label}: the optimizer converts between ages ${firstAge} and ${lastAge}, before required withdrawals begin at ${situation.rmdAge}.`}
          className="order-2 flex min-w-0 flex-1 flex-col justify-end"
        >
          <div
            aria-hidden="true"
            className="relative h-[140px] border-b border-paper-stone sm:h-[260px] lg:h-[300px]"
          >
            <div
              className={cn("absolute inset-y-0 origin-left rounded-t-lg bg-sage/[0.12]", MOVE)}
              style={{
                left: `${pct(firstAge)}%`,
                width: `max(${pct(lastAge + 1) - pct(firstAge)}%, 8px)`,
                transform: `scaleX(${grown ? 1 : 0})`,
              }}
            />
            {result.bracket_tops
              .filter((b) => b.top < TAXABLE_MAX)
              .map((b) => (
                <div
                  key={b.rate}
                  className={cn(
                    "absolute inset-x-0 border-t border-dashed border-pine-mid/40",
                    MOVE
                  )}
                  style={{ bottom: `${(b.top / TAXABLE_MAX) * 100}%` }}
                >
                  <span className="absolute -top-[15px] right-0 bg-white/85 px-1 font-mono text-[10.5px] text-pine-mid">
                    {b.rate}% bracket ends
                  </span>
                </div>
              ))}
            {result.taxable_by_year.slice(0, span).map((taxable, i) => {
              const conversion = Math.min(result.converted_by_year[i] ?? 0, taxable);
              const delay = grown && !reduced ? `${150 + i * 40}ms` : "0ms";
              return (
                <div
                  key={startAge + i}
                  className="absolute inset-y-0 flex flex-col-reverse"
                  style={{
                    left: `calc(${pct(startAge + i)}% + 1px)`,
                    width: `max(calc(${slot}% - 2px), 3px)`,
                  }}
                >
                  <div
                    className={cn(INCOME_FILL, "opacity-80", MOVE)}
                    style={{ height: height(taxable - conversion), transitionDelay: delay }}
                  />
                  <div
                    className={cn("rounded-t-[3px]", CONVERSION_FILL, MOVE)}
                    style={{ height: height(conversion), transitionDelay: delay }}
                  />
                </div>
              );
            })}
            <div
              className={cn("absolute inset-y-0 w-[2px] bg-ember", MOVE)}
              style={{ left: `${pct(situation.rmdAge)}%` }}
            />
          </div>
          <div aria-hidden="true" className="relative h-6">
            {[...ticks, situation.rmdAge].map((age) => (
              <span
                key={age}
                className={cn(
                  "absolute top-1.5 -translate-x-1/2 font-mono text-[11px]",
                  MOVE,
                  age === situation.rmdAge ? "text-[#c2410c]" : "text-text-tertiary"
                )}
                style={{ left: `calc(${pct(age)}% + ${slot / 2}%)` }}
              >
                {age}
              </span>
            ))}
          </div>
        </div>
      </div>

      <p className="mt-3 text-[11.5px] leading-snug text-text-tertiary sm:mt-4 sm:text-[12px] sm:leading-normal">
        Illustrative households, federal tax only, in today&apos;s dollars. Figures from the
        optimizer. Educational scenario modeling, not tax or financial advice.
      </p>
    </div>
  );
}
