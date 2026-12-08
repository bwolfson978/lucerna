"use client";

import { useState, useEffect, useCallback, useRef, FormEvent } from "react";
import type { ScenarioInput, FilingStatus, ConversionTaxSource } from "@/lib/types";
import { NumericField } from "@/components/common/NumericField";
import { CurrencyInput } from "@/components/common/CurrencyInput";
import { FormSelect } from "@/components/common/FormSelect";
import { BirthDateField } from "@/components/common/BirthDateField";
import { GlowButton } from "@/components/common/GlowButton";
import { ChevronIcon } from "@/components/common/icons";
import { Switch } from "@/components/ui/switch";
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from "@/components/ui/collapsible";
import { Label } from "@/components/ui/label";
import { IncomeTimelineEditor } from "@/components/calculator/IncomeTimelineEditor";
import { CURRENT_YEAR } from "@/lib/utils/constants";
import { FILING_STATUS_OPTIONS, STATE_OPTIONS } from "@/lib/utils/formOptions";
import { IncomeSourcesEditor } from "@/components/calculator/IncomeSourcesEditor";
import { IncomePreviewChart } from "@/components/calculator/IncomePreviewChart";
import { NEW_SCENARIO_DRAFT, SCENARIO_FIELDS, type FieldDescription } from "@lucerna/ui";
import {
  EMPTY_DRAFT,
  applyDraftPatch,
  buildScenarioInput,
  projectedTimeline,
  type DraftPatch,
  type ScenarioDraft,
} from "@/lib/scenario/draft";

interface InputFormProps {
  onSubmit: (input: ScenarioInput) => void;
  loading?: boolean;
  loadingLabel?: string;
  /** The submit button's label. */
  submitLabel?: string;
  /** Shared scenario draft. When omitted the form manages its own. */
  draft?: ScenarioDraft;
  onDraftChange?: (draft: ScenarioDraft) => void;
}

// Order must match the on-screen layout of fields. Used to find the first
// invalid field to scroll & focus when submit fails validation.
const FIELD_ORDER = [
  "birth",
  "filingStatus",
  "spouseBirth",
  "currentIncome",
  "traditionalBalance",
  "retirementAge",
  "customStateRate",
  "rothBalance",
  "retirementSpending",
  "currentIncomeEndAge",
  "incomeSources",
  "timeline",
  "yearsInRetirement",
  "householdSize",
  "monthlySlcspPremium",
] as const;

/** What a setting falls back to once it has been cleared: its value in a new draft. */
const DEFAULTS = NEW_SCENARIO_DRAFT;

/** The label and limits a field's model declares, as props for its input. */
function described(name: keyof typeof SCENARIO_FIELDS) {
  const { label, min, max }: FieldDescription = SCENARIO_FIELDS[name];
  return { label, min, max };
}

/** What pays the tax on conversions: savings outside the accounts, or the accounts. */
function ConversionTaxSwitch({
  source,
  onChange,
}: {
  source: ConversionTaxSource;
  onChange: (source: ConversionTaxSource) => void;
}) {
  const fromSavings = source === "savings";
  return (
    <div id="conversion-tax" className="flex scroll-mt-36 items-start justify-between gap-4">
      <div className="flex flex-col gap-0.5">
        <Label htmlFor="tax-source-toggle" className="cursor-pointer text-body text-text-primary">
          Pay conversion tax from savings
        </Label>
        <p className="text-body-sm text-text-tertiary">
          {fromSavings
            ? "Cash or other money outside your retirement accounts pays the tax, so everything you convert stays invested."
            : "The tax comes out of your retirement accounts, with larger withdrawals in the years you convert."}
        </p>
      </div>
      <Switch
        id="tax-source-toggle"
        className="mt-0.5"
        checked={fromSavings}
        onCheckedChange={(on) => onChange(on ? "savings" : "accounts")}
      />
    </div>
  );
}

