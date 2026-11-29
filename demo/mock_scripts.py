"""Scripted model turns for `benchwright demo --mock` and the tests. The mock replays these instead of a model;
numbers in the final answers are filled from engcalc's tool results ({last:...}), never written here."""

ROUTE_PROMPTS = [
    ("What torque for a zinc-plated M8 bolt at 12 kN preload?", False),
    ("Trace width for 3 A on an external layer, 1 oz copper, 10 K rise?", False),
    ("Write a CadQuery script for a 40 x 5 mm flat bar, 120 mm long.", False),
    ("Is this bracket strong enough?", True),
    ("What's a good name for my workshop?", False),
]

SCRIPTS = [
    {"match": "zinc-plated M8", "turns": [
        {"tool_calls": [{"name": "calc_search", "arguments": {"query": "bolt tightening torque for preload"}}]},
        # first try forgets the friction condition; engcalc answers CONSTRAINT_VIOLATED with the fix
        {"tool_calls": [{"name": "calc_run", "arguments": {
            "id": "machine_elements.bolt_torque_preload", "inputs": {"thread": "M8", "preload": "12 kN"}}}]},
        {"tool_calls": [{"name": "calc_run", "arguments": {
            "id": "machine_elements.bolt_torque_preload",
            "inputs": {"thread": "M8", "preload": "12 kN", "condition": "zinc_plated"}}}]},
        {"content": "Tighten it to {last:outputs.torque.text} (K = {last:outputs.k.text} for zinc-plated threads). "
                    "That puts the bolt at {last:outputs.preload_stress.text} preload stress. "
                    "Source: machine_elements.bolt_torque_preload, Shigley's Mechanical Engineering Design."}]},
    {"match": "Trace width for 3 A", "turns": [
        {"tool_calls": [{"name": "calc_search", "arguments": {"query": "pcb trace width for current",
                                                              "domain": "pcb_signal"}}]},
        {"tool_calls": [{"name": "calc_run", "arguments": {
            "id": "pcb_signal.trace_current_ipc2221",
            "inputs": {"current": "3 A", "temp_rise": "10 K", "copper_weight": "1 oz/ft^2",
                       "layer": "external"}}}]},
        {"content": "Use at least {last:outputs.width.text} ({last:outputs.width_mil.text}) for 3 A with a 10 K "
                    "rise on an external 1 oz layer. Source: IPC-2221 via pcb_signal.trace_current_ipc2221."}]},
    {"match": "Read this engineering drawing", "turns": [
        {"content": '```json\n{"part": "cantilever bracket", "material": "6061-T6 aluminium", '
                    '"length": {"value": 120, "unit": "mm", "confidence": 0.95}, '
                    '"width": {"value": 40, "unit": "mm", "confidence": 0.9}, '
                    '"thickness": {"value": 5, "unit": "mm", "confidence": 0.65}, '
                    '"load": {"value": 150, "unit": "N", "confidence": 0.95}, '
                    '"notes": "thickness dimension is small on the drawing"}\n```'}]},
]


def install(mock) -> None:
    for s in SCRIPTS:
        mock.add_script(s["match"], s["turns"])
