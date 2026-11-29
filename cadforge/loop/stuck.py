"""Stuck and convergence detection.
- builder (HARNESS_DESIGN §3.3.6): the same Finding.fingerprint() (rule id, location rounded to 1 mm) on 3
  consecutive builds -> attach inspect_part(section) + raise effort; 2 more -> forced report_contract_issue;
- integrator (§3.3.7): CheckReport.signature() must strictly decrease; same fingerprint 3 rounds or 2 rounds
  without improvement -> restore best, escalate, one planner re-entry, then needs_owner;
- tool loops (§3.0): the same tool call (args hash) 3 times in a row -> inject 'change approach'; the 4th stops.

Builder key: the fingerprint of the report's FIRST hard failure (the one the builder was told to fix). A clean report
resets the streak. Integrator key: the frozenset of all blocking fingerprints (+ CHECK-FAIL entries)."""
from __future__ import annotations

import hashlib
import json

from forge_interfaces.findings import CheckReport


def _first_fp(report: CheckReport):
    f = report.first_hard_failure()
    if f is not None and f.rule == "PART-EXEC-01":
        # exec failures carry no location: key them on (rule, body.py line, exception type) so five DIFFERENT
        # exceptions are not mistaken for one stuck failure (harness refinement of the §3.3.6 key)
        return (f.rule, f.measured.get("line"), (f.msg or "").split(":", 1)[0][:60])
    if f is not None:
        return f.fingerprint()
    if report.check_fail:
        return ("CHECK-FAIL", tuple(sorted(report.check_fail)))
    return None


class StuckDetector:
    """Builder streaks. observe() after every build_part; returns None, 'raise_effort' (3rd consecutive build with the
    same first failure) or 'force_contract_issue' (2 more, i.e. the 5th)."""

    def __init__(self, raise_at: int = 3, force_after: int = 2):
        self.raise_at, self.force_after = raise_at, force_after
        self.key = None
        self.streak = 0

    def observe(self, report: CheckReport) -> str | None:
        key = _first_fp(report)
        if key is None:
            self.key, self.streak = None, 0
            return None
        if key == self.key:
            self.streak += 1
        else:
            self.key, self.streak = key, 1
        if self.streak == self.raise_at:
            return "raise_effort"
        if self.streak >= self.raise_at + self.force_after:
            return "force_contract_issue"
        return None


def node_fingerprint(report: CheckReport) -> frozenset:
    return frozenset([f.fingerprint() for f in report.errors] + [("CHECK-FAIL", c) for c in report.check_fail])


class ConvergenceDetector:
    """Integrator rounds. observe() after every assemble() of a NOT clean report; returns None, 'escalate' (first time
    stuck: restore best, raise effort, one planner re-entry) or 'needs_owner' (stuck again after escalating).
    Stuck = the same node fingerprint 3 rounds in a row, or 2 consecutive rounds whose signature is not strictly
    below the best seen so far."""

    def __init__(self, same_rounds: int = 3, no_improve_rounds: int = 2):
        self.same_rounds, self.no_improve_rounds = same_rounds, no_improve_rounds
        self.best_sig: tuple | None = None
        self.last_fp: frozenset | None = None
        self.same = 0
        self.no_improve = 0
        self.escalated = False
        self.history: list[tuple] = []

    def observe(self, report: CheckReport) -> str | None:
        sig = report.signature()
        fp = node_fingerprint(report)
        self.history.append(sig)
        self.same = self.same + 1 if fp == self.last_fp else 1
        self.last_fp = fp
        if self.best_sig is None or sig < self.best_sig:
            self.best_sig, self.no_improve = sig, 0
        else:
            self.no_improve += 1
        if self.same >= self.same_rounds or self.no_improve >= self.no_improve_rounds:
            self.same, self.no_improve = 0, 0
            if self.escalated:
                return "needs_owner"
            self.escalated = True
            return "escalate"
        return None


def args_hash(tool_name: str, args) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except (TypeError, ValueError):
            pass
    canon = json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{tool_name}\x00{canon}".encode()).hexdigest()[:16]


class RepeatCallDetector:
    """Identical consecutive tool calls. observe() on every executed call: None, 'nudge' (3rd identical call in a row)
    or 'stop' (4th)."""

    def __init__(self, nudge_at: int = 3, stop_at: int = 4):
        self.nudge_at, self.stop_at = nudge_at, stop_at
        self.last: str | None = None
        self.count = 0

    def observe(self, tool_name: str, args_json) -> str | None:
        h = args_hash(tool_name, args_json)
        self.count = self.count + 1 if h == self.last else 1
        self.last = h
        if self.count >= self.stop_at:
            return "stop"
        if self.count == self.nudge_at:
            return "nudge"
        return None
