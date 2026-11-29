# cadforge/catalog/

Fixed-reference seeds (CAD_RULES §12.6): `nema17.yaml`, `bearing_608.yaml`, ... with ports in the part's local frame.
Catalog dimensions are conf U/S until measured from the part the owner actually buys (HARNESS_DESIGN §8 item 12).
PCB references are NOT here: they arrive as `refs/pcb/<name>/{board.step, iface.json}` from pcb_agent.
