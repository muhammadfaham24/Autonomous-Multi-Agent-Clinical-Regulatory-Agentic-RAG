"""Minimal YAML-ish frontmatter parser (no external dependency).

Supports ``key: value`` lines where value may be a JSON literal (list, bool, number)
or a plain string.
"""
from __future__ import annotations

import json
from typing import Any


def _coerce(value: str) -> Any:
    v = value.strip()
    if v == "":
        return ""
    if v[0] in "[{":
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    if v.lower() in ("null", "none", "~"):
        return None
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    meta: dict[str, Any] = {}
    end = None
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() == "---":
            end = i
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        meta[key.strip()] = _coerce(value)
    if end is None:
        return {}, text
    body = "\n".join(lines[end + 1:]).strip("\n")
    return meta, body


def dump_frontmatter(meta: dict[str, Any], body: str) -> str:
    lines = ["---"]
    for k, v in meta.items():
        if isinstance(v, (list, dict, bool)):
            lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
        else:
            s = "" if v is None else str(v)
            lines.append(f"{k}: {s}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.strip() + "\n"
