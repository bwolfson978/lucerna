"""Every tax figure the engine uses for one tax year, from one file.

Each tax year has one file, ``backend/data/rules/<year>.json``: federal and
state brackets and deductions, the 65+ deductions, the Social Security
thresholds, Medicare IRMAA tiers and the ACA poverty line and percentages.
``TaxRules`` checks a file's shape when it loads, so a bad edit stops the
backend at startup instead of producing wrong numbers.

The engine uses the newest year's file (``RULES``). Amounts are in today's
dollars (see ``app.engine.inflation``), so the newest figures stand for every
later year of a plan. Adding a year means adding its file; nothing in code
names a year. A rules file for the next year goes in once that year begins,
since conversions made before then are taxed under the current year's rules.

This module only reads data: it imports nothing from the rest of the engine
but its types.
"""

from datetime import date
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.engine.types import FilingStatus, ScenarioInput

__all__ = [
    "RULES_DIR",
    "Bracket",
    "TaxRules",
    "load_rules",
    "newest_rules_file",
    "plan_rules",
    "rules_for",
]

RULES_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "rules"

# A dollar amount as written in the file: whole dollars stay ints, so results
# that quote one (the get_tax_brackets tool) read as they always have. "inf"
# marks a bracket or tier with no top.
Amount = int | float
ByStatus = dict[FilingStatus, Amount]


class _Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Bracket(_Rules):
    min: Amount
    max: Amount
    rate: float = Field(ge=0, lt=1)


def _check_brackets(where: str, by_status: dict[FilingStatus, list[Bracket]]) -> None:
    for status, brackets in by_status.items():
        if not brackets or brackets[0].min != 0:
            raise ValueError(f"{where} {status}: brackets must start at 0")
        if any(a.max != b.min for a, b in zip(brackets, brackets[1:], strict=False)):
            raise ValueError(f"{where} {status}: each bracket must start where the last ends")
        if any(a.rate > b.rate for a, b in zip(brackets, brackets[1:], strict=False)):
            raise ValueError(f"{where} {status}: rates must not fall")
        if brackets[-1].max != float("inf"):
            raise ValueError(f'{where} {status}: the top bracket\'s max must be "inf"')


def _both_statuses(where: str, by_status: dict | None) -> None:
    if by_status is not None and set(by_status) != set(FilingStatus):
        raise ValueError(f"{where} needs single and married_filing_jointly")


class SeniorDeduction(_Rules):
    """The 2025 law's senior deduction: per person 65+, cut by a share of MAGI over a start."""

    amount: Amount
    first_year: int
    last_year: int
    phaseout_rate: float
    phaseout_start: ByStatus

    def applies_in(self, year: int) -> bool:
        return self.first_year <= year <= self.last_year


class FederalRules(_Rules):
    standard_deduction: ByStatus
    brackets: dict[FilingStatus, list[Bracket]]
    # Added to the standard deduction for each person 65 or older
    additional_deduction_65: ByStatus
    senior_deduction: SeniorDeduction
    # Provisional income where 50% and then 85% of benefits become taxable (fixed in law)
    social_security_thresholds: dict[FilingStatus, tuple[Amount, Amount]]

    @model_validator(mode="after")
    def _complete(self):
        for name in ("standard_deduction", "brackets", "additional_deduction_65"):
            _both_statuses(f"federal.{name}", getattr(self, name))
        _both_statuses("federal.social_security_thresholds", self.social_security_thresholds)
        _check_brackets("federal.brackets", self.brackets)
        return self


class IrmaaTier(_Rules):
    """Annual Part B and Part D surcharge per person on Medicare, up to a MAGI:
    12 times the monthly Part B amount above the standard premium plus the Part D amount."""

    single_max: Amount
    mfj_max: Amount
    annual_per_person: float


class IrmaaRules(_Rules):
    tiers: list[IrmaaTier] = Field(min_length=2)

    @model_validator(mode="after")
    def _ascending(self):
        for key in ("single_max", "mfj_max"):
            tops = [getattr(t, key) for t in self.tiers]
            if tops != sorted(tops) or tops[-1] != float("inf"):
                raise ValueError(f'irmaa.tiers {key}: must rise and end at "inf"')
        return self


