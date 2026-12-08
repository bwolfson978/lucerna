"""The ub-mode gate: crapper and dryer run over the repo in CI, and what they find has
to match ub-baseline.json, the list of functions and duplicates that were over the bar
when the gate arrived. These tests run the gate the way CI does, with stand-ins for the
two tools that write the report files the real ones write."""

import json
from pathlib import Path

import pytest

from scripts import ub_gate

CRAP_REPORT = """{:entries [
  {:name "tidy", :namespace "app.engine.tax", :complexity 3, :coverage 100.0, :crap 3.0}
  {:name "tangled", :namespace "app.engine.tax", :complexity 12, :coverage 90.0, :crap 12.1}
]}
"""
NO_DUPLICATES = "{:candidates [\n]}\n"
ONE_DUPLICATE = """{:candidates [
 {:score 0.84
  :language "python"
  :left {:file "app/b.py", :start-line 9, :end-line 14}
  :right {:file "app/a.py", :start-line 2, :end-line 7}
  :left-nodes 81
  :right-nodes 80}
]}
"""


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A checkout with a backend that has coverage, and tools that write `reports`."""
    (tmp_path / "backend" / "coverage").mkdir(parents=True)
    (tmp_path / "backend" / "coverage" / "lcov.info").write_text("")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool, report in (("crapper", "crap.edn"), ("dryer", "dry.edn")):
        script = bin_dir / tool
        script.write_text(
            f'#!/bin/sh\nmkdir -p .metrics\ncp "{tmp_path}/{report}" .metrics/{report}\n'
        )
        script.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir), prepend=":")
    return tmp_path


def check(repo: Path, crap: str, duplicates: str, baseline: dict, capsys) -> tuple[int, str]:
    (repo / "crap.edn").write_text(crap)
    (repo / "dry.edn").write_text(duplicates)
    (repo / "ub-baseline.json").write_text(json.dumps({"backend": baseline}))
    status = ub_gate.main(["backend"], root=repo)
    return status, capsys.readouterr().out


def test_passes_when_the_code_and_the_baseline_agree(repo, capsys):
    baseline = {"crap": {"app.engine.tax.tangled": 12.1}, "duplicates": {}}
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, baseline, capsys)
    assert (status, out) == (0, "backend: ok\n")


def test_a_new_function_over_the_bar_fails(repo, capsys):
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, {"crap": {}, "duplicates": {}}, capsys)
    assert status == 1
    assert out.startswith("backend: 1 to fix\n")
    assert "app.engine.tax.tangled scores 12.1" in out
    assert "tidy" not in out


def test_the_bar_is_under_ten_so_exactly_ten_fails(repo, capsys):
    report = '{:entries [\n  {:name "f", :namespace "m", :complexity 10, :coverage 100.0, :crap 10.0}\n]}\n'
    status, out = check(repo, report, NO_DUPLICATES, {"crap": {}, "duplicates": {}}, capsys)
    assert status == 1
    assert "m.f scores 10" in out


def test_scores_are_compared_to_one_decimal_place(repo, capsys):
    report = CRAP_REPORT.replace(":crap 12.1}", ":crap 12.1493}")
    baseline = {"crap": {"app.engine.tax.tangled": 12.1}, "duplicates": {}}
    status, out = check(repo, report, NO_DUPLICATES, baseline, capsys)
    assert status == 0, out


def test_an_old_function_that_got_worse_fails(repo, capsys):
    baseline = {"crap": {"app.engine.tax.tangled": 11.0}, "duplicates": {}}
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, baseline, capsys)
    assert status == 1
    assert "app.engine.tax.tangled went from 11 to 12.1" in out


def test_an_old_function_that_got_better_has_to_be_recorded(repo, capsys):
    baseline = {"crap": {"app.engine.tax.tangled": 15.0}, "duplicates": {}}
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, baseline, capsys)
    assert status == 1
    assert "app.engine.tax.tangled improved from 15 to 12.1" in out


def test_a_function_that_left_the_list_has_to_be_removed_from_it(repo, capsys):
    baseline = {
        "crap": {"app.engine.tax.tangled": 12.1, "app.engine.tax.tidy": 14.0, "app.gone.f": 11.0},
        "duplicates": {},
    }
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, baseline, capsys)
    assert status == 1
    assert "app.engine.tax.tidy is no longer at 10 or more" in out
    assert "app.gone.f is no longer at 10 or more" in out


def test_without_coverage_the_score_is_the_complexity(repo, capsys):
    report = '{:entries [\n  {:name "Card", :namespace "Card", :complexity 24, :coverage nil, :crap nil}\n]}\n'
    status, out = check(repo, report, NO_DUPLICATES, {"crap": {}, "duplicates": {}}, capsys)
    assert status == 1
    assert "Card.Card scores 24" in out


def test_two_functions_with_one_name_are_held_to_the_worse_score(repo, capsys):
    report = (
        '{:entries [\n  {:name "f", :namespace "m", :complexity 11, :coverage 100.0, :crap 11.0}\n'
        '  {:name "f", :namespace "m", :complexity 2, :coverage 100.0, :crap 2.0}\n]}\n'
    )
    baseline = {"crap": {"m.f": 11.0}, "duplicates": {}}
    status, out = check(repo, report, NO_DUPLICATES, baseline, capsys)
    assert status == 0, out


def test_a_new_duplicate_fails(repo, capsys):
    baseline = {"crap": {"app.engine.tax.tangled": 12.1}, "duplicates": {}}
    status, out = check(repo, CRAP_REPORT, ONE_DUPLICATE, baseline, capsys)
    assert status == 1
    assert "app/a.py and app/b.py: 1 duplicate where the baseline has 0" in out


def test_a_duplicate_in_the_baseline_passes_and_a_removed_one_has_to_be_recorded(repo, capsys):
    crap = {"app.engine.tax.tangled": 12.1}
    status, out = check(
        repo,
        CRAP_REPORT,
        ONE_DUPLICATE,
        {"crap": crap, "duplicates": {"app/a.py | app/b.py": 1}},
        capsys,
    )
    assert status == 0, out
    status, out = check(
        repo,
        CRAP_REPORT,
        NO_DUPLICATES,
        {"crap": crap, "duplicates": {"app/a.py | app/b.py": 1}},
        capsys,
    )
    assert status == 1
    assert "app/a.py and app/b.py: 0 duplicates where the baseline has 1" in out


def test_duplicates_inside_one_file_name_the_file_once(repo, capsys):
    twins = ONE_DUPLICATE.replace("app/b.py", "app/a.py")
    baseline = {"crap": {"app.engine.tax.tangled": 12.1}, "duplicates": {}}
    status, out = check(repo, CRAP_REPORT, twins, baseline, capsys)
    assert status == 1
    assert "  app/a.py: 1 duplicate where the baseline has 0" in out


def test_the_backend_needs_coverage_from_a_test_run_first(repo, capsys):
    (repo / "backend" / "coverage" / "lcov.info").unlink()
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, {"crap": {}, "duplicates": {}}, capsys)
    assert status == 2
    assert "--cov-report=lcov:coverage/lcov.info" in out


def test_a_tool_that_fails_stops_the_gate(repo, capsys):
    (repo / "bin" / "crapper").write_text("#!/bin/sh\necho boom >&2\nexit 3\n")
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, {"crap": {}, "duplicates": {}}, capsys)
    assert status == 2
    assert "crapper exited 3" in out
    assert "\nboom\n" in out, "the tool's own words are shown as it printed them"


def test_a_tool_that_is_not_installed_says_how_to_get_it(repo, capsys, monkeypatch):
    (repo / "bin" / "crapper").unlink()
    monkeypatch.setenv("PATH", str(repo / "bin"))
    status, out = check(repo, CRAP_REPORT, NO_DUPLICATES, {"crap": {}, "duplicates": {}}, capsys)
    assert status == 2
    assert "setup-lucerna" in out


@pytest.mark.parametrize("areas", [[], ["backend", "nowhere"]])
def test_an_area_it_does_not_know_is_refused_with_the_ones_it_does(repo, capsys, areas):
    (repo / "ub-baseline.json").write_text("{}")
    assert ub_gate.main(areas, root=repo) == 2
    assert "areas: backend, frontend, ui, mcp-views, typescript" in capsys.readouterr().out


def test_the_committed_baseline_names_only_areas_the_gate_knows():
    baseline = json.loads(ub_gate.BASELINE.read_text())
    assert set(baseline) == set(ub_gate.AREAS)
