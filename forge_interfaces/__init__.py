"""Shared interfaces of forge-stack: the data types the components exchange. See INTERFACES.md.

Change control: this package is shared by every component builder. Changes must be ADDITIVE (new optional fields,
new enum members, new models); renaming or removing anything breaks other components. Component-private data
goes in the `meta: dict` fields, not in new top-level fields.

Modules:
  geometry  Vec3, BBox, Mat4, Envelope, Frame
  findings  Severity, Conf, Level, Finding, CheckReport, ValidationResult, failure_class
  cad       Port, Mate, Fastener, Param, NodeSpec (node.yaml), Contract (contract.yaml), ProjectTree
            (project.yaml), DesignBrief (brief.json), ChangeOrder, BuildReport, AssemblyReport, RuleRow, LookupResult
  approval  WAIVER_REASON_MAX, check_waiver_reason (a waiver reason is what the owner's approval card shows in full)
  pcb       PcbIface (iface.json from pcb_export_step)
  jobs      JobRecord, StepRecord, JobEvent, JobResult, LeaseState, WakeMessage
  llm       LLMResult, LLMClient protocol, assistant_msg, tool_msg
  sandbox   SandboxSpec, SandboxResult (untrusted-code runner contract)
  layout    ProjectLayout, ForgeHome (on-disk paths)
  env       host paths/endpoints from env vars; import_harness_core()
  yamlio    load_model / save_model / dump_model
  mcp_compat FastMCP import shim for mcp 1.x / 2.x
"""
SCHEMA_VERSION = "forge-interfaces/1"

from forge_interfaces.findings import (  # noqa: E402
    CheckReport, Conf, FailureClass, Finding, Level, Severity, ValidationResult, failure_class,
)
from forge_interfaces.geometry import BBox, Envelope, Frame, Mat4, Vec3  # noqa: E402

__all__ = ["SCHEMA_VERSION", "CheckReport", "Conf", "FailureClass", "Finding", "Level", "Severity",
           "ValidationResult", "failure_class", "BBox", "Envelope", "Frame", "Mat4", "Vec3"]
