import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { RmdImpactChart } from "../RmdImpactChart";
import { TooltipProvider } from "@/components/ui/tooltip";
import { sampleOptimizationResult } from "@/test/fixtures/optimization-result";
import type { OptimizationResult, RmdProjection, RmdSummary } from "@/lib/types";

function projection(amounts: number[]): RmdProjection {
  return {
    rmd_start_age: 73,
    rmd_start_year: 2040,
    yearly_detail: amounts.map((rmd_amount, i) => ({
      year: 2040 + i,
      age: 73 + i,
      trad_balance_start: rmd_amount * 26,
      rmd_amount,
      actual_distribution: rmd_amount,
      tax_on_distribution: rmd_amount * 0.22,
      effective_rate: 0.22,
    })),
    total_rmd_taxes: amounts.reduce((sum, a) => sum + a * 0.22, 0),
    peak_rmd_amount: Math.max(...amounts),
    peak_rmd_year: 2040 + amounts.indexOf(Math.max(...amounts)),
  };
}

function resultWith(rmdSummary: RmdSummary | null): OptimizationResult {
  return {
    ...sampleOptimizationResult,
    rmd_projection: projection([30_000, 32_000]),
    rmd_projection_no_conversion: projection([40_000, 44_000]),
    reasoning_trace: { ...sampleOptimizationResult.reasoning_trace, rmd_summary: rmdSummary },
  };
}

function show(result: OptimizationResult) {
  render(
    <TooltipProvider>
      <RmdImpactChart result={result} />
    </TooltipProvider>
  );
}

describe("RmdImpactChart", () => {
  it("shows the tax the plan saves on required withdrawals", () => {
    show(resultWith({ rmd_tax_savings: 12_345, explanation: "" }));
    expect(screen.getByText("Tax savings on withdrawals")).toBeInTheDocument();
    expect(screen.getByText("$12,345")).toBeInTheDocument();
  });

  it("leaves the savings out when the server sends none", () => {
    // The server leaves rmd_tax_savings out when it has only one projection to go on.
    show(resultWith({ explanation: "" }));
    expect(screen.getByText("Peak withdrawal without conversions")).toBeInTheDocument();
    expect(screen.queryByText("Tax savings on withdrawals")).toBeNull();
  });

  it("leaves the savings out when there is no summary", () => {
    show(resultWith(null));
    expect(screen.queryByText("Tax savings on withdrawals")).toBeNull();
  });
});
