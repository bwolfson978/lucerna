import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/react";
import { ScenarioSummary, type ScenarioValues } from "@lucerna/ui";
import { fn, userEvent, within } from "storybook/test";
import { recordedScenario } from "../fixtures";

const meta: Meta<typeof ScenarioSummary> = {
  title: "Shared cards/ScenarioSummary",
  component: ScenarioSummary,
  parameters: {
    docs: {
      description: {
        component: "The scenario as recorded so far (`prepare_scenario`).",
      },
    },
  },
  args: { data: recordedScenario },
};

export default meta;
type Story = StoryObj<typeof ScenarioSummary>;

export const ReadOnly: Story = {};

/** Social Security and a pension recorded as income sources. Current income stops at 66. */
export const WithIncomeSources: Story = {
  args: {
    data: {
      ...recordedScenario,
      scenario: {
        ...recordedScenario.scenario,
        filing_status: "married_filing_jointly",
        current_income: 20000,
        current_income_end_age: 66,
        retirement_spending: 95000,
        income_sources: [
          { kind: "social_security", owner: "you", monthly_amount: 3800, start_age: 67 },
          { kind: "social_security", owner: "spouse", monthly_amount: 1200, start_age: 68 },
          { kind: "pension", owner: "you", monthly_amount: 1000, start_age: 65, end_age: 80 },
        ],
      },
    },
    onEdit: fn(),
    onOpenForm: fn(),
  },
};

/** Already retired: no earned income, Social Security starting next year. */
export const RetiredNoWorkIncome: Story = {
  args: {
    data: {
      ...recordedScenario,
      scenario: {
        ...recordedScenario.scenario,
        birth_year: 1960,
        birth_month: 4,
        filing_status: "married_filing_jointly",
        spouse_birth_year: 1961,
        spouse_birth_month: 9,
        current_income: 0,
        traditional_balance: 2600000,
        roth_balance: 80000,
        retirement_age: 65,
        retirement_spending: 130000,
        state: "FL",
        income_sources: [
          { kind: "social_security", owner: "you", monthly_amount: 3500, start_age: 67 },
          { kind: "social_security", owner: "spouse", monthly_amount: 2500, start_age: 67 },
        ],
      },
    },
  },
};

/** The scenario has the retirement accounts pay the tax on conversions (savings is the default). */
export const TaxPaidFromAccounts: Story = {
  args: {
    data: {
      ...recordedScenario,
      scenario: { ...recordedScenario.scenario, conversion_tax_source: "accounts" },
    },
    onEdit: fn(),
    onOpenForm: fn(),
  },
};

/** What the plan still needs, each worded as it reads in a sentence. */
export const StillNeedsInputs: Story = {
  args: { missing: ["birth_month", "traditional_balance", "retirement_age"] },
};

/** Settings that were cleared show the default the plan runs on. */
export const ClearedSettings: Story = {
  args: {
    data: {
      ...recordedScenario,
      scenario: {
        ...recordedScenario.scenario,
        planning_horizon_age: null,
        investment_return_pct: null,
        inflation_pct: null,
        include_aca: true,
        household_size: null,
        monthly_slcsp_premium: null,
      },
    },
  },
};

/** Click a value to edit it inline. */
export const Editable: Story = {
  args: { onEdit: fn(), onRun: fn(), onOpenForm: fn() },
};

export const RunDisabled: Story = {
  args: {
    onEdit: fn(),
    onRun: fn(),
    runDisabled: true,
    hint: "Add the month and year you were born to run the analysis.",
  },
};

/** Edits apply to the card. Click State to change today's and the retirement state in place. */
export const Interactive: Story = {
  render: function Render(args) {
    const [scenario, setScenario] = useState<ScenarioValues>(args.data.scenario);
    return (
      <ScenarioSummary
        {...args}
        data={{ ...args.data, scenario }}
        onEdit={(patch) =>
          // As the draft does: a new state alone also moves the retirement state.
          setScenario((s) => ({
            ...s,
            ...("state" in patch && !("retirement_state" in patch)
              ? { retirement_state: patch.state }
              : {}),
            ...patch,
          }))
        }
      />
    );
  },
  args: { onRun: fn() },
};

/** A summary already run, further up the conversation: one line until opened. */
export const Collapsed: Story = {
  args: { badge: "Confirmed", collapsible: true },
};

/** The assumptions row opened: income growth, plan horizon, return and inflation. */
export const AssumptionsOpen: Story = {
  args: { onEdit: fn() },
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole("button", { name: /Assumptions/ }));
  },
};

/**
 * The scenario panel beside the conversation on the website: one column, no header, and
 * "Add" on the values still missing. Fields the assistant just filled in are marked New.
 */
export const Panel: Story = {
  render: (args) => (
    <div className="w-[400px] border border-border">
      <ScenarioSummary {...args} />
    </div>
  ),
  args: {
    variant: "panel",
    data: {
      ...recordedScenario,
      scenario: {
        ...recordedScenario.scenario,
        birth_year: null,
        birth_month: null,
        state: null,
      },
    },
    highlight: ["traditional_balance", "retirement_age"],
    onEdit: fn(),
    onOpenForm: fn(),
  },
};
