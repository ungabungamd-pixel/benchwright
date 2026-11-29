"""A stand-in model for the specialist roles: right answers, wrong answers and unsafe code, no Lemonade."""
from benchwright.design.llm import DesignLLM

GOOD_FINGER = '''
def finger(r, tip_x, tip_z, t, w):
    dx, dz = tip_x - r, tip_z
    ln = math.hypot(dx, dz)
    nx, nz = -dz / ln * w / 2, dx / ln * w / 2
    arm = (cq.Workplane("XZ").polyline([(r + nx, nz), (tip_x + nx, tip_z + nz), (tip_x - nx, tip_z - nz),
                                        (r - nx, -nz)]).close().extrude(t / 2, both=True))
    hook = cq.Workplane("XZ").center(tip_x + 2, tip_z + 6).rect(10, 16).extrude(t / 2, both=True)
    return arm.union(hook)
'''
SHORT_FINGER = GOOD_FINGER.replace("(tip_x + nx, tip_z + nz), (tip_x - nx, tip_z - nz)",
                                   "(r + nx + 5, nz - 5), (r - nx + 5, -nz - 5)").replace(
    "center(tip_x + 2, tip_z + 6)", "center(r + 5, -5)")
# What a CadQuery-tuned 7B wrote in the bake-off: a solid block from the pivot to the tip, no arm and no hook.
BLOCK_FINGER = """
def finger(r, tip_x, tip_z, t, w):
    p = cq.Workplane('XZ').moveTo(r, 0)
    p = p.lineTo(tip_x, 0).lineTo(tip_x, tip_z).lineTo(r, tip_z).lineTo(r, 0)
    return p.close().extrude(t / 2, both=True)
"""
UNSAFE = "import os\ndef finger(r, tip_x, tip_z, t, w):\n    os.system('echo hi')\n    return cq.Workplane('XY').box(1,1,1)\n"


class FakeSpecialists(DesignLLM):
    mode = "live"

    def __init__(self, cad=GOOD_FINGER, pcb_right=True, fw_right=True):
        self.cad, self.pcb_right, self.fw_right = cad, pcb_right, fw_right
        self._calls = []

    @property
    def calls(self):
        return self._calls

    def ask_json(self, role, system, user, schema, *, name, images=None):
        ans = None
        if name == "cad_jaw":
            ans = {"code": self.cad}
        elif name == "board_review":
            import json
            from benchwright.design import board as B
            nets = json.loads(user)["nets"]
            out = []
            from benchwright.design.ledger import Ledger
            for n in nets:
                w = Ledger().calc("trace_current_ipc2221", {"current": f"{min(n['current_a'], 35):.3f} A",
                                                            "temp_rise": "30.0 K", "copper_weight": "2.0 oz/ft^2",
                                                            "layer": "external"})["width"] * 1.1
                out.append({"net": n["net"], "min_width_mm": w if self.pcb_right else w / 3,
                            "verdict": "ok" if n["routed_width_mm"] >= w else "too_narrow"})
            ans = {"nets": out}
        elif name == "firmware_claw":
            import json
            grab = json.loads(user)["grab_pulse_us_for_that_travel"]
            ans = {"params": {"GRIP_ENABLE": 1, "GRIP_TYPE": 1, "SERVO9_FUNCTION": 28, "GRIP_GRAB": grab,
                              "GRIP_RELEASE": 1000, "GRIP_NEUTRAL": 1000, "RNGFND1_TYPE": 16 if self.fw_right else 7,
                              "RNGFND1_ADDR": 41, "RNGFND1_MAX_CM": 400, "RNGFND1_ORIENT": 25}}
        self._calls.append({"name": name, "role": role, "model": f"fake-{role}", "answer": str(ans)[:200],
                            "seconds": 0.0, "sent": user[:200]})
        if self.on_call:
            self.on_call(self._calls[-1])
        return ans
