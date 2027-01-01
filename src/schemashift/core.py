"""Infer and compare compact schemas from observed JSON-like values."""

from __future__ import annotations

import json
import math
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


def infer_schema(value: Json) -> Schema:
    """Infer a deterministic schema; reject non-JSON values and cycles."""
    return _infer(value, set())


def _infer(value: Json, active: set[int]) -> Schema:
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite numbers are not JSON values")
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if not isinstance(value, (list, dict)):
        raise TypeError(f"unsupported JSON-like value: {type(value).__name__}")
    identity = id(value)
    if identity in active:
        raise ValueError("cyclic structures are not JSON values")
    active.add(identity)
    try:
        if isinstance(value, list):
            return {"type": "array", "items": merge_schemas([_infer(v, active) for v in value])}
        if any(not isinstance(key, str) for key in value):
            raise TypeError("JSON object keys must be strings")
        properties = {key: _infer(item, active) for key, item in sorted(value.items())}
        return {"type": "object", "properties": properties, "required": sorted(value)}
    finally:
        active.remove(identity)


def _flatten(schema: Schema) -> list[Schema]:
    if schema.get("type") != "union":
        return [schema]
    return [option for item in schema["any_of"] for option in _flatten(item)]


def _merge_group(schemas: list[Schema]) -> Schema:
    """Merge alternatives of one type, including object and array shapes."""
    kind = schemas[0]["type"]
    if kind == "object":
        property_names = set().union(*(schema.get("properties", {}) for schema in schemas))
        required = set(schemas[0].get("required", []))
        for schema in schemas[1:]:
            required.intersection_update(schema.get("required", []))
        properties = {
            name: merge_schemas(
                [
                    schema["properties"][name]
                    for schema in schemas
                    if name in schema.get("properties", {})
                ]
            )
            for name in sorted(property_names)
        }
        return {"type": "object", "properties": properties, "required": sorted(required)}
    if kind == "array":
        return {"type": "array", "items": merge_schemas([s["items"] for s in schemas])}
    return {"type": kind}


def merge_schemas(schemas: list[Schema]) -> Schema:
    """Merge observations, flatten nested unions and coalesce equal types.

    Unknown item types (for example, an empty array) are not evidence of a
    new variant. Merge order does not affect the result.
    """
    groups: dict[str, list[Schema]] = {}
    for schema in schemas:
        for option in _flatten(schema):
            kind = option["type"]
            if kind != "unknown":
                groups.setdefault(kind, []).append(option)
    if not groups:
        return {"type": "unknown"}
    merged = [_merge_group(groups[kind]) for kind in sorted(groups)]
    return merged[0] if len(merged) == 1 else {"type": "union", "any_of": merged}


def _child(path: str, key: str) -> str:
    # Preserve simple paths while making literal punctuation unambiguous.
    if key.isidentifier():
        return f"{path}.{key}"
    return f"{path}[{json.dumps(key, ensure_ascii=True)}]"


def _variants(schema: Schema) -> dict[str, Schema]:
    return {item["type"]: item for item in _flatten(merge_schemas([schema]))}


def diff(
    before: Schema,
    after: Schema,
    path: str = "$",
    *,
    added_fields_breaking: bool = False,
) -> list[Change]:
    """Return deterministic, conservative schema changes.

    Defaults describe an output contract: newly optional required fields
    break consumers, and additive fields are allowed. Strict input mode
    treats added fields and newly required existing fields as breaking.
    Variant additions/removals and concrete type changes break in both modes.
    Unknown observations are reported but do not prove a breaking change.
    """
    changes: list[Change] = []
    old_type, new_type = before["type"], after["type"]
    if old_type == "unknown" or new_type == "unknown":
        if old_type != new_type:
            changes.append(Change(path, "unknown_observation", old_type, new_type, False))
        return changes

    if old_type == "union" or new_type == "union":
        old_variants, new_variants = _variants(before), _variants(after)
        for kind in sorted(old_variants.keys() - new_variants.keys()):
            changes.append(
                Change(f"{path}<{kind}>", "variant_removed", old_variants[kind], None, True)
            )
        for kind in sorted(new_variants.keys() - old_variants.keys()):
            changes.append(
                Change(f"{path}<{kind}>", "variant_added", None, new_variants[kind], True)
            )
        for kind in sorted(old_variants.keys() & new_variants.keys()):
            changes.extend(
                diff(
                    old_variants[kind],
                    new_variants[kind],
                    f"{path}<{kind}>",
                    added_fields_breaking=added_fields_breaking,
                )
            )
        return changes

    if old_type != new_type:
        return [Change(path, "type_changed", old_type, new_type, True)]

    if old_type == "object":
        old_props, new_props = before["properties"], after["properties"]
        old_required, new_required = set(before["required"]), set(after["required"])
        for key in sorted(old_props.keys() - new_props.keys()):
            changes.append(Change(_child(path, key), "removed", old_props[key], None, True))
        for key in sorted(new_props.keys() - old_props.keys()):
            changes.append(
                Change(_child(path, key), "added", None, new_props[key], added_fields_breaking)
            )
        for key in sorted(old_props.keys() & new_props.keys()):
            child = _child(path, key)
            if key in old_required and key not in new_required:
                changes.append(
                    Change(child, "required_removed", True, False, not added_fields_breaking)
                )
            elif key not in old_required and key in new_required:
                changes.append(Change(child, "required_added", False, True, added_fields_breaking))
            changes.extend(
                diff(
                    old_props[key],
                    new_props[key],
                    child,
                    added_fields_breaking=added_fields_breaking,
                )
            )
    elif old_type == "array":
        changes.extend(
            diff(
                before["items"],
                after["items"],
                f"{path}[]",
                added_fields_breaking=added_fields_breaking,
            )
        )
    return changes
