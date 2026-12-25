"""The plain shapes of what a data source gives: the fields its replies' schemas name, and a model answer's rows as the
generic table a request asks for. Nothing here knows a vendor or what a field means."""
from __future__ import annotations

import copy
from typing import Any, Dict, Mapping, Sequence


def _text(value: Any) -> str:
    return str(value or "").strip()


def fields_from_schema(schema: Mapping[str, Any]) -> list[Dict[str, Any]]:
    """Flatten object/array wrappers into actual output fields."""
    results: list[Dict[str, Any]] = []

    def visit(
        node: Mapping[str, Any],
        *,
        path_prefix: str = "",
        required: set[str] | None = None,
    ) -> None:
        properties = node.get("properties") if isinstance(node.get("properties"), Mapping) else {}
        if not properties and _text(node.get("type")) == "array" and isinstance(node.get("items"), Mapping):
            visit(node["items"], path_prefix=f"{path_prefix}[]" if path_prefix else "items[]")
            return
        required_names = set(node.get("required") or []) | set(required or set())
        for name, raw_definition in properties.items():
            definition = dict(raw_definition) if isinstance(raw_definition, Mapping) else {}
            field_type = _text(definition.get("type") or "object")
            nested = definition.get("items") if field_type == "array" else definition
            nested_properties = nested.get("properties") if isinstance(nested, Mapping) and isinstance(nested.get("properties"), Mapping) else {}
            field_path = f"{path_prefix}.{name}" if path_prefix else _text(name)
            if nested_properties:
                visit(
                    nested,
                    path_prefix=f"{field_path}[]" if field_type == "array" else field_path,
                )
                continue
            description = _text(definition.get("description") or definition.get("title"))
            results.append(
                {
                    "name": _text(name),
                    "path": field_path,
                    "type": field_type or "object",
                    "description": description,
                    "definition": description,
                    "required": _text(name) in required_names,
                    "schema": copy.deepcopy(definition),
                }
            )

    visit(schema)
    return results


def _table_spec(table: Any) -> tuple[list, Mapping[str, Any], int]:
    invalid = ValueError("A table names 1-50 unique columns (key and label), and may sort by one of them and keep 1-10000 rows.")
    if not isinstance(table, Mapping) or set(table) - {"columns", "sort", "limit"}:
        raise invalid
    columns, sort, limit = table.get("columns"), table.get("sort", {}), table.get("limit", 10000)
    if not isinstance(columns, list) or not 1 <= len(columns) <= 50:
        raise invalid
    for column in columns:
        if (not isinstance(column, Mapping) or set(column) != {"key", "label"}
                or not isinstance(column["key"], str) or not 0 < len(column["key"]) <= 100
                or not isinstance(column["label"], str) or not 0 < len(column["label"]) <= 200):
            raise invalid
    keys = [column["key"] for column in columns]
    if len(set(keys)) != len(keys) or type(limit) is not int or not 1 <= limit <= 10000:
        raise invalid
    if not isinstance(sort, Mapping) or set(sort) - {"key", "descending"} or (
            sort and (sort.get("key") not in keys or not isinstance(sort.get("descending", False), bool))):
        raise invalid
    return columns, sort, limit


def table_view(result: Dict[str, Any], table: Any, notes_of: Sequence[str] = ()) -> Dict[str, Any]:
    """Deliver a canonical result's rows in the generic table shape, when the model request asks.

    `table` names the columns (each a key with a label) and may sort and limit the
    rows. Only `data` changes; the canonical result and its lineage stay as they are.
    `notes_of` names the issue statuses that are notes on a listing; any other issue never becomes a note.
    """
    if table is None:
        return result
    columns, sort, limit = _table_spec(table)
    rows = (result.get("data") or {}).get("items")
    if not isinstance(rows, list):
        return result
    keys = [column["key"] for column in columns]
    rows = [{key: copy.deepcopy(row.get(key)) for key in keys} for row in rows if isinstance(row, Mapping)]
    if sort:
        def order(row):
            value = row[sort["key"]]
            return (0, value, "") if isinstance(value, (int, float)) and not isinstance(value, bool) else (1, 0, str(value))
        # Rows without a value follow the others, in their original order.
        present = sorted((row for row in rows if row[sort["key"]] is not None), key=order, reverse=sort.get("descending", False))
        rows = present + [row for row in rows if row[sort["key"]] is None]
    data = {"columns": copy.deepcopy(list(columns)), "rows": rows[:limit]}
    # Closed per-instrument notes, such as an unknown listing, explain an empty row or table.
    issues = (result.get("canonical_result") or {}).get("issues") or []
    notes = {(issue["ticker"], issue["reason"]): {"instrument": issue["ticker"], "message": issue["reason"]}
             for issue in issues if isinstance(issue, Mapping) and issue.get("status") in notes_of
             and isinstance(issue.get("ticker"), str) and isinstance(issue.get("reason"), str)}
    if notes:
        data["notes"] = list(notes.values())[:50]
    return {**result, "data": data}
