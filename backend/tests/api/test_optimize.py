"""Tests for the /api/optimize endpoint."""

from app.tools.draft import ScenarioDraft, build_scenario_input, sync_timeline


def a_ready_draft(**changes) -> ScenarioDraft:
    values = dict(
        birth_year=1960,
        birth_month=6,
        filing_status="single",
        current_income=40000,
        traditional_balance=400000,
        retirement_age=67,
        planning_horizon_age=70,
    )
    draft = ScenarioDraft(**{**values, **changes})
    sync_timeline(draft, None, 2026)
    return draft


async def test_optimize_valid_input(async_client, sample_single_input):
    """POST /api/optimize with valid inputs should return 200."""
    response = await async_client.post(
        "/api/optimize", json=sample_single_input().model_dump(mode="json")
    )
    assert response.status_code == 200
    data = response.json()
    assert "yearly_conversions" in data
    assert "estimated_lifetime_tax_savings" in data


async def test_optimize_missing_fields(async_client):
    """POST /api/optimize with empty body should return 422 validation error."""
    response = await async_client.post("/api/optimize", json={})
    assert response.status_code == 422


async def test_optimize_sends_the_cards_display_data(async_client, sample_single_input):
    """The web app shows results from the server's display data, the same the MCP App
    Views get, and doesn't receive the (megabytes) conversion curve."""
    data = (
        await async_client.post("/api/optimize", json=sample_single_input().model_dump(mode="json"))
    ).json()
    card, view = data["display"]["card"], data["display"]["view"]
    assert card["total_conversion"] == round(data["total_conversion"])
    assert card["total_tax_on_conversions"] == round(data["total_tax_on_conversions"])
    assert len(view["bracket_fill"]["years"]) == len(data["input"]["timeline"])
    # Each year's tax adds up to the total, give or take rounding.
    years = view["bracket_fill"]["years"]
    assert abs(sum(y["tax"] for y in years) - card["total_tax_on_conversions"]) <= len(years)
    assert len(view["curve"]["points"]) >= 2
    assert data["conversion_curve"] == []


async def test_a_draft_runs_as_the_engine_input_the_server_builds_from_it(async_client):
    """The web app sends the draft the form holds. The server applies the draft's rules
    and returns the input it ran, which the web app keeps to save the scenario."""
    draft = a_ready_draft(roth_balance=None, investment_return_pct=None)
    response = await async_client.post("/api/optimize/draft", json=draft.model_dump(mode="json"))
    assert response.status_code == 200
    data = response.json()
    assert data["input"] == build_scenario_input(draft).model_dump(mode="json")
    assert data["input"]["roth_ira_balance"] == 0
    assert data["input"]["annual_growth_rate"] == 0.07
    assert data["display"]["card"]["total_conversion"] == round(data["total_conversion"])


async def test_a_draft_that_is_not_ready_is_refused_with_the_reason(async_client):
    pension = dict(kind="pension", monthly_amount=1000, start_age=70, end_age=68)
    draft = a_ready_draft(traditional_balance=None, income_sources=[pension])
    response = await async_client.post("/api/optimize/draft", json=draft.model_dump(mode="json"))
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "missing traditional_balance" in detail
    assert "income source 'Pension' ends before it starts" in detail
