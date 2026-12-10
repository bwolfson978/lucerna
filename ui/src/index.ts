// Display-only components: plain data and callbacks in, no app context, data
// fetching, analytics or framework imports. Safe to render in the web app and inside
// MCP App Views.
export { cn } from "./cn";
export { BRACKET_COLORS, CHART_COLORS, PALETTE } from "./colors";
export {
  formatAxisCurrency,
  formatCompactCurrency,
  formatCurrency,
  formatSavings,
  formatTableCurrency,
} from "./format";
export {
  incomeSourceAges,
  incomeSourceLabel,
  withMonthlyAmount,
  yearlyAmount,
  type IncomeKind,
  type IncomeSource,
  type StoredIncomeSource,
} from "./income";
export { FILING_STATUS_OPTIONS, STATE_OPTIONS, filingStatusLabel, stateName } from "./options";
export { usePrefersReducedMotion } from "./charts/primitives";
export { useContainerWidth, useScrollFade, useViewportHeight } from "./charts/hooks";
export { Stat } from "./Stat";
export { ConversionStrip, type ConversionYear } from "./ConversionStrip";
export { MetricCard } from "./MetricCard";
export {
  ResultCard,
  isResultCardData,
  isResultDetails,
  type ResultCardData,
  type ResultCardSelection,
  type ResultDetails,
} from "./ResultCard";
export { ConversionSlider, savingsGlow, type SliderSavingsPoint } from "./ConversionSlider";
export { MostSavingsNote } from "./MostSavingsNote";
export {
  federalTax,
  isConversionCurveData,
  sampleCurve,
  type ConversionCurveData,
  type CurveSample,
} from "./curve";
export {
  resultAtTotal,
  stableChartMax,
  useResultSlider,
  type ResultAtTotal,
} from "./useResultSlider";
export { computeSnapThreshold, maybeSnap } from "./snap";
export {
  BracketChart,
  barTop,
  bracketLegend,
  type BracketChartLayout,
  type BracketChartYear,
  type BracketLegendItem,
  type TaxBracket,
} from "./BracketChart";
export {
  BracketFillChart,
  bracketChartYears,
  isBracketFillData,
  type BracketFillData,
} from "./BracketFillChart";
export {
  PaidVsAvoided,
  ScenarioCompareCard,
  isScenarioCompareData,
  type ScenarioCompareData,
  type TaxBreakdown,
} from "./ScenarioCompareCard";
export {
  ROW_FIELDS,
  ScenarioSummary,
  fieldPhrase,
  isScenarioSummaryData,
  type FilingStatus,
  type ScenarioSummaryData,
  type ScenarioValues,
} from "./ScenarioSummary";
// How each scenario field is shown and a new draft, generated from the backend's models.
export { NEW_SCENARIO_DRAFT, SCENARIO_FIELDS, type FieldDescription } from "./fields.gen";
// Types generated from the backend's models (shared/schema/lucerna.schema.json).
export type {
  AcaSubsidyDetail,
  AgentEvent,
  DoneEvent,
  ErrorEvent,
  McpToolResult,
  PartEvent,
  BracketFillResult,
  ConversionCurvePoint,
  ConversionPreferences,
  ConversionTaxSource,
  HealthcareInput,
  IrmaaProjection,
  IrmaaYearDetail,
  OptimizationResult,
  PlanYear,
  ReasoningTrace,
  RmdProjection,
  RmdSummary,
  ResultEvent,
  RmdYearDetail,
  ScenarioComparison,
  ScenarioDraft,
  ScenarioInput,
  TimelineChartRow,
  YearDetail,
} from "./schema.gen";
export { RUN_MESSAGE, applyWhatIfMessage } from "./messages";
export { Steps, type Step } from "./Steps";
export { IconTile, type IconGlyph, type IconSeal } from "./IconTile";
