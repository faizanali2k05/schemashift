from schemashift import diff, infer_schema, merge_schemas


def test_diff_classifies_type_and_additive_changes() -> None:
    before = infer_schema({"id": 1, "name": "Ada"})
    after = infer_schema({"id": "1", "name": "Ada", "active": True})
    changes = diff(before, after)
    assert any(change.kind == "type_changed" and change.breaking for change in changes)
    assert any(change.kind == "added" and not change.breaking for change in changes)


def test_merge_schemas_marks_only_common_fields_required() -> None:
    merged = merge_schemas([infer_schema({"id": 1, "name": "Ada"}), infer_schema({"id": 2})])
    assert merged["required"] == ["id"]
    assert set(merged["properties"]) == {"id", "name"}


def test_diff_finds_removed_nested_fields() -> None:
    before = infer_schema({"user": {"id": 1, "email": "a@example.com"}})
    after = infer_schema({"user": {"id": 1}})
    changes = diff(before, after)
    assert changes[0].path == "$.user.email"
    assert changes[0].breaking


def test_infer_schema_merges_all_array_elements() -> None:
    schema = infer_schema({"items": [1, "two", 3]})
    assert schema["properties"]["items"]["items"]["type"] == "union"
    assert {item["type"] for item in schema["properties"]["items"]["items"]["any_of"]} == {
        "integer",
        "string",
    }


def test_strict_input_mode_can_mark_added_fields_breaking() -> None:
    before = infer_schema({"id": 1})
    after = infer_schema({"id": 1, "required_by_client": True})
    changes = diff(before, after, added_fields_breaking=True)
    assert changes[-1].kind == "added"
    assert changes[-1].breaking
