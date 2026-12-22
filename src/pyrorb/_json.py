"""Shared decoding rules for strict JSON documents with domain-specific errors."""

from __future__ import annotations

import json
from typing import Never, cast


def decode_json(text: str, error: type[ValueError], duplicate: str = "Duplicate JSON key: {}") -> object:
    """Reject duplicate keys at every depth and non-standard constant tokens."""

    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise error(duplicate.format(key))
            result[key] = value
        return result

    def reject_constant(value: str) -> Never:
        message = f"Nonstandard JSON constant: {value}"
        raise error(message)

    return json.loads(text, object_pairs_hook=unique, parse_constant=reject_constant)


def require_object(value: object, label: str, error: type[ValueError] = ValueError) -> dict[str, object]:
    if not isinstance(value, dict):
        message = f"{label} must be a JSON object"
        raise error(message)
    return cast("dict[str, object]", value)


def require_list(value: object, label: str, error: type[ValueError] = ValueError) -> list[object]:
    if not isinstance(value, list):
        message = f"{label} must be a JSON array"
        raise error(message)
    return cast("list[object]", value)
