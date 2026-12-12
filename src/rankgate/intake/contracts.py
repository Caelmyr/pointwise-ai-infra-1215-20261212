"""Shared value checks for reranking releases."""

from hashlib import sha256
import json


def key(value, label):
    if not isinstance(value, str) or not 1 <= len(value) <= 48:
        raise ValueError(f"{label} must have 1 to 48 characters")
    if not value.isascii() or not all(c.isalnum() or c in "._-" for c in value):
        raise ValueError(f"{label} has a nonportable character")
    return value


def integer(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer in [{low}, {high}]")
    return value


def object_fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    if required - value.keys():
        raise ValueError(f"missing fields: {sorted(required - value.keys())}")
    extra = value.keys() - required - set(optional)
    if extra:
        raise ValueError(f"unexpected fields: {sorted(extra)}")


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()
