"""Shared decoding rules for strict JSON documents with domain-specific errors."""

from __future__ import annotations

import json
import math
from typing import Never, cast


def decode_json(
    text: str, error: type[ValueError], duplicate: str = "Duplicate JSON key: {}", *, finite_floats: bool = False
) -> object:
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

    def finite_float(token: str) -> float:
        value = float(token)
        if not math.isfinite(value):
            message = "JSON number exceeds the finite float range"
            raise error(message)
        return value

    return json.loads(
        text,
        object_pairs_hook=unique,
        parse_constant=reject_constant,
        parse_float=finite_float if finite_floats else None,
    )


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
