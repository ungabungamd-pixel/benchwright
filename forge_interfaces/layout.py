"""On-disk layout of one CAD project (HARNESS_DESIGN §3.3.4) and of forge's runtime home (§3.0).
Every component computes paths through these helpers, so planner, builder, integrator, exporters and forge agree.

Note: the design text uses both `nodes/<n>/` (§3.3.4) and `sub/<x>/out/` (§3.3.3 Freeze); this layout uses
`nodes/<n>/out/` for both.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PROJECT_NAME_RE = re.compile(r"^[a-z0-9_-]{1,40}$")    # = cad.NAME_RE; a name is never a path (SECURITY_TODO #9)


@dataclass(frozen=True)
class ProjectLayout:
    root: Path                                    # <forge home>/projects/<name>

    @property
    def brief(self) -> Path: return self.root / "brief.json"
    @property
    def project_yaml(self) -> Path: return self.root / "project.yaml"
    @property
    def params_yaml(self) -> Path: return self.root / "params.yaml"
    @property
    def rules_lock(self) -> Path: return self.root / "rules.lock"
    @property
    def refs_dir(self) -> Path: return self.root / "refs"
    @property
    def out_dir(self) -> Path: return self.root / "out"      # assembly.step/.FCStd bom.csv print_list.csv views/ svg/ checks.json report.md

    def node_dir(self, node: str) -> Path: return self.root / "nodes" / node
    def node_yaml(self, node: str) -> Path: return self.node_dir(node) / "node.yaml"
    def node_out(self, node: str) -> Path: return self.node_dir(node) / "out"   # assembly.step interface.json swept.step checks.json

    def part_dir(self, part: str) -> Path: return self.root / "parts" / part
    def contract(self, part: str) -> Path: return self.part_dir(part) / "contract.yaml"
    def body(self, part: str) -> Path: return self.part_dir(part) / "body.py"
    def report(self, part: str) -> Path: return self.part_dir(part) / "report.json"
    def history(self, part: str, n: int) -> Path: return self.part_dir(part) / "history" / str(n)


@dataclass(frozen=True)
class ForgeHome:
    root: Path                                    # /srv/forge on the box; <repo>/var on the PC

    @property
    def jobs_db(self) -> Path: return self.root / "jobs.db"
    @property
    def projects(self) -> Path: return self.root / "projects"
    @property
    def outbox(self) -> Path: return self.root / "outbox"
    @property
    def refs(self) -> Path: return self.root / "refs"           # refs/<kind>/<name>/{board.step, iface.json}
    @property
    def regress(self) -> Path: return self.root / "regress"
    @property
    def jobs(self) -> Path: return self.root / "jobs"           # jobs/<id>/events.jsonl

    def project(self, name: str) -> ProjectLayout:
        if not isinstance(name, str) or not PROJECT_NAME_RE.fullmatch(name):
            raise ValueError(f"bad project name {str(name)[:60]!r}: must match {PROJECT_NAME_RE.pattern}")
        return ProjectLayout(self.projects / name)

    def job_dir(self, job_id: str) -> Path: return self.jobs / job_id
    def events(self, job_id: str) -> Path: return self.job_dir(job_id) / "events.jsonl"