export function InputForm({
  onSubmit,
  loading,
  loadingLabel,
  submitLabel = "Run my scenario",
  draft: controlledDraft,
  onDraftChange,
}: InputFormProps) {
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [showMore, setShowAdvanced] = useState(false);

  // Refs used to scroll & focus the first invalid field when validation fails.
  // HTMLElement covers both <input> (NumericField/CurrencyInput) and the
  // Radix Select trigger <button> (FormSelect).
  const fieldRefs = useRef<Record<string, HTMLElement | null>>({});
  const timelineRef = useRef<HTMLDivElement | null>(null);

  // The form edits a scenario draft. On the calculator page the draft is shared
  // with the conversation (controlled); standalone, the form keeps its own.
  // Required personal-data fields start empty so the user consciously answers
  // them; assumption fields keep sensible defaults.
  const [internalDraft, setInternalDraft] = useState<ScenarioDraft>(EMPTY_DRAFT);
  const draft = controlledDraft ?? internalDraft;
  const draftRef = useRef(draft);
  useEffect(() => {
    draftRef.current = draft;
  }, [draft]);

  // Functional updates read the latest draft, so several edits in one event all apply.
  const patch = useCallback(
    (changes: DraftPatch) => {
      const next = applyDraftPatch(draftRef.current, changes, CURRENT_YEAR);
      draftRef.current = next;
      if (onDraftChange) onDraftChange(next);
      else setInternalDraft(next);
    },
    [onDraftChange]
  );

  const {
    age,
    birth_year: birthYear,
    birth_month: birthMonth,
    spouse_birth_year: spouseBirthYear,
    spouse_birth_month: spouseBirthMonth,
    filing_status: filingStatus,
    current_income: currentIncome,
    traditional_balance: traditionalBalance,
    roth_balance: rothBalance,
    retirement_age: drawdownStartAge,
    income_growth_rate_pct: incomeGrowthRate,
    retirement_spending: retirementSpending,
    conversion_tax_source: conversionTaxSource,
    planning_horizon_age: planningHorizonAge,
    investment_return_pct: growthRate,
    inflation_pct: inflationPct,
    custom_state_rate_pct: customStateRate,
    include_aca: includeAca,
    household_size: householdSize,
    employer_coverage_year: employerCoverageYear,
    current_income_end_age: currentIncomeEndAge,
    income_sources: incomeSources,
    timeline,
  } = draft;
  const horizon = planningHorizonAge ?? DEFAULTS.planning_horizon_age;
  const joint = filingStatus === "married_filing_jointly";
  const turns = (year: number | null) =>
    year != null && year <= CURRENT_YEAR && CURRENT_YEAR - year <= 120
      ? `You turn ${CURRENT_YEAR - year} this year`
      : undefined;
  const sourceErrors: Record<number, string> = {};
  incomeSources.forEach((src, i) => {
    if (src.end_age != null && src.end_age < src.start_age)
      sourceErrors[i] = "Ends before it starts";
  });
  const state = draft.state ?? "none";
  const retirementState = draft.retirement_state ?? "none";
  const monthlySlcspPremium = draft.monthly_slcsp_premium ?? DEFAULTS.monthly_slcsp_premium;

  const handleResetTimeline = useCallback(() => {
    const d = draftRef.current;
    if (d.age == null || d.retirement_age == null || d.current_income == null) return;
    patch({ timeline: projectedTimeline(d, CURRENT_YEAR) });
  }, [patch]);

  const showTimeline = timeline.length > 0;
  const hasCustomizations = timeline.some(
    (y) => (y.notes && y.notes.length > 0) || y.state != null
  );

  function focusFirstInvalidField(errs: Record<string, string>) {
    const firstKey = FIELD_ORDER.find((k) => k in errs);
    if (!firstKey) return;

    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches === true;
    const behavior: ScrollBehavior = reduced ? "auto" : "smooth";

    // requestAnimationFrame lets React paint the error state (red border,
    // error text) before we scroll so the user sees what changed.
    requestAnimationFrame(() => {
      if (firstKey === "timeline") {
        // Timeline lives in its own block. If the editor isn't rendered
        // (because current income is empty), fall back to the income field
        // since that's the root cause of an empty timeline.
        const target = timelineRef.current ?? fieldRefs.current.currentIncome;
        target?.scrollIntoView({ behavior, block: "center" });
        fieldRefs.current.currentIncome?.focus({ preventScroll: true });
        return;
      }

      const el = fieldRefs.current[firstKey];
      el?.scrollIntoView({ behavior, block: "center" });
      el?.focus({ preventScroll: true });
    });
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const errs: Record<string, string> = {};

    const hhSize = householdSize ?? DEFAULTS.household_size;
    const ages = SCENARIO_FIELDS.retirement_age;
    const firstHorizon = SCENARIO_FIELDS.planning_horizon_age.min;

    const birthError = (month: number | null, year: number | null, whose: string) => {
      if (month == null || year == null) return `Enter the month and year ${whose} born`;
      if (year > CURRENT_YEAR || CURRENT_YEAR - year > 120)
        return `Enter a year from ${CURRENT_YEAR - 120} to ${CURRENT_YEAR}`;
      return undefined;
    };
    const birth = birthError(birthMonth, birthYear, "you were");
    if (birth) errs.birth = birth;
    if (filingStatus == null) errs.filingStatus = "Select your filing status";
    if (joint) {
      const spouse = birthError(spouseBirthMonth, spouseBirthYear, "your spouse was");
      if (spouse) errs.spouseBirth = spouse;
    }
    if (currentIncome == null) errs.currentIncome = "Enter your earned income, or 0";
    if (traditionalBalance == null || traditionalBalance <= 0)
      errs.traditionalBalance = "Enter your traditional IRA/401(k) balance";
    if (drawdownStartAge == null) errs.retirementAge = "Enter the age withdrawals begin";
    else if (drawdownStartAge < ages.min || drawdownStartAge > ages.max)
      errs.retirementAge = `Enter an age between ${ages.min} and ${ages.max}`;
    if (rothBalance != null && rothBalance < 0)
      errs.rothBalance = "Roth balance cannot be negative";
    if (horizon < firstHorizon)
      errs.yearsInRetirement = `Planning horizon must be age ${firstHorizon} or later`;
    if (retirementSpending !== null && retirementSpending < 0)
      errs.retirementSpending = "Spending cannot be negative";
    if (Object.keys(sourceErrors).length > 0)
      errs.incomeSources = "Fix the income source that ends before it starts";
    if (timeline.length === 0)
      errs.timeline = "Enter your income and retirement age to generate a timeline";
    if (timeline.some((y) => y.gross_income < 0)) errs.timeline = "Income cannot be negative";
    if (includeAca) {
      if (hhSize < 1) errs.householdSize = "Household must have at least 1 person";
      if (monthlySlcspPremium < 0) errs.monthlySlcspPremium = "Premium cannot be negative";
    }
    setErrors(errs);
    if (Object.keys(errs).length > 0) {
      focusFirstInvalidField(errs);
      return;
    }

    // All required fields have passed validation above.
    const input: ScenarioInput = buildScenarioInput(draft);
    onSubmit(input);
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-section">
      {/* Pairs that belong together: you, income, savings, retirement, where you live. */}
      <div className="grid grid-cols-1 gap-x-default gap-y-5 sm:grid-cols-2">
        <BirthDateField
          ref={(el) => {
            fieldRefs.current.birth = el;
          }}
          label={SCENARIO_FIELDS.birth_year.label}
          month={birthMonth}
          year={birthYear}
          required
          error={errors.birth}
          helper={turns(birthYear)}
          tooltip="RMDs and some other rules depend on the month and year you were born."
          onChange={({ month, year }) => patch({ birth_month: month, birth_year: year })}
        />
        <FormSelect
          ref={(el) => {
            fieldRefs.current.filingStatus = el;
          }}
          label={SCENARIO_FIELDS.filing_status.label}
          value={filingStatus ?? undefined}
          options={FILING_STATUS_OPTIONS}
          placeholder="Choose filing status"
          required
          error={errors.filingStatus}
          onChange={(e) => patch({ filing_status: e.target.value as FilingStatus })}
        />
        {joint && (
          <div className="grid grid-cols-1 gap-x-default sm:col-span-2 sm:grid-cols-2">
            <BirthDateField
              ref={(el) => {
                fieldRefs.current.spouseBirth = el;
              }}
              label={SCENARIO_FIELDS.spouse_birth_year.label}
              month={spouseBirthMonth}
              year={spouseBirthYear}
              required
              error={errors.spouseBirth}
              helper={turns(spouseBirthYear)?.replace("You turn", "Your spouse turns")}
              onChange={({ month, year }) =>
                patch({ spouse_birth_month: month, spouse_birth_year: year })
              }
            />
          </div>
        )}
        <CurrencyInput
          ref={(el) => {
            fieldRefs.current.currentIncome = el;
          }}
          {...described("current_income")}
          value={currentIncome ?? ""}
          placeholder="e.g. 85,000"
          required
          error={errors.currentIncome}
          helper="Wages or self-employment this year, before tax. Enter 0 if retired. Rent, pensions and Social Security go under Income in retirement."
          onChange={(v) => patch({ current_income: v })}
        />
        <NumericField
          {...described("income_growth_rate_pct")}
          value={incomeGrowthRate ?? ""}
          decimalScale={1}
          unit="%"
          tooltip="How much you expect your salary to grow each year before inflation. Most people use 2-4%. Higher growth means more taxable income later, making early conversions more valuable."
          onChange={(v) => patch({ income_growth_rate_pct: v })}
        />
        <CurrencyInput
          ref={(el) => {
            fieldRefs.current.traditionalBalance = el;
          }}
          {...described("traditional_balance")}
          value={traditionalBalance ?? ""}
          placeholder="e.g. 500,000"
          required
          error={errors.traditionalBalance}
          tooltip="Your total pre-tax retirement savings eligible for Roth conversion. Include traditional IRAs and old 401(k) rollovers. Exclude a current employer 401(k) unless eligible for in-service conversions."
          onChange={(v) => patch({ traditional_balance: v })}
        />
        <CurrencyInput
          ref={(el) => {
            fieldRefs.current.rothBalance = el;
          }}
          {...described("roth_balance")}
          value={rothBalance ?? ""}
          placeholder="Optional"
          error={errors.rothBalance}
          onChange={(v) => patch({ roth_balance: v })}
        />
        <NumericField
          ref={(el) => {
            fieldRefs.current.retirementAge = el;
          }}
          {...described("retirement_age")}
          value={drawdownStartAge ?? ""}
          placeholder="e.g. 65"
          required
          error={errors.retirementAge}
          helper="When your retirement accounts start paying for your spending. Until then, income and other savings cover it."
          onChange={(v) => patch({ retirement_age: v })}
        />
        <CurrencyInput
          ref={(el) => {
            fieldRefs.current.retirementSpending = el;
          }}
          {...described("retirement_spending")}
          value={retirementSpending || ""}
          placeholder="Optional (4% rule)"
          error={errors.retirementSpending}
          helper="Total household spending, not counting income tax. Your accounts cover whatever income doesn't, plus the tax."
          onChange={(val) => patch({ retirement_spending: val || null })}
        />
        <FormSelect
          label={SCENARIO_FIELDS.state.label}
          value={state}
          options={STATE_OPTIONS}
          onChange={(e) => {
            const newState = e.target.value;
            // Choosing a state also sets the retirement state.
            patch({ state: newState === "none" ? null : newState });
          }}
        />
        <FormSelect
          label={SCENARIO_FIELDS.retirement_state.label}
          value={retirementState}
          options={STATE_OPTIONS}
          onChange={(e) =>
            patch({ retirement_state: e.target.value === "none" ? null : e.target.value })
          }
        />
        {state === "custom" && (
          <NumericField
            ref={(el) => {
              fieldRefs.current.customStateRate = el;
            }}
            {...described("custom_state_rate_pct")}
            value={customStateRate ?? ""}
            decimalScale={2}
            unit="%"
            error={errors.customStateRate}
            tooltip="Enter your state's approximate income tax rate. This is applied as a flat rate to your taxable income."
            onChange={(v) => patch({ custom_state_rate_pct: v })}
          />
        )}
      </div>

      {/* Income that runs across years: Social Security, pensions, other */}
      <section
        id="income-in-retirement"
        className="flex scroll-mt-36 flex-col gap-default"
        aria-labelledby="income-sources-heading"
      >
        <div className="flex flex-col gap-1">
          <h3 id="income-sources-heading" className="text-h3 text-text-primary">
            Income in retirement
          </h3>
          <p className="text-body-sm text-text-secondary">
            Social Security, pensions, rental income and anything else taxable, now or later.
            Amounts are per year.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-default sm:grid-cols-2">
          <NumericField
            ref={(el) => {
              fieldRefs.current.currentIncomeEndAge = el;
            }}
            {...described("current_income_end_age")}
            value={currentIncomeEndAge ?? ""}
            placeholder={
              age != null && drawdownStartAge != null && drawdownStartAge > age
                ? `${drawdownStartAge - 1} (year before retirement)`
                : "Continues for life"
            }
            helper="Your age in the last year you earn it"
            onChange={(v) => patch({ current_income_end_age: v })}
          />
        </div>
        <div
          ref={(el) => {
            fieldRefs.current.incomeSources = el;
          }}
        >
          <IncomeSourcesEditor
            sources={incomeSources}
            onChange={(next) => patch({ income_sources: next })}
            age={age}
            retirementAge={drawdownStartAge}
            planningHorizonAge={horizon}
            married={filingStatus === "married_filing_jointly"}
            errors={sourceErrors}
          />
        </div>
      </section>

      {/* Live preview of the year-by-year timeline, with per-year overrides */}
      <div ref={timelineRef} id="income-by-year" className="flex scroll-mt-36 flex-col gap-default">
        {showTimeline && age != null && drawdownStartAge != null && (
          <section className="flex flex-col gap-tight" aria-labelledby="income-preview-heading">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 id="income-preview-heading" className="text-h3 text-text-primary">
                Your income, year by year
              </h3>
              <span className="text-caption text-text-tertiary">
                {`${age} to ${age + timeline.length - 1} · in today's dollars`}
              </span>
            </div>
            <IncomePreviewChart
              timeline={timeline}
              sources={incomeSources}
              age={age}
              retirementAge={drawdownStartAge}
              spending={retirementSpending}
              inflationPct={inflationPct ?? DEFAULTS.inflation_pct}
            />
          </section>
        )}
        {showTimeline && (
          <IncomeTimelineEditor
            title="Edit individual years"
            allowAddYear={false}
            timeline={timeline}
            onChange={(next) => patch({ timeline: next })}
            onReset={hasCustomizations ? handleResetTimeline : undefined}
            description="Built from your income above. Adjust any year for one-off changes: a job change, time off, a bonus."
            defaultState={state !== "none" ? state : undefined}
          />
        )}
        {errors.timeline && <span className="text-caption text-negative">{errors.timeline}</span>}
      </div>

      {/* Additional settings */}
      <Collapsible open={showMore} onOpenChange={setShowAdvanced}>
        <CollapsibleTrigger asChild>
          <button
            type="button"
            className="flex items-center gap-1.5 self-start text-body-sm text-text-secondary transition-colors duration-300 hover:text-text-primary"
          >
            <ChevronIcon
              className={`transition-transform duration-300 ${showMore ? "rotate-90" : ""}`}
            />
            Additional settings
          </button>
        </CollapsibleTrigger>

        <CollapsibleContent>
          <div className="grid grid-cols-1 gap-x-default gap-y-5 pt-5 sm:grid-cols-2">
            <NumericField
              ref={(el) => {
                fieldRefs.current.yearsInRetirement = el;
              }}
              {...described("planning_horizon_age")}
              // The model's first age would refuse the first digit of a later one as it is
              // typed, so the field takes any age up to the last and submit checks the first.
              min={1}
              value={planningHorizonAge ?? ""}
              error={errors.yearsInRetirement}
              onChange={(v) => patch({ planning_horizon_age: v })}
            />
            <NumericField
              {...described("inflation_pct")}
              value={inflationPct ?? ""}
              decimalScale={1}
              unit="%"
              tooltip="How fast prices rise each year. Every amount you enter is in today's dollars: spending, Social Security and tax brackets keep up with prices, and a pension stays at its stated amount. 2.5% is a common long-run assumption."
              onChange={(v) => patch({ inflation_pct: v })}
            />
            <NumericField
              {...described("investment_return_pct")}
              value={growthRate ?? ""}
              decimalScale={1}
              unit="%"
              tooltip="Expected annual portfolio return before inflation and fees. Stock-heavy: 7-8%. Balanced: 5-6%. Bond-heavy: 3-4%."
              onChange={(v) => patch({ investment_return_pct: v })}
            />
          </div>
        </CollapsibleContent>
      </Collapsible>

      <ConversionTaxSwitch
        source={conversionTaxSource}
        onChange={(source) => patch({ conversion_tax_source: source })}
      />

      {/* ACA marketplace coverage */}
      <div id="health-insurance" className="flex scroll-mt-36 flex-col gap-5">
        {/* A settings row: what it is on the left, the switch on the right. */}
        <div className="flex items-start justify-between gap-4">
          <div className="flex flex-col gap-0.5">
            <Label htmlFor="aca-toggle" className="cursor-pointer text-body text-text-primary">
              I buy health insurance on the ACA marketplace
            </Label>
            <p className="text-body-sm text-text-tertiary">
              Accounts for how Roth conversions affect your premium subsidy
            </p>
          </div>
          <Switch
            id="aca-toggle"
            className="mt-0.5"
            checked={includeAca}
            onCheckedChange={(v) => patch({ include_aca: v })}
          />
        </div>

        {includeAca && (
          <div className="grid grid-cols-1 gap-x-default gap-y-5 sm:grid-cols-3">
            <NumericField
              ref={(el) => {
                fieldRefs.current.householdSize = el;
              }}
              {...described("household_size")}
              value={householdSize ?? ""}
              error={errors.householdSize}
              helper="People in your tax household"
              onChange={(v) => patch({ household_size: v })}
            />
            <CurrencyInput
              ref={(el) => {
                fieldRefs.current.monthlySlcspPremium = el;
              }}
              {...described("monthly_slcsp_premium")}
              value={monthlySlcspPremium || ""}
              placeholder={String(DEFAULTS.monthly_slcsp_premium)}
              error={errors.monthlySlcspPremium}
              helper="2nd-lowest Silver plan on healthcare.gov"
              onChange={(val) =>
                patch({ monthly_slcsp_premium: val || DEFAULTS.monthly_slcsp_premium })
              }
            />
            <NumericField
              label={SCENARIO_FIELDS.employer_coverage_year.label}
              value={employerCoverageYear ?? ""}
              placeholder="e.g. 2028"
              min={CURRENT_YEAR}
              max={CURRENT_YEAR + 40}
              helper="Year you get employer insurance back (optional)"
              onChange={(v) => patch({ employer_coverage_year: v })}
            />
          </div>
        )}
      </div>

      {/* Submit */}
      <div className="border-t border-border pt-comfortable">
        <GlowButton type="submit" loading={loading} className="w-full sm:w-auto">
          {loading && loadingLabel ? loadingLabel : submitLabel}
        </GlowButton>
      </div>
    </form>
  );
}
