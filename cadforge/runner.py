"""In-sandbox entry point: `python -I -m cadforge.runner body.py report.json` (HARNESS_DESIGN §3.0 Sandbox).

Executes body.py with cq, Vector, Location and P (read-only params dict) predefined, expects exactly ONE solid in
`result`, writes part.brep + a plain-JSON raw report. RUNS UNTRUSTED CODE: import only the stdlib and cadquery here
(on the box only /venv and /cadforge are bound into bwrap); the parent process validates the JSON into
forge_interfaces types - never trust it inside the sandbox."""
from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("P1/P3")


if __name__ == "__main__":
    raise SystemExit(main())