class PovertyLine(_Rules):
    first_person: Amount
    each_additional_person: Amount


class ApplicablePercentage(_Rules):
    """Share of income a household pays toward the benchmark plan, rising linearly
    from ``start`` to ``end`` across a band of income as a percent of the poverty line."""

    from_percent_of_poverty: float
    to_percent_of_poverty: float
    start: float
    end: float


class AcaRules(_Rules):
    poverty_line: PovertyLine
    applicable_percentages: list[ApplicablePercentage] = Field(min_length=1)


AgeAmount = Amount | dict[FilingStatus, Amount | None] | None


class RetirementTier(_Rules):
    min_age: Amount
    # None: no limit. Per filing status when it differs.
    amount: AgeAmount


class RetirementIncome(_Rules):
    """A state's exemption for IRA and 401(k) money (see ``state_tax.retirement_exclusion``)."""

    tiers: list[RetirementTier] = Field(min_length=1)
    # True when the state adjusts the amounts for inflation each year
    indexed: bool
    # The exclusion shrinks to nothing as federal AGI goes from start to end
    phaseout: dict[FilingStatus, tuple[Amount, Amount]] | None = None
    summary: str
    note: str | None = None
    sources: list[str] = Field(min_length=1)


class StateRules(_Rules):
    name: str
    has_income_tax: bool
    tax_type: str | None = None
    standard_deduction: dict[FilingStatus, Amount] | None = None
    brackets: dict[FilingStatus, list[Bracket]] | None = None
    retirement_income: RetirementIncome | None = None
    # States that tax some Social Security. Their own exemptions aren't
    # modeled: benefits are taxed in full there.
    taxes_social_security: bool = False
    notes: str | None = None

    @model_validator(mode="after")
    def _complete(self):
        if self.has_income_tax:
            _both_statuses(f"{self.name} standard_deduction", self.standard_deduction or {})
            _both_statuses(f"{self.name} brackets", self.brackets or {})
            _check_brackets(f"{self.name} brackets", self.brackets)
        return self


class Metadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    tax_year: int
    last_updated: date
    primary_source: str
    primary_source_url: str
    federal_source: str
    irmaa_source: str
    aca_source: str
    notes: str
    retirement_income_notes: str


class TaxRules(_Rules):
    metadata: Metadata
    federal: FederalRules
    irmaa: IrmaaRules
    aca: AcaRules
    states: dict[Annotated[str, Field(pattern=r"^[A-Z]{2}$")], StateRules]

    @property
    def year(self) -> int:
        return self.metadata.tax_year


def load_rules(path: Path) -> TaxRules:
    """Read and check one year's rules. Its file name must be its tax year."""
    rules = TaxRules.model_validate_json(path.read_text())
    if path.stem != str(rules.year):
        raise ValueError(f"{path.name} holds tax year {rules.year}")
    return rules


def _rules_files(directory: Path) -> list[Path]:
    files = sorted(
        (p for p in directory.glob("*.json") if p.stem.isdigit()), key=lambda p: int(p.stem)
    )
    if not files:
        raise RuntimeError(f"No tax rules in {directory}")
    return files


def newest_rules_file(directory: Path = RULES_DIR) -> Path:
    return _rules_files(directory)[-1]


def load_all_rules(directory: Path = RULES_DIR) -> dict[int, TaxRules]:
    return {int(p.stem): load_rules(p) for p in _rules_files(directory)}


_BY_YEAR = load_all_rules()


def rules_for(year: int) -> TaxRules:
    """The rules a plan starting in ``year`` uses for every year it covers.

    That year's file, or else the newest one before it (or the first, for a year
    before any file). Amounts are in today's dollars, so a plan's first year's
    figures stand for its later years too.
    """
    return _BY_YEAR[max((y for y in _BY_YEAR if y <= year), default=min(_BY_YEAR))]


def plan_rules(scenario: ScenarioInput) -> TaxRules:
    """The rules for ``scenario``: those of its first year (see ``rules_for``)."""
    return rules_for(scenario.timeline[0].year)
