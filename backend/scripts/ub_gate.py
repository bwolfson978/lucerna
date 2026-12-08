"""The ub-mode gate: run crapper and dryer over an area of the repo and fail unless what
they find matches ub-baseline.json.

Run from anywhere:  python backend/scripts/ub_gate.py backend
                    python backend/scripts/ub_gate.py frontend ui mcp-views typescript

The baseline lists every function that scored CRAP 10 or more, and every pair of files
with duplicates at 0.8 or more, when the gate arrived. New code has to come in under the
bar, so it never gets a line. A line's number may only go down: when a function
improves, lower it, and when it drops under 10 or goes away, remove it. The gate fails
on any difference between the list and the code, in either direction, and says which.

The backend area reads coverage from the last test run instead of running the suite
again, so run the tests first with ``--cov-report=lcov:coverage/lcov.info``.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "ub-baseline.json"
BAR = 10


@dataclass(frozen=True)
class Area:
    cwd: str
    crapper: tuple[str, ...] | None = None
    dryer: tuple[str, ...] | None = None
    needs: str | None = None  # a file under cwd that has to exist first
    how: str = ""  # how to make it


AREAS = {
    "backend": Area(
        "backend",
        crapper=("--use-existing-coverage", "app"),
        dryer=("app",),
        needs="coverage/lcov.info",
        how="python -m pytest tests/ --cov=app --cov-report=lcov:coverage/lcov.info",
    ),
    "frontend": Area("frontend", crapper=("src",)),
    # No tests of their own (the frontend's cover them), so complexity is the score.
    "ui": Area(".", crapper=("--no-coverage", "ui/src")),
    "mcp-views": Area(".", crapper=("--no-coverage", "mcp-views/src")),
    "typescript": Area(".", dryer=("frontend/src", "ui/src", "mcp-views/src")),
}

_STRING = r'"((?:[^"\\]|\\.)*)"'
_CRAP_ENTRY = re.compile(
    rf"\{{:name {_STRING}, :namespace {_STRING}, :complexity (\d+), :coverage \S+, :crap (\S+)\}}"
)
_DUPLICATE = re.compile(rf":left \{{:file {_STRING}.*?:right \{{:file {_STRING}", re.DOTALL)


class CannotRun(Exception):
    pass


def read_crap(report: str) -> dict[str, float]:
    """Each function's score, to one decimal place. Functions that share a name are held
    to the worst one."""
    scores: dict[str, float] = {}
    for name, namespace, complexity, crap in _CRAP_ENTRY.findall(report):
        score = round(float(complexity if crap == "nil" else crap), 1)
        key = f"{namespace}.{name}"
        scores[key] = max(score, scores.get(key, 0.0))
    return scores


def read_duplicates(report: str) -> dict[str, int]:
    """How many duplicates each pair of files has."""
    return dict(Counter(" | ".join(sorted(pair)) for pair in _DUPLICATE.findall(report)))


def crap_problems(scores: dict[str, float], accepted: dict[str, float]) -> list[str]:
    over = {key: score for key, score in scores.items() if score >= BAR}
    problems = [
        f"{key} scores {score:g}, and new code has to score under {BAR}."
        for key, score in over.items()
        if key not in accepted
    ]
    for key, was in accepted.items():
        now = over.get(key)
        if now is None:
            problems.append(f"{key} is no longer at {BAR} or more. Remove it from the baseline.")
        elif now > was:
            problems.append(f"{key} went from {was:g} to {now:g}. Old code may not get worse.")
        elif now < was:
            problems.append(f"{key} improved from {was:g} to {now:g}. Lower it in the baseline.")
    return problems


def duplicate_problems(found: dict[str, int], accepted: dict[str, int]) -> list[str]:
    problems = []
    for pair in sorted(set(found) | set(accepted)):
        now, was = found.get(pair, 0), accepted.get(pair, 0)
        if now != was:
            files = " and ".join(dict.fromkeys(pair.split(" | ")))  # one file is named once
            fix = "Remove the new one." if now > was else "Lower it in the baseline."
            plural = "" if now == 1 else "s"
            problems.append(f"{files}: {now} duplicate{plural} where the baseline has {was}. {fix}")
    return problems


def run_tool(tool: str, args: tuple[str, ...], cwd: Path) -> str:
    """Run crapper or dryer in cwd and return the report it wrote."""
    try:
        done = subprocess.run([tool, *args], cwd=cwd, capture_output=True, text=True)
    except FileNotFoundError:
        raise CannotRun(f"{tool} is not installed. Run the setup-lucerna skill.") from None
    if done.returncode != 0:
        raise CannotRun(f"{tool} exited {done.returncode} in {cwd}:\n{done.stdout}{done.stderr}")
    name = "crap.edn" if tool == "crapper" else "dry.edn"
    return (cwd / ".metrics" / name).read_text()


def check_area(name: str, root: Path, baseline: dict) -> list[str]:
    area = AREAS[name]
    cwd = root / area.cwd
    if area.needs and not (cwd / area.needs).is_file():
        raise CannotRun(f"{area.cwd}/{area.needs} is missing. In {area.cwd}/, run: {area.how}")
    accepted = baseline.get(name, {})
    problems = []
    if area.crapper:
        scores = read_crap(run_tool("crapper", area.crapper, cwd))
        problems += crap_problems(scores, accepted.get("crap", {}))
    if area.dryer:
        found = read_duplicates(run_tool("dryer", ("--threshold", "0.8", *area.dryer), cwd))
        problems += duplicate_problems(found, accepted.get("duplicates", {}))
    return problems


def report(name: str, problems: list[str]) -> bool:
    """Print an area's result. True when it has problems."""
    print(f"{name}: {'ok' if not problems else f'{len(problems)} to fix'}")
    for problem in sorted(problems):
        print(f"  {problem}")
    return bool(problems)


def main(argv: list[str], root: Path = ROOT) -> int:
    if not argv or set(argv) - set(AREAS):
        print(f"usage: ub_gate.py AREA...   (areas: {', '.join(AREAS)})")
        return 2
    baseline = json.loads((root / BASELINE.name).read_text())
    failed = False
    try:
        for name in argv:
            failed |= report(name, check_area(name, root, baseline))
    except CannotRun as error:
        print(f"Could not run the gate. {error}")
        return 2
    if failed:
        print(
            f'\nThe baseline is {BASELINE.name}. See "Engineering discipline (ub-mode)" in AGENTS.md.'
        )
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
