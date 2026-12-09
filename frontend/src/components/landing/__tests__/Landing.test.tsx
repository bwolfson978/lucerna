import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { HeroWindowTimeline } from "../HeroWindowTimeline";
import situationResults from "../../../../../shared/fixtures/landing-situations.json";

// Reduced motion makes the landing animations jump straight to their end state.
beforeEach(() => {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((query: string) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("HeroWindowTimeline", () => {
  const dollars = (n: number) => `$${n.toLocaleString("en-US")}`;

  it("starts on early retirement with the engine's savings, credited to converting", () => {
    render(<HeroWindowTimeline />);
    expect(screen.getByRole("button", { name: "Early retirement" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(screen.getByText("Lifetime tax saved by converting")).toBeInTheDocument();
    expect(
      screen.getByText(dollars(situationResults["early-retirement"].estimated_lifetime_tax_savings))
    ).toBeInTheDocument();
  });

  it("explains the chart in one sentence whose phrases name its marks", () => {
    render(<HeroWindowTimeline />);
    expect(screen.getByText(/Retired at 55, this couple converts/)).toHaveTextContent(
      "Retired at 55, this couple converts $599K to Roth from 55 to 66, filling low tax brackets above their other income, before required withdrawals begin at 75."
    );
  });

  it("stacks each year's conversion on the household's other taxable income", () => {
    const { container } = render(<HeroWindowTimeline />);
    const bars = container.querySelectorAll('[role="img"] .flex-col-reverse');
    expect(bars).toHaveLength(situationResults["early-retirement"].taxable_by_year.length);
    // At 55 all $100,500 of taxable income is conversion.
    const [income, conversion] = Array.from(bars[0].children) as HTMLElement[];
    expect(conversion.style.height).toBe(`${(100500 / 130000) * 100}%`);
    expect(income.style.height).toBe("0%");
    // At 67 nothing is converted and the bar is $26,500 of other income.
    const [laterIncome, laterConversion] = Array.from(bars[12].children) as HTMLElement[];
    expect(laterConversion.style.height).toBe("0%");
    expect(laterIncome.style.height).toBe(`${(26500 / 130000) * 100}%`);
  });

  it("draws the bracket lines that fall on the chart", () => {
    render(<HeroWindowTimeline />);
    expect(screen.getByText("10% bracket ends")).toBeInTheDocument();
    expect(screen.getByText("12% bracket ends")).toBeInTheDocument();
    expect(screen.queryByText("22% bracket ends")).not.toBeInTheDocument();
  });

  it("switches household when a situation is picked", async () => {
    render(<HeroWindowTimeline />);
    fireEvent.click(screen.getByRole("button", { name: "Career break" }));

    expect(screen.getByRole("button", { name: "Career break" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(
      await screen.findByText(
        dollars(situationResults["career-break"].estimated_lifetime_tax_savings)
      )
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /converts between ages 44 and 45/ })
    ).toBeInTheDocument();
    // A last age one year after the first would print on top of it, so only 44 shows.
    expect(screen.getByText("44")).toBeInTheDocument();
    expect(screen.queryByText("45")).not.toBeInTheDocument();
  });

  it("links to the calculator and the example", () => {
    render(<HeroWindowTimeline />);
    expect(screen.getByRole("link", { name: "Try your own numbers" })).toHaveAttribute(
      "href",
      "/calculator"
    );
    expect(screen.getByRole("link", { name: "See an example" })).toHaveAttribute("href", "/demo");
  });
});
