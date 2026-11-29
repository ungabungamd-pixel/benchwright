"""Project-file helpers for the loops: load/save node.yaml, contract.yaml, project.yaml; resolve the params a part
reads; node post-order. Files are the source of truth (HARNESS_DESIGN §3.3.4); nothing here caches state."""
from __future__ import annotations

import json
import os
from pathlib import Path

from forge_interfaces.cad import Contract, NodeSpec, ProjectTree
from forge_interfaces.layout import ProjectLayout
from forge_interfaces.yamlio import dump_model, load_model, save_model


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_json(path: Path, data) -> None:
    atomic_write(path, json.dumps(data, indent=1, default=str, ensure_ascii=False))


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def node_names(layout: ProjectLayout) -> list[str]:
    d = layout.root / "nodes"
    return sorted(p.name for p in d.iterdir() if (p / "node.yaml").is_file()) if d.is_dir() else []


def load_node(layout: ProjectLayout, node: str) -> NodeSpec:
    return load_model(layout.node_yaml(node), NodeSpec)


def save_node(layout: ProjectLayout, node: str, spec: NodeSpec) -> None:
    save_model(layout.node_yaml(node), spec)


def load_contract(layout: ProjectLayout, part: str) -> Contract:
    return load_model(layout.contract(part), Contract)


def save_contract(layout: ProjectLayout, c: Contract) -> None:
    save_model(layout.contract(c.part), c)


def load_tree(layout: ProjectLayout) -> ProjectTree | None:
    return load_model(layout.project_yaml, ProjectTree) if layout.project_yaml.is_file() else None


def node_of_part(layout: ProjectLayout, part: str) -> str | None:
    for n in node_names(layout):
        if part in load_node(layout, n).parts:
            return n
    return None


def node_contracts(layout: ProjectLayout, spec: NodeSpec) -> dict[str, Contract]:
    return {p: load_contract(layout, p) for p in spec.parts if layout.contract(p).is_file()}


def instance_of(layout: ProjectLayout, part: str) -> str | None:
    """The prototype an instance part reuses (contract meta.instance_of), else None."""
    if not layout.contract(part).is_file():
        return None
    return load_contract(layout, part).meta.get("instance_of") or None


def prototype(layout: ProjectLayout, part: str) -> str:
    """The part whose builder loop produces `part`'s solid: its prototype for an instance, else itself."""
    return instance_of(layout, part) or part


def instances_of(layout: ProjectLayout, proto: str) -> list[str]:
    """Every part of any node whose contract says instance_of == proto."""
    out: list[str] = []
    for n in node_names(layout):
        for p in load_node(layout, n).parts:
            if p != proto and p not in out and instance_of(layout, p) == proto:
                out.append(p)
    return out


def parent_of(layout: ProjectLayout, node: str) -> str | None:
    """The node whose node.yaml lists `node` as a child (None = a root)."""
    for n in node_names(layout):
        if n != node and node in load_node(layout, n).children:
            return n
    return None


def resolve_params(layout: ProjectLayout, part: str, contract: Contract | None = None) -> tuple[dict[str, float],
                                                                                                list[str]]:
    """Values of the params the contract lists (P[...] inside body.py). Sources, later wins: project params.yaml
    {name: value}, then the owning node's params. `table:` params resolve through cadforge.tables (P0); until that
    exists they are left out and reported in the notes (never guessed)."""
    import yaml
    c = contract or load_contract(layout, part)
    vals: dict[str, float] = {}
    notes: list[str] = []
    if layout.params_yaml.is_file():
        raw = yaml.safe_load(layout.params_yaml.read_text(encoding="utf-8")) or {}
        for k, v in raw.items():
            if isinstance(v, (int, float)):
                vals[k] = float(v)
            elif isinstance(v, dict) and isinstance(v.get("value"), (int, float)):
                vals[k] = float(v["value"])
    n = node_of_part(layout, part)
    if n:
        for k, prm in load_node(layout, n).params.items():
            if prm.value is not None:
                vals[k] = float(prm.value)
            elif prm.table:
                try:
                    from cadforge.tables import resolve_table_ref
                    vals[k] = float(resolve_table_ref(prm.table))
                except NotImplementedError:
                    notes.append(f"param {k}: table {prm.table} unresolved (cadforge.tables not built yet)")
                except Exception as e:   # noqa: BLE001
                    notes.append(f"param {k}: table {prm.table} failed: {type(e).__name__}: {e}")
    want = set(c.params)
    missing = sorted(want - set(vals))
    for m in missing:
        if not any(m in x for x in notes):
            notes.append(f"param {m}: listed in the contract but has no value")
    return {k: v for k, v in vals.items() if k in want}, notes


def post_order(layout: ProjectLayout) -> list[str]:
    """Nodes leaves-first, root last (HARNESS_DESIGN §3.3.7). Uses node.yaml children; root = project.yaml root or
    the node nobody lists as a child."""
    names = node_names(layout)
    kids = {n: load_node(layout, n).children for n in names}
    tree = load_tree(layout)
    roots = [tree.root] if tree and tree.root in kids else [n for n in names
                                                             if not any(n in v for v in kids.values())]
    out: list[str] = []
    seen: set[str] = set()

    def visit(n: str) -> None:
        if n in seen or n not in kids:
            return
        seen.add(n)
        for c in kids[n]:
            visit(c)
        out.append(n)

    for r in roots:
        visit(r)
    for n in names:              # disconnected nodes still get integrated (and will fail placement checks)
        visit(n)
    return out


def contract_view(c: Contract) -> dict:
    """Compact contract for prompts (no meta)."""
    d = dump_model(c)
    d.pop("meta", None)
    return d
