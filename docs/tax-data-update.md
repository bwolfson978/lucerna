# Yearly tax rules update

Every tax figure the engine uses for a year lives in one file, `backend/data/rules/<year>.json`: federal and state brackets and standard deductions, the 65+ deductions, the Social Security thresholds, Medicare IRMAA tiers, and the ACA poverty line and applicable percentages. `TaxRules` in `backend/app/engine/rules.py` checks the file when the backend starts, and the engine, the tool results, the MCP instructions and the `get_tax_brackets` tool all read it from there. Nothing in code names a year.

A plan uses the file for the year it starts in, or the newest one before it (`rules_for` in `app/engine/rules.py`), and every engine function takes those rules as a parameter. Amounts are in today's dollars (see `app/engine/inflation.py`), so the first year's figures stand for every later year of the plan.

## When

Add next year's file as soon as its figures are out. Plans starting this year keep this year's rules; plans start using the new file on January 1.

| What | Where it comes from | Published |
| --- | --- | --- |
| Federal brackets, standard deduction, 65+ additional deduction | IRS Revenue Procedure for the year | October or November before |
| IRMAA tiers and surcharges | CMS "Medicare Parts B and D premiums" fact sheet | November before |
| ACA applicable percentages | IRS Revenue Procedure (Rev. Proc. 2025-25 for 2026) | Summer before |
| ACA poverty line | HHS poverty guidelines. Coverage in year Y uses the guidelines published in January of Y - 1 | January |
| State brackets and deductions | [Tax Foundation](https://taxfoundation.org/data/all/state/state-income-tax-rates/) table and XLSX, checked against state revenue departments | January or February |
| State retirement income exemptions | Each state's revenue department (sources are in each state's `retirement_income.sources`) | Varies |

The Social Security thresholds and the senior deduction ($6,000, 2025 to 2028) are fixed in law; carry them over unless the law changes. Which states index their brackets is in `backend/data/state_inflation_indexing.json`.

State figures often arrive late. It is fine to merge the year's file with the new federal, IRMAA and ACA figures and last year's state figures, note that in `metadata.notes`, and update the states in a later PR.

## Steps

From `backend/`, after `source ../.agents/skills/setup-lucerna/scripts/env.sh`:

1. **Start the file** from the newest one, with the year and date bumped:

   ```bash
   python -m scripts.update_state_tax_data --year 2027 --scaffold-only
   ```

2. **Edit `data/rules/2027.json`** with the new figures from the table above, and update the `metadata` sources (`federal_source`, `irmaa_source`, `aca_source`, `primary_source_url`). For states, the Tax Foundation XLSX is the quickest source: `python -m scripts.update_state_tax_data --year 2027` tries to download it and prints its layout.

3. **Check it.** This loads the file through `TaxRules` (it stops on any gap between brackets, a falling rate, a missing filing status, a misspelled key, a rate written as a percent) and lists large changes from last year: a top rate that moved more than a point, a state that changed between flat and progressive, a state added or missing.

   ```bash
   python -m scripts.update_state_tax_data --year 2027 --validate data/rules/2027.json
   ```

4. **Run the tests.** Some tests assert figures or results for a scenario that move with the new figures. Update those expected values in the same PR, and say in it what moved and why.

5. **Show the effect.** Put the headline results for the demo and a few saved test scenarios, before and after, in the PR.

## File shape

```json
{
  "metadata": {
    "tax_year": 2026,
    "last_updated": "2026-04-09",
    "federal_source": "IRS Revenue Procedure 2025-32",
    "irmaa_source": "...", "aca_source": "...",
    "primary_source": "Tax Foundation - ...", "primary_source_url": "https://...",
    "notes": "...", "retirement_income_notes": "..."
  },
  "federal": {
    "standard_deduction": { "single": 16100, "married_filing_jointly": 32200 },
    "brackets": { "single": [ { "min": 0, "max": 12400, "rate": 0.10 }, "...", { "min": 640600, "max": "inf", "rate": 0.37 } ], "married_filing_jointly": [ "..." ] },
    "additional_deduction_65": { "single": 2050, "married_filing_jointly": 1650 },
    "senior_deduction": { "amount": 6000, "first_year": 2025, "last_year": 2028, "phaseout_rate": 0.06, "phaseout_start": { "single": 75000, "married_filing_jointly": 150000 } },
    "social_security_thresholds": { "single": [25000, 34000], "married_filing_jointly": [32000, 44000] }
  },
  "irmaa": { "tiers": [ { "single_max": 109000, "mfj_max": 218000, "annual_per_person": 0.0 }, "...", { "single_max": "inf", "mfj_max": "inf", "annual_per_person": 6936.0 } ] },
  "aca": {
    "poverty_line": { "first_person": 15650, "each_additional_person": 5500 },
    "applicable_percentages": [ { "from_percent_of_poverty": 100, "to_percent_of_poverty": 150, "start": 0.021, "end": 0.0419 }, "..." ]
  },
  "states": {
    "CA": { "name": "California", "has_income_tax": true, "tax_type": "progressive", "standard_deduction": { "...": 0 }, "brackets": { "...": [] }, "retirement_income": null },
    "CO": { "name": "Colorado", "taxes_social_security": true, "...": "..." },
    "TX": { "name": "Texas", "has_income_tax": false }
  }
}
```

Conventions:
- Brackets are on taxable income (after the standard deduction). The top bracket's `max` and the top IRMAA tier are the string `"inf"`.
- Rates are decimals (0.05, not 5).
- An IRMAA tier's `annual_per_person` is 12 times the monthly Part B amount above the standard premium plus the Part D amount.
- `taxes_social_security` marks the states that tax some benefits; their own exemptions are not modeled.
- A state's `retirement_income` rule is described in `app/engine/state_tax.py` above `retirement_exclusion`.

## Troubleshooting

**The backend won't start after an edit**: the error names the field `TaxRules` rejected. `python -m scripts.update_data --validate` prints the same for every data file.

**Tax Foundation changed their XLSX format**: download it by hand, use `--scaffold-only`, and edit the file by cross-referencing the spreadsheet.

**A state passed mid-year legislation**: edit the file, add a note in the state's `notes`, and bump `metadata.last_updated`.
