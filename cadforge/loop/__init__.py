"""cadforge LLM loops (HARNESS_DESIGN §3.3.2 pipeline S0-S8, §3.3.6-§3.3.9 tools/prompts/budgets).

Phase 1 = PLUMBING against Ollama 8-9B models (HARNESS_DESIGN §6.1 P3): tool-call parsing, code-block coercion,
report size, stuck detection, the needs_owner path, checkpoint/resume. NOT a capability test - 8B models will fail
most parts, and the loop must end needs_integrator/needs_owner correctly with 0 false clean.

  llm.py                 OllamaClient (wraps harness.core.chat unchanged), ScriptedLLM (tests)
  tools.py prompts.py    tool JSON schemas + system prompts (verbatim from the design)
  intake.py              S0  DesignBrief (response_format json_schema)
  planner.py             S1  propose_tree / finalize_tree
  interface_designer.py  S2  propose_interfaces / finalize_interfaces (I1-I8, then locked)
  builder.py             S3  build_part / inspect_part / lookup_standard / submit_part / report_contract_issue
  integrator.py          S4/S5 assemble / inspect_failure / apply_change_orders / export / finish
  report.py              S8  owner report (numbers only from the job JSON)
  stuck.py               stuck + convergence detectors
  pipeline.py            stage functions forge.lanes.cad wraps as job steps
"""
