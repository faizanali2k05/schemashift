from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from schemashift import diff, infer_schema, merge_schemas
from schemashift.cli import main


def test_union_merge_is_order_independent_and_flattened() -> None:
    samples = [infer_schema([1, "two"]), infer_schema([True]), infer_schema([])]
    expected = merge_schemas(samples)
    for permutation in itertools.permutations(samples):
        assert merge_schemas(list(permutation)) == expected
    assert expected["items"] == {
        "type": "union",
        "any_of": [{"type": "boolean"}, {"type": "integer"}, {"type": "string"}],
    }


def test_union_retains_nested_object_fields() -> None:
    schema = infer_schema([{"id": 1}, "x", {"id": 2, "name": "Ada"}])
    variants = schema["items"]["any_of"]
    obj = next(v for v in variants if v["type"] == "object")
    assert obj["required"] == ["id"]
    assert obj["properties"]["name"]["type"] == "string"


def test_union_shape_change_detected() -> None:
    changes = diff(infer_schema([1, "x"]), infer_schema([1, False]))
    assert {c.kind for c in changes} == {"variant_added", "variant_removed"}
    assert all(c.breaking for c in changes)


def test_union_nested_type_change_detected() -> None:
    changes = diff(infer_schema([{"id": 1}, "x"]), infer_schema([{"id": "1"}, "x"]))
    assert [(c.path, c.kind, c.breaking) for c in changes] == [
        ("$[]<object>.id", "type_changed", True)
    ]


def test_unknown_empty_array_not_concrete_type_change() -> None:
    changes = diff(infer_schema([]), infer_schema([1]))
    assert [(c.kind, c.breaking) for c in changes] == [("unknown_observation", False)]


def test_required_changes_respect_policy() -> None:
    required = infer_schema({"id": 1})
    optional = merge_schemas([required, infer_schema({})])
    assert diff(required, optional)[0].breaking
    assert not diff(optional, required)[0].breaking
    assert not diff(required, optional, added_fields_breaking=True)[0].breaking
    assert diff(optional, required, added_fields_breaking=True)[0].breaking


def test_paths_are_unambiguous() -> None:
    changes = diff(infer_schema({"a.b": 1, "a": {"b": 1}}), infer_schema({"a": {"b": 2}}))
    assert changes[0].path == '$["a.b"]'


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_numbers_rejected(value: float) -> None:
    with pytest.raises(ValueError):
        infer_schema(value)


def test_nonstring_keys_rejected() -> None:
    sample: Any = {1: "bad"}
    with pytest.raises(TypeError):
        infer_schema(sample)


def test_cycles_rejected_but_shared_values_allowed() -> None:
    cycle: Any = []
    cycle.append(cycle)
    with pytest.raises(ValueError):
        infer_schema(cycle)
    shared: Any = {"id": 1}
    assert infer_schema([shared, shared])["items"]["required"] == ["id"]


def test_cli_comparison_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = tmp_path / "before.json"
    after = tmp_path / "after.json"
    before.write_text('{"id":1}')
    after.write_text('{"id":"1"}')
    assert main(["compare", str(before), str(after), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["breaking"] == 1
    assert report["changes"][0]["path"] == "$.id"


def test_cli_infer_samples(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "samples.json"
    path.write_text('[{"id":1},{"id":2,"name":"Ada"}]')
    assert main(["infer", str(path), "--samples"]) == 0
    assert json.loads(capsys.readouterr().out)["required"] == ["id"]


@pytest.mark.parametrize("contents", ['{"id":1,"id":2}', "NaN", "{bad json}", "[]"])
def test_cli_bad_input_fails(tmp_path: Path, contents: str) -> None:
    path = tmp_path / "bad.json"
    path.write_text(contents)
    assert main(["infer", str(path), "--samples"]) == 2


def test_cli_fail_on_change(tmp_path: Path) -> None:
    before = tmp_path / "before.json"
    after = tmp_path / "after.json"
    before.write_text('{"id":1}')
    after.write_text('{"id":1,"active":true}')
    assert main(["compare", str(before), str(after)]) == 0
    assert main(["compare", str(before), str(after), "--fail-on-change"]) == 1
    assert main(["compare", str(before), str(after), "--strict-input"]) == 1


def test_cli_missing_file(tmp_path: Path) -> None:
    assert main(["infer", str(tmp_path / "missing.json")]) == 2
