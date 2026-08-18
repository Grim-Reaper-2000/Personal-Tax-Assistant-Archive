"""Deterministic semantic signatures and diffs for OpenAPI 2.x/3.x documents."""

from __future__ import annotations

from typing import Any


HTTP_METHODS = {
    "get",
    "put",
    "post",
    "delete",
    "options",
    "head",
    "patch",
    "trace",
}


def build_signature(spec: dict[str, Any]) -> dict[str, Any]:
    """Reduce an OpenAPI document to reviewable, non-secret contract semantics."""

    operations: dict[str, Any] = {}
    for path, path_item in sorted((spec.get("paths") or {}).items()):
        if not isinstance(path_item, dict):
            continue
        path_parameters = path_item.get("parameters") or []
        for method, operation in sorted(path_item.items()):
            if method.lower() not in HTTP_METHODS or not isinstance(operation, dict):
                continue
            parameters = _parameter_signature(
                [*path_parameters, *(operation.get("parameters") or [])]
            )
            request_body = operation.get("requestBody") or {}
            if request_body:
                parameters["body:$requestBody"] = {
                    "required": bool(request_body.get("required")),
                    "schema": _request_body_schema(request_body),
                }
            key = f"{method.upper()} {path}"
            operations[key] = {
                "operationId": operation.get("operationId"),
                "parameters": parameters,
            }

    registry = (spec.get("components") or {}).get("schemas") or spec.get("definitions") or {}
    schemas: dict[str, Any] = {}
    for name, schema in sorted(registry.items()):
        if not isinstance(schema, dict):
            continue
        schemas[name] = {
            "type": _schema_shape(schema),
            "required": sorted(str(item) for item in schema.get("required") or []),
            "properties": _flatten_properties(schema),
            "enum": sorted(schema.get("enum") or [], key=str),
        }

    info = spec.get("info") or {}
    return {
        "format": spec.get("openapi") or spec.get("swagger") or "unknown",
        "title": info.get("title") or "",
        "version": info.get("version") or "unknown",
        "operations": operations,
        "schemas": schemas,
    }


