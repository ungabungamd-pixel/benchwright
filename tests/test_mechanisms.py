"""The printed mechanisms for the servo blocks build as one valid solid per part, and no printed part overlaps another
or a servo, for both servo classes. Needs the CAD extra."""
import unittest
from types import SimpleNamespace

try:
    import cadquery  # noqa: F401
    HAVE_CAD = True
except Exception:
    HAVE_CAD = False


@unittest.skipUnless(HAVE_CAD, "needs the CAD extra")
class Mechanisms(unittest.TestCase):
    def check(self, parts, placed):
        from benchwright.design.general.review import _box_solid, _placed_solid
        for p in parts:
            self.assertTrue(p["shape"].val().isValid(), p["name"])
            self.assertEqual(len(p["shape"].solids().vals()), 1, p["name"])
        sol = [(p["name"], _placed_solid(p)) for p in parts] + [(b["name"], _box_solid(b)) for b in placed]
        for i in range(len(sol)):
            for j in range(i + 1, len(sol)):
                self.assertLess(sol[i][1].intersect(sol[j][1]).Volume(), 1.0, f"{sol[i][0]} / {sol[j][0]}")

    def test_every_mechanism_for_both_servo_sizes(self):
        from benchwright.design.general import mechanisms as M
        ctx = SimpleNamespace(spec=SimpleNamespace(request="a pan tilt camera mount"))
        for name in ("MG996R Metal Gear Servo", "MG90S 9G Micro Servo"):
            line = {"role": "servo", "name": name, "dims_mm": None}
            with self.subTest(name):
                sub = {"name": "pan tilt", "block": "positioner", "parts": [line], "numbers": {"servos": 2},
                       "params": {}}
                parts, placed = M.pan_tilt(ctx, sub, "pla")
                self.check(parts, placed)
                self.assertEqual(len(placed), 2)
                self.check(*M.servo_bank(ctx, sub, "pla", 5, 40.0))
                grip = {"name": "claw", "block": "grip", "parts": [dict(line, role="gripper servo")],
                        "numbers": {}, "params": {}}
                self.check(*M.gripper(ctx, grip, "pla"))
        std = {"role": "servo", "name": "MG996R Metal Gear Servo", "dims_mm": None}
        arm = {"name": "arm", "block": "arm", "numbers": {"link_mm": 120, "lifting_joints": 3}, "params": {},
               "parts": [dict(std, role=r) for r in ("wrist servo", "elbow servo", "shoulder servo", "base servo")]}
        parts, placed = M.arm(ctx, arm, "pla")
        self.check(parts, placed)
        self.assertEqual(sum(1 for p in parts if p["name"].startswith("link_")), 3)
        self.assertEqual(len(placed), 4)

    def test_servo_size_from_listing(self):
        from benchwright.design.general.mechanisms import servo_size
        s = servo_size({"name": "Some Servo", "dims_mm": [40.0, 20.0, 38.0]})
        self.assertEqual((s["L"], s["W"], s["H"]), (38.0, 20.0, 40.0))
        self.assertTrue(servo_size({"name": "SG90 9g micro servo"})["micro"])


if __name__ == "__main__":
    unittest.main()
