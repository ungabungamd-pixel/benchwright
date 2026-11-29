"""Load/save the interface models from YAML (node.yaml, contract.yaml, project.yaml) or JSON (brief.json,
report.json, iface.json). Always dump with aliases (Nested.in_ -> `in`) and without None values."""
from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

import yaml
from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


def load_model(path: str | Path, model: type[M]) -> M:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    data = json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
    return model.model_validate(data)


def dump_model(obj: BaseModel) -> dict:
    return obj.model_dump(mode="json", by_alias=True, exclude_none=True)


def save_model(path: str | Path, obj: BaseModel) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = dump_model(obj)
    if p.suffix.lower() == ".json":
        p.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    else:
        p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return p
