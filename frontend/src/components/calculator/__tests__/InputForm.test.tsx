import { describe, it, expect, vi, beforeAll, beforeEach } from "vitest";
import { forwardRef } from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { TooltipProvider } from "@/components/ui/tooltip";
import { InputForm } from "../InputForm";

// Mock the Radix-backed Select with a native <select> so fireEvent.change
// drives it directly and tests don't have to deal with portal rendering.
// This still exercises the FormSelect wrapper (label, required asterisk,
// error text) since only the innermost UI Select is replaced.
interface MockSelectProps {
  options: { value: string; label: string }[];
  value?: string;
  onChange?: (e: { target: { value: string } }) => void;
  id?: string;
  className?: string;
  placeholder?: string;
  "aria-required"?: boolean;
  "aria-invalid"?: boolean;
}
vi.mock("@/components/ui/select", () => {
  const MockSelect = forwardRef<HTMLSelectElement, MockSelectProps>(
    ({ options, value, onChange, id, placeholder, ...rest }, ref) => (
      <select
        ref={ref}
        id={id}
        value={value ?? ""}
        aria-required={rest["aria-required"] || undefined}
        aria-invalid={rest["aria-invalid"] || undefined}
        onChange={(e) => onChange?.({ target: { value: e.target.value } })}
      >
        {placeholder && <option value="">{placeholder}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    )
  );
  MockSelect.displayName = "MockSelect";
  return { Select: MockSelect };
});

// Radix UI Switch uses ResizeObserver which jsdom doesn't provide
// jsdom also doesn't implement scrollIntoView — the form uses it to jump to
// the first invalid field on submit failure. matchMedia is also missing and
// the scroll helper reads prefers-reduced-motion.
beforeAll(() => {
  global.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
  HTMLElement.prototype.scrollIntoView = vi.fn();
  if (!window.matchMedia) {
    window.matchMedia = vi.fn().mockReturnValue({
      matches: false,
      media: "",
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }) as unknown as typeof window.matchMedia;
  }
  // Run requestAnimationFrame callbacks synchronously so focus/scroll
  // assertions can run immediately after fireEvent.click.
  window.requestAnimationFrame = ((cb: FrameRequestCallback) => {
    cb(0);
    return 0;
  }) as typeof window.requestAnimationFrame;
});

// Mock IncomeTimelineEditor to simplify testing and avoid deep rendering
vi.mock("../IncomeTimelineEditor", () => ({
  IncomeTimelineEditor: ({
    timeline,
    onChange,
    onReset,
    description,
  }: {
    timeline: { year: number; gross_income: number; notes?: string }[];
    onChange: (t: typeof timeline) => void;
    onReset?: () => void;
    description?: string;
  }) => (
    <div data-testid="timeline-editor">
      <span data-testid="timeline-count">{timeline.length}</span>
      <span data-testid="timeline-description">{description}</span>
      {timeline.map((y) => (
        <div key={y.year} data-testid={`year-${y.year}`}>
          {y.gross_income} - {y.notes || ""}
        </div>
      ))}
      <button
        data-testid="simulate-edit-notes"
        onClick={() => {
          const updated = timeline.map((y, i) =>
            i === 1 ? { ...y, notes: "Sabbatical", gross_income: 40000 } : y
          );
          onChange(updated);
        }}
      >
        Edit notes
      </button>
      {onReset && (
        <button data-testid="reset-button" onClick={onReset}>
          Reset
        </button>
      )}
    </div>
  ),
}));

const THIS_YEAR = new Date().getFullYear();

/** Pick a birth month and type the year that makes someone `age` this year. */
function fillBorn(age: number, label = "Born") {
  fireEvent.change(screen.getByLabelText(label), { target: { value: "6" } });
  fireEvent.change(screen.getByLabelText(`${label}: year`), {
    target: { value: String(THIS_YEAR - age) },
  });
}

function renderInputForm(props: { onSubmit: ReturnType<typeof vi.fn>; loading?: boolean }) {
  return render(
    <TooltipProvider>
      <InputForm {...props} />
    </TooltipProvider>
  );
}

describe("InputForm", () => {
  let onSubmit: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    onSubmit = vi.fn();
  });

  // All five Tier-1 required fields start empty in the real form — tests
  // must populate every one to get through validation.
  function fillBasicInputs() {
    fillBorn(35);
    fireEvent.change(screen.getByLabelText("Filing status"), {
      target: { value: "single" },
    });
    fireEvent.change(screen.getByLabelText("Earned income this year"), {
      target: { value: "100000" },
    });
    fireEvent.change(screen.getByLabelText("Traditional IRA/401(k) balance"), {
      target: { value: "500000" },
    });
    fireEvent.change(screen.getByLabelText("Withdrawals begin at age"), {
      target: { value: "65" },
    });
  }

  it("renders without timeline editor when required fields are empty", () => {
    renderInputForm({ onSubmit });
    expect(screen.queryByTestId("timeline-editor")).not.toBeInTheDocument();
  });

  it("shows timeline editor when income is entered", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();
    expect(screen.getByTestId("timeline-editor")).toBeInTheDocument();
  });

  it("generates correct number of timeline years from age and retirement age", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();
    // Age 35 through the default plan end at 90 → 56 years
    expect(screen.getByTestId("timeline-count").textContent).toBe("56");
  });

  it("shows description text on the timeline editor", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();
    expect(screen.getByTestId("timeline-description").textContent).toContain(
      "Built from your income above"
    );
  });

  it("does not show reset button when no customizations are set", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();
    expect(screen.queryByTestId("reset-button")).not.toBeInTheDocument();
  });

  it("shows reset button after notes are added", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();

    // Simulate user editing a year with notes
    fireEvent.click(screen.getByTestId("simulate-edit-notes"));

    expect(screen.getByTestId("reset-button")).toBeInTheDocument();
  });

  it("reset button clears customizations", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();

    // Add notes
    fireEvent.click(screen.getByTestId("simulate-edit-notes"));
    expect(screen.getByTestId("reset-button")).toBeInTheDocument();

    // Click reset
    fireEvent.click(screen.getByTestId("reset-button"));

    // Reset button should disappear since no more customizations
    expect(screen.queryByTestId("reset-button")).not.toBeInTheDocument();
  });

  it("submits with timeline data", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();

    const form = screen.getByRole("button", { name: /run my scenario/i });
    fireEvent.click(form);

    expect(onSubmit).toHaveBeenCalledTimes(1);
    const input = onSubmit.mock.calls[0][0];
    expect(input.timeline).toBeDefined();
    expect(input.timeline.length).toBe(56);
    expect(input.timeline[0].gross_income).toBe(100000);
  });

  it("pays conversion tax from savings unless the switch is turned off", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();
    const toggle = screen.getByRole("switch", { name: "Pay conversion tax from savings" });
    expect(toggle).toBeChecked();
    expect(screen.getByText(/everything you convert stays invested/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
    expect(onSubmit.mock.calls[0][0].conversion_tax_source).toBe("savings");

    fireEvent.click(toggle);
    expect(toggle).not.toBeChecked();
    expect(screen.getByText(/The tax comes out of your retirement accounts/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
    expect(onSubmit.mock.calls[1][0].conversion_tax_source).toBe("accounts");
  });

  it("says what the age withdrawals begin means", () => {
    renderInputForm({ onSubmit });
    expect(
      screen.getByText(
        "When your retirement accounts start paying for your spending. Until then, income and other savings cover it."
      )
    ).toBeInTheDocument();
  });

  it("submits with custom notes in timeline", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();

    // Add notes on year index 1
    fireEvent.click(screen.getByTestId("simulate-edit-notes"));

    const form = screen.getByRole("button", { name: /run my scenario/i });
    fireEvent.click(form);

    expect(onSubmit).toHaveBeenCalled();
    // Get the last call (after editing)
    const lastCall = onSubmit.mock.calls[onSubmit.mock.calls.length - 1][0];
    expect(lastCall.timeline[1].notes).toBe("Sabbatical");
    expect(lastCall.timeline[1].gross_income).toBe(40000);
  });

  it("preserves notes when income changes", () => {
    renderInputForm({ onSubmit });
    fillBasicInputs();

    // Add notes
    fireEvent.click(screen.getByTestId("simulate-edit-notes"));

    // Change income — should regenerate but preserve pinned year
    const incomeInput = screen.getByLabelText("Earned income this year");
    fireEvent.change(incomeInput, { target: { value: "120000" } });

    // The year with notes should still show notes
    const currentYear = new Date().getFullYear();
    const pinnedYear = screen.getByTestId(`year-${currentYear + 1}`);
    expect(pinnedYear.textContent).toContain("Sabbatical");
    expect(pinnedYear.textContent).toContain("40000");
  });

  it("validates all required fields before submitting", () => {
    renderInputForm({ onSubmit });

    const form = screen.getByRole("button", { name: /run my scenario/i });
    fireEvent.click(form);

    // All five Tier-1 required fields should flag their own error
    expect(screen.getByText("Enter the month and year you were born")).toBeInTheDocument();
    expect(screen.getByText("Select your filing status")).toBeInTheDocument();
    expect(screen.getByText("Enter your earned income, or 0")).toBeInTheDocument();
    expect(screen.getByText("Enter your traditional IRA/401(k) balance")).toBeInTheDocument();
    expect(screen.getByText("Enter the age withdrawals begin")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("does not pre-fill required personal-data fields", () => {
    renderInputForm({ onSubmit });

    const month = screen.getByLabelText("Born") as HTMLSelectElement;
    const year = screen.getByLabelText("Born: year") as HTMLInputElement;
    const filing = screen.getByLabelText("Filing status") as HTMLSelectElement;
    const income = screen.getByLabelText("Earned income this year") as HTMLInputElement;
    const balance = screen.getByLabelText("Traditional IRA/401(k) balance") as HTMLInputElement;
    const retAge = screen.getByLabelText("Withdrawals begin at age") as HTMLInputElement;

    expect(month.value).toBe("");
    expect(year.value).toBe("");
    expect(filing.value).toBe("");
    expect(income.value).toBe("");
    expect(balance.value).toBe("");
    expect(retAge.value).toBe("");
    expect(income.placeholder).toMatch(/^e\.g\./);
    expect(balance.placeholder).toMatch(/^e\.g\./);
    expect(retAge.placeholder).toMatch(/^e\.g\./);
  });

  it("pre-fills assumption fields with sensible defaults", () => {
    renderInputForm({ onSubmit });

    // Tier 2 — industry-standard assumptions users don't need to know
    const growth = screen.getByLabelText("Yearly income growth") as HTMLInputElement;
    expect(growth.value).toBe("3");
  });

  it("takes the limits its model declares", () => {
    renderInputForm({ onSubmit });
    fireEvent.click(screen.getByRole("button", { name: "Additional settings" }));

    const horizon = screen.getByLabelText("Plan through age") as HTMLInputElement;
    fireEvent.change(horizon, { target: { value: "120" } });
    expect(horizon.value).toBe("120");
    fireEvent.change(horizon, { target: { value: "121" } });
    expect(horizon.value).toBe("120");

    const inflation = screen.getByLabelText("Inflation") as HTMLInputElement;
    fireEvent.change(inflation, { target: { value: "10" } });
    expect(inflation.value).toBe("10");
    fireEvent.change(inflation, { target: { value: "11" } });
    expect(inflation.value).toBe("10");
  });

  it("asks for a plan that runs to the first age the model allows", () => {
    renderInputForm({ onSubmit });
    fireEvent.click(screen.getByRole("button", { name: "Additional settings" }));
    // Any age can be typed, since 49 is also how 490 would start.
    fireEvent.change(screen.getByLabelText("Plan through age"), { target: { value: "49" } });
    fireEvent.click(screen.getByRole("button", { name: "Run my scenario" }));
    expect(screen.getByText("Planning horizon must be age 50 or later")).toBeInTheDocument();
  });

  it("marks Tier-1 fields with an asterisk and omits it for optional fields", () => {
    renderInputForm({ onSubmit });

    // Helper: find the required indicator sibling adjacent to the given label
    function hasRequiredIndicator(labelText: string): boolean {
      const labelEl = screen.getByText(labelText);
      const wrapper = labelEl.parentElement;
      return !!wrapper?.querySelector("[data-required-indicator]");
    }

    // Tier 1 — personal data the user must supply
    expect(hasRequiredIndicator("Born")).toBe(true);
    expect(hasRequiredIndicator("Filing status")).toBe(true);
    expect(hasRequiredIndicator("Earned income this year")).toBe(true);
    expect(hasRequiredIndicator("Traditional IRA/401(k) balance")).toBe(true);
    expect(hasRequiredIndicator("Withdrawals begin at age")).toBe(true);

    // Tier 3 — optional
    expect(hasRequiredIndicator("Roth IRA/401(k) balance")).toBe(false);
    // Tier 2 — assumption with default
    expect(hasRequiredIndicator("Yearly income growth")).toBe(false);
  });

  it("focuses first invalid field on submit failure", () => {
    const scrollMock = HTMLElement.prototype.scrollIntoView as ReturnType<typeof vi.fn>;
    scrollMock.mockClear();
    renderInputForm({ onSubmit });

    const submit = screen.getByRole("button", { name: /run my scenario/i });
    fireEvent.click(submit);

    // Born is the first invalid field in DOM order
    expect(document.activeElement).toBe(screen.getByLabelText("Born"));
    expect(scrollMock).toHaveBeenCalled();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("advances focus to the next invalid field as earlier ones are filled", () => {
    renderInputForm({ onSubmit });

    // Fill the birth date only: filing status should be next invalid
    fillBorn(42);
    fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
    expect(document.activeElement).toBe(screen.getByLabelText("Filing status"));

    // Then filing status — current income should be next
    fireEvent.change(screen.getByLabelText("Filing status"), {
      target: { value: "single" },
    });
    fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
    expect(document.activeElement).toBe(screen.getByLabelText("Earned income this year"));

    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("allows retirement age equal to current age (already retired)", () => {
    renderInputForm({ onSubmit });

    fillBorn(65);
    fireEvent.change(screen.getByLabelText("Withdrawals begin at age"), {
      target: { value: "65" },
    });
    fireEvent.change(screen.getByLabelText("Earned income this year"), {
      target: { value: "50000" },
    });
    fireEvent.change(screen.getByLabelText("Traditional IRA/401(k) balance"), {
      target: { value: "500000" },
    });

    // Should NOT show the old validation error
    expect(
      screen.queryByText("Retirement age must be greater than current age")
    ).not.toBeInTheDocument();

    // Should generate a timeline through the plan end (ages 65 to 90)
    expect(screen.getByTestId("timeline-editor")).toBeInTheDocument();
    expect(Number(screen.getByTestId("timeline-count").textContent)).toBe(26);
  });

  it("allows retirement age less than current age and submits", () => {
    renderInputForm({ onSubmit });

    fillBorn(70);
    fireEvent.change(screen.getByLabelText("Filing status"), {
      target: { value: "single" },
    });
    fireEvent.change(screen.getByLabelText("Withdrawals begin at age"), {
      target: { value: "65" },
    });
    fireEvent.change(screen.getByLabelText("Earned income this year"), {
      target: { value: "50000" },
    });
    fireEvent.change(screen.getByLabelText("Traditional IRA/401(k) balance"), {
      target: { value: "500000" },
    });

    // Should generate a timeline through the plan end (ages 70 to 90)
    expect(Number(screen.getByTestId("timeline-count").textContent)).toBe(21);

    // Should submit successfully
    const form = screen.getByRole("button", { name: /run my scenario/i });
    fireEvent.click(form);
    expect(onSubmit).toHaveBeenCalledTimes(1);

    const input = onSubmit.mock.calls[0][0];
    expect(input.drawdown_start_age).toBe(65);
    expect(input.age).toBe(70);
    expect(input.filing_status).toBe("single");
    expect(input.timeline.length).toBe(21);
  });

  it("accepts $0 income from work for someone already retired", () => {
    renderInputForm({ onSubmit });
    fillBorn(66);
    fireEvent.change(screen.getByLabelText("Filing status"), {
      target: { value: "married_filing_jointly" },
    });
    fillBorn(64, "Spouse born");
    fireEvent.change(screen.getByLabelText("Withdrawals begin at age"), {
      target: { value: "65" },
    });
    fireEvent.change(screen.getByLabelText("Earned income this year"), { target: { value: "0" } });
    fireEvent.change(screen.getByLabelText("Traditional IRA/401(k) balance"), {
      target: { value: "2600000" },
    });

    fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
    expect(screen.queryByText("Enter your earned income, or 0")).not.toBeInTheDocument();
    expect(onSubmit).toHaveBeenCalledTimes(1);
    const input = onSubmit.mock.calls[0][0];
    expect(input.timeline[0].gross_income).toBe(0);
    expect(input.timeline.length).toBe(25);
  });

  describe("income sources", () => {
    const yearAt = (age: number) => new Date().getFullYear() + age - 35;

    it("adds Social Security to the timeline from its start age", () => {
      renderInputForm({ onSubmit });
      fillBasicInputs();
      fireEvent.click(screen.getByRole("button", { name: "+ Social Security" }));
      fireEvent.change(screen.getByLabelText("Yearly amount"), {
        target: { value: "30000" },
      });

      expect(screen.getByTestId(`year-${yearAt(66)}`).textContent).toContain("0 -");
      expect(screen.getByTestId(`year-${yearAt(67)}`).textContent).toContain("30000");

      fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
      const input = onSubmit.mock.calls[0][0];
      expect(input.timeline[67 - 35].gross_income).toBe(30000);
    });

    it("stops current income at the age given", () => {
      renderInputForm({ onSubmit });
      fillBasicInputs();
      fireEvent.change(screen.getByLabelText("Earned income ends at age"), {
        target: { value: "40" },
      });
      expect(screen.getByTestId(`year-${yearAt(40)}`).textContent).not.toMatch(/^0 /);
      expect(screen.getByTestId(`year-${yearAt(41)}`).textContent).toMatch(/^0 /);
    });

    it("blocks submit when a source ends before it starts", () => {
      renderInputForm({ onSubmit });
      fillBasicInputs();
      fireEvent.click(screen.getByRole("button", { name: "+ Pension" }));
      fireEvent.change(screen.getByLabelText("Ends at age"), { target: { value: "50" } });
      fireEvent.click(screen.getByRole("button", { name: /run my scenario/i }));
      expect(onSubmit).not.toHaveBeenCalled();
      expect(screen.getByText("Ends before it starts")).toBeInTheDocument();
    });
  });
});
