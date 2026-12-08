"""shared/schema/lucerna.schema.json is the export of the Pydantic models that the
TypeScript types are generated from. It is committed, so it has to match the models."""

import json

from scripts import export_schema
from scripts.export_schema import OUTPUT, build_schema, render


def models() -> dict:
    return build_schema()["$defs"]


def walk(node):
    yield node
    children = node.values() if isinstance(node, dict) else node if isinstance(node, list) else []
    for child in children:
        yield from walk(child)


def test_the_committed_schema_matches_the_models():
    assert OUTPUT.read_text() == render(), (
        "A model changed. Run `python -m scripts.export_schema` in backend/, then "
        "`npm run gen:types` in mcp-views/, and commit both files."
    )


def test_what_the_server_writes_always_has_every_field():
    result = models()["OptimizationResult"]
    assert set(result["required"]) == set(result["properties"])
    assert "conversion_cost_today" in result["required"]  # has a default in Python
    draft = models()["ScenarioDraft"]
    assert set(draft["required"]) == set(draft["properties"])


def test_what_the_server_accepts_may_leave_out_a_field_with_a_default():
    scenario = models()["ScenarioInput"]
    assert set(scenario["required"]) == {
        "age",
        "filing_status",
        "timeline",
        "traditional_ira_balance",
    }
    assert "roth_ira_balance" in scenario["properties"]


def test_every_model_is_listed_by_name():
    schema = build_schema()
    assert list(schema["properties"]) == schema["required"] == list(schema["$defs"])
    assert {"ScenarioInput", "ScenarioDraft", "OptimizationResult", "PlanYear"} <= set(
        schema["$defs"]
    )
    assert schema["additionalProperties"] is False


def test_only_models_are_named():
    """A titled field or a pointer with a description beside it would each become an
    extra named type in the generated TypeScript."""
    for name, model in models().items():
        assert model["title"] == name
        for field in model.get("properties", {}).values():
            assert "title" not in field
    for node in walk(build_schema()):
        if isinstance(node, dict) and "$ref" in node:
            assert list(node) == ["$ref"]


def test_the_file_is_readable_json_with_a_trailing_newline():
    assert json.loads(render()) == build_schema()
    assert render().endswith("}\n")
    assert "59½" in render()  # written as itself, not as an escape


def test_running_it_writes_the_file(tmp_path, monkeypatch):
    target = tmp_path / "shared" / "schema" / "lucerna.schema.json"
    monkeypatch.setattr(export_schema, "OUTPUT", target)
    export_schema.main()
    export_schema.main()  # and again over the file it wrote
    assert target.read_text() == render()
