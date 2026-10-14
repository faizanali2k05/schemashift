from __future__ import annotations

from dataclasses import dataclass
from typing import Any


Json = None | bool | int | float | str | list["Json"] | dict[str, "Json"]
Schema = dict[str, Any]


@dataclass(frozen=True)
class Change:
    path: str
    kind: str
    before: Any
    after: Any
    breaking: bool


def _union(schemas: list[Schema]) -> Schema:
    unique: list[Schema] = []
    for schema in schemas:
        if schema not in unique:
            unique.append(schema)
    if len(unique) == 1:
        return unique[0]
    return {"type": "union", "any_of": unique}


def infer_schema(value: Json) -> Schema:
    """Infer a small, deterministic schema from a JSON-like value.

    Arrays inspect every element, not just the first one. Heterogeneous values
    are represented as a structured ``union`` so a later ``diff`` can report a
    type change instead of silently discarding observed shapes.
    """

    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if isinstance(value, list):
        item = merge_schemas([infer_schema(item) for item in value]) if value else {"type": "unknown"}
        return {"type": "array", "items": item}
    if not isinstance(value, dict):
        raise TypeError(f"unsupported JSON-like value: {type(value).__name__}")
    properties = {key: infer_schema(item) for key, item in sorted(value.items())}
    return {"type": "object", "properties": properties, "required": sorted(value)}


def merge_schemas(schemas: list[Schema]) -> Schema:
    """Merge inferred object schemas from multiple observed payloads."""

    if not schemas:
        return {"type": "unknown"}
    types = {schema.get("type") for schema in schemas}
    if len(types) == 1 and "object" in types:
        property_names = set().union(*(schema.get("properties", {}) for schema in schemas))
        required = set(schemas[0].get("required", []))
        merged: dict[str, Any] = {}
        for schema in schemas[1:]:
            required.intersection_update(schema.get("required", []))
        for name in sorted(property_names):
            merged[name] = merge_schemas(
                [schema["properties"][name] for schema in schemas if name in schema.get("properties", {})]
            )
        return {"type": "object", "properties": merged, "required": sorted(required)}
    if len(types) == 1:
        if "array" in types:
            return {"type": "array", "items": merge_schemas([schema.get("items", {}) for schema in schemas])}
        return schemas[0]
    return _union(schemas)


def diff(
    before: Schema,
    after: Schema,
    path: str = "$",
    *,
    added_fields_breaking: bool = False,
) -> list[Change]:
    """Return structured schema changes.

    Removed properties and type changes are breaking by default. Added
    properties are treated as compatible for response/event evolution; pass
    ``added_fields_breaking=True`` for strict input contracts.
    """

    changes: list[Change] = []
    old_type, new_type = before.get("type"), after.get("type")
    if old_type != new_type:
        return [Change(path, "type_changed", old_type, new_type, True)]

    if old_type == "object":
        old_props = before.get("properties", {})
        new_props = after.get("properties", {})
        for key in sorted(old_props.keys() - new_props.keys()):
            changes.append(Change(f"{path}.{key}", "removed", old_props[key], None, True))
        for key in sorted(new_props.keys() - old_props.keys()):
            changes.append(Change(f"{path}.{key}", "added", None, new_props[key], added_fields_breaking))
        for key in sorted(old_props.keys() & new_props.keys()):
            changes.extend(
                diff(
                    old_props[key],
                    new_props[key],
                    f"{path}.{key}",
                    added_fields_breaking=added_fields_breaking,
                )
            )
    elif old_type == "array":
        changes.extend(
            diff(
                before.get("items", {}),
                after.get("items", {}),
                f"{path}[]",
                added_fields_breaking=added_fields_breaking,
            )
        )
    return changes
