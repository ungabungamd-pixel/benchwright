"""forge job records, events, lease state and the /hooks/wake message (HARNESS_DESIGN §3.0, §3.1).

Storage contract (implemented by forge.jobs):
- jobs.db (SQLite): one row per JobRecord (JSON column = JobRecord.model_dump_json()), resumable after a crash:
  non-terminal jobs resume at the first step whose state is not `done`;
- <job dir>/events.jsonl: one JobEvent per line, append-only.

Timestamps are float seconds since the Unix epoch (time.time()), UTC.

SECURITY INVARIANT: wake text is a trusted system event in OpenClaw (webhooks.md L161). WakeMessage builds it ONLY
from validated ids and enums, so LLM output can never reach it.
"""
from __future__ import annotations

import re
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

JOB_ID_RE = r"^[0-9a-f]{4,16}$"
_NAME = r"^[a-z0-9_-]{1,40}$"
_Strict = ConfigDict(extra="forbid")


class JobKind(str, Enum):
    """One lane per kind: forge/lanes/<kind>.py."""
    cad = "cad"
    code = "code"
    copy = "copy"
    translate = "translate"
    vision = "vision"
    consult = "consult"
    regress = "regress"
    media = "media"          # phase 2


class JobState(str, Enum):
    queued = "queued"
    running = "running"
    needs_owner = "needs_owner"          # waiting for job_answer; resumable, not terminal
    paused_backend = "paused_backend"    # llama-swap/Ollama unreachable; resumes automatically when healthy
    done = "done"
    failed = "failed"
    cancelled = "cancelled"


TERMINAL_STATES = frozenset({JobState.done, JobState.failed, JobState.cancelled})


class StepState(str, Enum):
    pending = "pending"
    running = "running"
    done = "done"
    failed = "failed"
    skipped = "skipped"


class Priority(str, Enum):
    """Lease pick order after 'model already hot' (HARNESS_DESIGN §3.0 scheduler)."""
    interactive = "interactive"
    scheduled = "scheduled"
    batch = "batch"          # includes regress

    @property
    def rank(self) -> int:
        return {"interactive": 0, "scheduled": 1, "batch": 2}[self.value]


class ResultStatus(str, Enum):
    """Outcome enum shown in wake text and job_result. Lane-specific meanings:
    cad: clean | clean-no-fcstd | needs_owner | failed;  code: pass | needs_owner | failed;
    copy/translate/vision/consult/regress: ok | needs_owner | failed."""
    clean = "clean"
    clean_no_fcstd = "clean-no-fcstd"
    pass_ = "pass"
    ok = "ok"
    needs_owner = "needs_owner"
    failed = "failed"
    cancelled = "cancelled"
    paused_backend = "paused_backend"


MILESTONE_RE = re.compile(r"^(plan_ready|needs_owner|done|failed|paused_backend|regression"
                          r"|subassembly_clean:[a-z0-9_-]{1,40})$")


class StepRecord(BaseModel):
    """One ordered step of a job. needs_model: None = CPU step (CPU pool), the resident model id = runs now,
    any other id = specialist step (must hold the single lease)."""
    model_config = _Strict
    idx: int = Field(ge=0)
    name: str = Field(pattern=_NAME)
    fn: str = Field(description="dotted path of the lane function, e.g. forge.lanes.cad.s3_parts")
    needs_model: str | None = None
    state: StepState = StepState.pending
    attempts: int = 0
    started_at: float | None = None
    ended_at: float | None = None
    output: dict[str, Any] = Field(default_factory=dict, description="small JSON result; big files go to disk")
    error: str | None = None


class JobResult(BaseModel):
    """What job_result returns. `summary` may contain model text and is NEVER used in wake text."""
    model_config = _Strict
    status: ResultStatus
    summary: str = ""
    numbers: dict[str, Any] = Field(default_factory=dict, description="report numbers taken from job JSON only")
    files: list[str] = Field(default_factory=list, description="outbox paths / links")
    warnings: list[str] = Field(default_factory=list)
    options: list[str] = Field(default_factory=list, description="lettered needs_owner options, recommended first")
    degraded: bool = False
    model: str | None = None


class OwnerAnswer(BaseModel):
    model_config = _Strict
    choice: str = Field(min_length=1)
    note: str = ""
    ts: float


class JobRecord(BaseModel):
    model_config = _Strict
    id: str = Field(pattern=JOB_ID_RE)
    kind: JobKind
    state: JobState = JobState.queued
    priority: Priority = Priority.interactive
    created_at: float
    updated_at: float
    deadline_at: float | None = None
    params: dict[str, Any] = Field(default_factory=dict, description="validated MCP tool input (e.g. cad_start)")
    steps: list[StepRecord] = Field(default_factory=list)
    milestones: list[str] = Field(default_factory=list)
    result: JobResult | None = None
    error: str | None = None
    outbox: str | None = None
    answers: list[OwnerAnswer] = Field(default_factory=list)
    amendments: list[str] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("milestones")
    @classmethod
    def _milestones(cls, v: list[str]) -> list[str]:
        bad = [m for m in v if not MILESTONE_RE.match(m)]
        if bad:
            raise ValueError(f"bad milestones {bad}")
        return v

    @property
    def terminal(self) -> bool:
        return self.state in TERMINAL_STATES

    def next_step(self) -> StepRecord | None:
        """First step that is not done/skipped: where a resumed job continues."""
        return next((s for s in self.steps if s.state not in (StepState.done, StepState.skipped)), None)


class EventType(str, Enum):
    created = "created"
    state = "state"
    step_start = "step_start"
    step_end = "step_end"
    milestone = "milestone"
    llm_call = "llm_call"          # data: model, prompt_n, seconds, finish_reason (timings.prompt_n is logged)
    lease = "lease"
    heartbeat = "heartbeat"
    alert = "alert"                # e.g. "forcing full prompt re-processing", template error
    log = "log"


class JobEvent(BaseModel):
    """One line of events.jsonl."""
    model_config = _Strict
    ts: float
    job_id: str = Field(pattern=JOB_ID_RE)
    type: EventType
    data: dict[str, Any] = Field(default_factory=dict)


class LeaseState(BaseModel):
    """The single specialist lease (HARNESS_DESIGN §3.0). Only one big model is ever in use."""
    model_config = _Strict
    holder: str | None = Field(default=None, pattern=JOB_ID_RE)
    model: str | None = None
    granted_at: float | None = None
    last_specialist_step_at: float | None = None
    hot_models: list[str] = Field(default_factory=list)


class WakeMessage(BaseModel):
    """POST <gateway>/hooks/wake body, composed only from ids and enums."""
    model_config = _Strict
    job_id: str = Field(pattern=JOB_ID_RE)
    kind: JobKind
    milestone: str
    status: ResultStatus | None = None
    agent_id: str = Field(default="local", pattern=_NAME)
    mode: Literal["now"] = "now"

    @field_validator("milestone")
    @classmethod
    def _milestone(cls, v: str) -> str:
        if not MILESTONE_RE.match(v):
            raise ValueError(f"bad milestone {v!r}")
        return v

    def text(self) -> str:
        st = f" status={self.status.value}" if self.status is not None else ""
        return (f"[forge] job {self.job_id} {self.kind.value} milestone={self.milestone}{st}. "
                f'Call forge__job_result(job_id="{self.job_id}").')

    def payload(self) -> dict:
        return {"text": self.text(), "mode": self.mode, "agentId": self.agent_id}
