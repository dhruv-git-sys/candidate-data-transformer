from __future__ import annotations

from copy import deepcopy
from typing import Any

from .normalization import canonical_skill, normalize_phone


DEFAULT_FIELDS = [
    {"path": "candidate_id", "type": "string"},
    {"path": "full_name", "type": "string"},
    {"path": "emails", "type": "string[]"},
    {"path": "phones", "type": "string[]"},
    {"path": "location", "type": "object"},
    {"path": "links", "type": "object"},
    {"path": "headline", "type": "string"},
    {"path": "years_experience", "type": "number|null"},
    {"path": "skills", "type": "array"},
    {"path": "experience", "type": "array"},
    {"path": "education", "type": "array"},
    {"path": "provenance", "type": "array"},
    {"path": "overall_confidence", "type": "number"},
]


def project_profile(profile: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    on_missing = config.get("on_missing", "null")
    if on_missing not in {"null", "omit", "error"}:
        raise ValueError("on_missing must be one of: null, omit, error")
    fields = config.get("fields") or DEFAULT_FIELDS
    output: dict[str, Any] = {}
    errors: list[str] = []
    for field in fields:
        path = field["path"]
        source_path = field.get("from", path)
        value = get_path(profile, source_path)
        value = apply_projection_normalize(value, field.get("normalize"))
        missing = value is None or value == []
        if missing:
            if field.get("required") or on_missing == "error":
                errors.append(f"Missing required field: {path}")
            if on_missing == "omit":
                continue
            value = None
        if not missing and not type_matches(value, field.get("type")):
            errors.append(f"Field {path} expected {field.get('type')} but got {type(value).__name__}")
        set_path(output, path, value)

    if config.get("include_confidence") is True and "overall_confidence" not in output:
        output["overall_confidence"] = profile.get("overall_confidence")
    if config.get("include_confidence") is False:
        strip_confidence(output)
    if config.get("include_provenance") is False:
        output.pop("provenance", None)
    elif config.get("include_provenance") is True and "provenance" not in output:
        output["provenance"] = deepcopy(profile.get("provenance", []))

    if errors:
        raise ValueError("; ".join(errors))
    return output


def get_path(value: Any, path: str) -> Any:
    current = value
    for token in tokenize(path):
        if token == "[]":
            if not isinstance(current, list):
                return None
            rest = path.split("[]", 1)[1].lstrip(".")
            return [get_path(item, rest) for item in current if get_path(item, rest) is not None]
        if isinstance(token, int):
            if not isinstance(current, list) or token >= len(current):
                return None
            current = current[token]
        else:
            if not isinstance(current, dict) or token not in current:
                return None
            current = current[token]
    return deepcopy(current)


def set_path(output: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    current = output
    for part in parts[:-1]:
        current = current.setdefault(part, {})
    current[parts[-1]] = value


def tokenize(path: str) -> list[str | int]:
    tokens: list[str | int] = []
    for part in path.split("."):
        while part:
            if part.endswith("[]"):
                base = part[:-2]
                if base:
                    tokens.append(base)
                tokens.append("[]")
                part = ""
            elif "[" in part and part.endswith("]"):
                base, index_text = part[:-1].split("[", 1)
                if base:
                    tokens.append(base)
                tokens.append(int(index_text))
                part = ""
            else:
                tokens.append(part)
                part = ""
    return tokens


def apply_projection_normalize(value: Any, normalize: str | None) -> Any:
    if normalize is None:
        return value
    if normalize.lower() == "e164":
        if isinstance(value, list):
            return [normalize_phone(item) for item in value if normalize_phone(item)]
        return normalize_phone(value)
    if normalize.lower() == "canonical":
        if isinstance(value, list):
            return [canonical_skill(item) for item in value if canonical_skill(item)]
        return canonical_skill(value)
    return value


def type_matches(value: Any, expected: str | None) -> bool:
    if expected is None:
        return True
    expected = expected.lower()
    if "|" in expected:
        return any(type_matches(value, part) for part in expected.split("|"))
    if expected == "null":
        return value is None
    if expected == "string":
        return isinstance(value, str)
    if expected == "string[]":
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "boolean":
        return isinstance(value, bool)
    return True


def strip_confidence(value: Any) -> None:
    if isinstance(value, dict):
        value.pop("overall_confidence", None)
        value.pop("confidence", None)
        for child in value.values():
            strip_confidence(child)
    elif isinstance(value, list):
        for item in value:
            strip_confidence(item)

