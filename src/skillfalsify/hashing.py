"""Canonical hashing helpers used by contracts, traces, and the ledger."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from enum import Enum
from typing import Any

from pydantic import BaseModel


def to_canonical(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return to_canonical(value.model_dump(mode="json", exclude_none=True))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Mapping):
        return {str(key): to_canonical(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, Sequence) and not isinstance(value, str | bytes | bytearray):
        return [to_canonical(item) for item in value]
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(
        to_canonical(value),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()
