import asyncio

from fastapi import APIRouter, HTTPException

from app.engine.optimizer import optimize
from app.engine.types import OptimizationResult, ScenarioInput
from app.tools import core
from app.tools.draft import ScenarioDraft
from app.tools.outputs import ResultDisplay
from app.tools.views import browser_result

router = APIRouter()


class OptimizeResponse(OptimizationResult):
    """The engine result plus what the result card and results page show for it
    (app/tools/views.py result_display), so the web app doesn't rebuild that itself."""

    display: ResultDisplay


@router.post("/optimize", response_model=OptimizeResponse)
async def run_optimize(scenario: ScenarioInput):
    """Run the multi-year Roth conversion optimizer."""
    result = await asyncio.to_thread(optimize, scenario)
    return browser_result(result, core.result_id_for(scenario))


@router.post("/optimize/draft", response_model=OptimizeResponse)
async def run_draft(draft: ScenarioDraft):
    """Run the scenario the web app's form holds. The draft's rules (what is required,
    the defaults, how its values become engine input) are applied here and nowhere in
    the browser; the response's ``input`` is the engine input that ran."""
    try:
        scenario, result = await asyncio.to_thread(core.run_draft, draft)
    except core.ToolError as err:
        raise HTTPException(status_code=422, detail=str(err)) from err
    return browser_result(result, core.result_id_for(scenario))