def semantic_diff(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Compare semantic signatures and classify likely breaking changes."""

    changes: list[dict[str, Any]] = []
    old_operations = old.get("operations") or {}
    new_operations = new.get("operations") or {}
    removed_operations = set(old_operations) - set(new_operations)
    added_operations = set(new_operations) - set(old_operations)

    old_by_id = _unique_operation_ids(old_operations)
    new_by_id = _unique_operation_ids(new_operations)
    for operation_id in sorted(set(old_by_id).intersection(new_by_id)):
        before = old_by_id[operation_id]
        after = new_by_id[operation_id]
        if before != after and before in removed_operations and after in added_operations:
            changes.append(
                _change(
                    "path_method_changed",
                    operation_id,
                    before,
                    after,
                    True,
                )
            )
            removed_operations.remove(before)
            added_operations.remove(after)

    for key in sorted(removed_operations):
        changes.append(_change("operation_removed", key, old_operations[key], None, True))
    for key in sorted(added_operations):
        changes.append(_change("operation_added", key, None, new_operations[key], False))
    for key in sorted(set(old_operations).intersection(new_operations)):
        changes.extend(_diff_operation(key, old_operations[key], new_operations[key]))

    old_schemas = old.get("schemas") or {}
    new_schemas = new.get("schemas") or {}
    for name in sorted(set(old_schemas) - set(new_schemas)):
        changes.append(_change("schema_removed", name, old_schemas[name], None, True))
    for name in sorted(set(new_schemas) - set(old_schemas)):
        changes.append(_change("schema_added", name, None, new_schemas[name], False))
    for name in sorted(set(old_schemas).intersection(new_schemas)):
        changes.extend(_diff_schema(name, old_schemas[name], new_schemas[name]))

    return {
        "changes": changes,
        "changeCount": len(changes),
        "breakingChangeCount": sum(1 for item in changes if item["breaking"]),
    }


def _parameter_signature(parameters: list[Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for parameter in parameters:
        if not isinstance(parameter, dict):
            continue
        location = parameter.get("in") or "unknown"
        name = parameter.get("name") or parameter.get("$ref") or "unknown"
        schema = parameter.get("schema") or parameter
        result[f"{location}:{name}"] = {
            "required": bool(parameter.get("required")),
            "schema": _schema_shape(schema),
        }
    return dict(sorted(result.items()))


def _request_body_schema(request_body: dict[str, Any]) -> dict[str, Any]:
    content = request_body.get("content") or {}
    for media_type in sorted(content):
        media = content.get(media_type) or {}
        if isinstance(media, dict) and isinstance(media.get("schema"), dict):
            return _schema_shape(media["schema"])
    return {}


def _schema_shape(schema: Any) -> dict[str, Any]:
    if not isinstance(schema, dict):
        return {}
    result: dict[str, Any] = {}
    for key in ("type", "format", "$ref", "nullable"):
        if key in schema:
            result[key] = schema[key]
    if "enum" in schema:
        result["enum"] = sorted(schema.get("enum") or [], key=str)
    if isinstance(schema.get("items"), dict):
        result["items"] = _schema_shape(schema["items"])
    for composition in ("allOf", "oneOf", "anyOf"):
        if isinstance(schema.get(composition), list):
            result[composition] = [_schema_shape(item) for item in schema[composition]]
    return result


def _flatten_properties(schema: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    result: dict[str, Any] = {}
    required = set(schema.get("required") or [])
    for name, property_schema in sorted((schema.get("properties") or {}).items()):
        if not isinstance(property_schema, dict):
            continue
        path = f"{prefix}.{name}" if prefix else name
        result[path] = {
            "required": name in required,
            "shape": _schema_shape(property_schema),
        }
        result.update(_flatten_properties(property_schema, path))
        items = property_schema.get("items")
        if isinstance(items, dict):
            result.update(_flatten_properties(items, f"{path}[]"))
    return result


def _unique_operation_ids(operations: dict[str, Any]) -> dict[str, str]:
    grouped: dict[str, list[str]] = {}
    for key, operation in operations.items():
        operation_id = operation.get("operationId")
        if operation_id:
            grouped.setdefault(str(operation_id), []).append(key)
    return {operation_id: keys[0] for operation_id, keys in grouped.items() if len(keys) == 1}


def _diff_operation(key: str, old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    old_parameters = old.get("parameters") or {}
    new_parameters = new.get("parameters") or {}
    for name in sorted(set(old_parameters) - set(new_parameters)):
        changes.append(
            _change(
                "parameter_removed",
                f"{key} {name}",
                old_parameters[name],
                None,
                False,
            )
        )
    for name in sorted(set(new_parameters) - set(old_parameters)):
        parameter = new_parameters[name]
        changes.append(
            _change(
                "required_parameter_added" if parameter.get("required") else "parameter_added",
                f"{key} {name}",
                None,
                parameter,
                bool(parameter.get("required")),
            )
        )
    for name in sorted(set(old_parameters).intersection(new_parameters)):
        before = old_parameters[name]
        after = new_parameters[name]
        if before.get("required") != after.get("required"):
            now_required = bool(after.get("required"))
            changes.append(
                _change(
                    "parameter_required_changed",
                    f"{key} {name}",
                    before.get("required"),
                    after.get("required"),
                    now_required,
                )
            )
        if before.get("schema") != after.get("schema"):
            changes.append(
                _change(
                    "parameter_schema_changed",
                    f"{key} {name}",
                    before.get("schema"),
                    after.get("schema"),
                    True,
                )
            )
    return changes


def _diff_schema(name: str, old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    changes: list[dict[str, Any]] = []
    if old.get("type") != new.get("type"):
        changes.append(_change("schema_type_changed", name, old.get("type"), new.get("type"), True))

    old_enum = set(old.get("enum") or [])
    new_enum = set(new.get("enum") or [])
    if old_enum - new_enum:
        changes.append(
            _change("enum_values_removed", name, sorted(old_enum, key=str), sorted(new_enum, key=str), True)
        )
    if new_enum - old_enum:
        changes.append(
            _change("enum_values_added", name, sorted(old_enum, key=str), sorted(new_enum, key=str), False)
        )

    old_properties = old.get("properties") or {}
    new_properties = new.get("properties") or {}
    for prop in sorted(set(old_properties) - set(new_properties)):
        changes.append(
            _change("schema_property_removed", f"{name}.{prop}", old_properties[prop], None, True)
        )
    for prop in sorted(set(new_properties) - set(old_properties)):
        after = new_properties[prop]
        changes.append(
            _change(
                "required_schema_property_added" if after.get("required") else "schema_property_added",
                f"{name}.{prop}",
                None,
                after,
                bool(after.get("required")),
            )
        )
    for prop in sorted(set(old_properties).intersection(new_properties)):
        before = old_properties[prop]
        after = new_properties[prop]
        if before.get("required") != after.get("required"):
            now_required = bool(after.get("required"))
            changes.append(
                _change(
                    "schema_property_required_changed",
                    f"{name}.{prop}",
                    before.get("required"),
                    after.get("required"),
                    now_required,
                )
            )
        if before.get("shape") != after.get("shape"):
            before_shape = before.get("shape") or {}
            after_shape = after.get("shape") or {}
            before_enum = set(before_shape.get("enum") or [])
            after_enum = set(after_shape.get("enum") or [])
            if before_enum - after_enum:
                changes.append(
                    _change(
                        "enum_values_removed",
                        f"{name}.{prop}",
                        sorted(before_enum, key=str),
                        sorted(after_enum, key=str),
                        True,
                    )
                )
            if after_enum - before_enum:
                changes.append(
                    _change(
                        "enum_values_added",
                        f"{name}.{prop}",
                        sorted(before_enum, key=str),
                        sorted(after_enum, key=str),
                        False,
                    )
                )
            without_enum_before = {k: v for k, v in before_shape.items() if k != "enum"}
            without_enum_after = {k: v for k, v in after_shape.items() if k != "enum"}
            if without_enum_before != without_enum_after:
                changes.append(
                    _change(
                        "schema_property_type_changed",
                        f"{name}.{prop}",
                        without_enum_before,
                        without_enum_after,
                        True,
                    )
                )
    return changes


def _change(
    category: str,
    subject: str,
    before: Any,
    after: Any,
    breaking: bool,
) -> dict[str, Any]:
    return {
        "category": category,
        "subject": subject,
        "before": before,
        "after": after,
        "breaking": breaking,
    }
