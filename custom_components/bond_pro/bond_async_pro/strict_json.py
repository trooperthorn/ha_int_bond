"""Strict JSON decoding for data received from the Bond bridge."""

from __future__ import annotations

import json
import math
import re
from typing import Any

_SURROGATE_ESCAPE_RE = re.compile(r"\\u[dD][89a-fA-F]")


def _reject_constant(name: str) -> Any:
    """Reject NaN, Infinity and -Infinity, which are not valid JSON."""
    raise ValueError(f"Invalid constant {name}")


def _parse_float(text: str) -> float:
    """Reject numbers too large for a float instead of returning infinity."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"Number out of range {text}")
    return value


def loads(data: str | bytes) -> Any:
    """Decode a JSON document, raising ValueError if it is not strict JSON.

    Bytes must be UTF-8 without a byte order mark. NaN, infinite numbers and
    lone surrogates are rejected.
    """
    text = data if isinstance(data, str) else data.decode("utf-8")
    result = json.loads(text, parse_constant=_reject_constant, parse_float=_parse_float)
    if _SURROGATE_ESCAPE_RE.search(text):
        # The decoder joins valid surrogate pairs; a lone one stays and cannot
        # be encoded as UTF-8.
        json.dumps(result, ensure_ascii=False).encode("utf-8")
    return result
