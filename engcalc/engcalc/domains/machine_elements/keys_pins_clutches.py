"""Shaft-hub connections and friction drives: DIN 6885 parallel keys (size lookup and stresses) and disc
(plate) clutch torque by uniform wear or uniform pressure. Pins in shear/bearing: mechanics_solids.pin_shear_bearing."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, calculator, cite

from ._common import band_values, shig

KEYS = shig("Sec. 7-7 (Miscellaneous Shaft Components: keys and pins): F = T / r, key shear tau = F / (t l), "
            "crushing (bearing) on half the key height sigma = F / (t l / 2); Ssy = 0.577 Sy")
CLUTCH = shig("Sec. 16-5 (Frictional-Contact Axial Clutches): uniform wear F = pi pa d (D - d)/2, T = F f (D + d)/4; "
              "uniform pressure F = pi pa (D^2 - d^2)/4, T = F f (D^3 - d^3)/(3 (D^2 - d^2))")


@calculator(
    id="parallel_key_size_din6885",
    title="Parallel key size for a shaft diameter (DIN 6885-1): width, height, keyway depths",
    description="Standard parallel key cross-section b x h and the keyway depths in the shaft (t1) and hub (t2) "
                "for a shaft diameter from 6 to 130 mm (DIN 6885-1 / ISO R773 series).",
    inputs=[Input("shaft_diameter", "mm", "shaft diameter", gt=6, max=130, range_note="DIN 6885-1 table covers over "
                                                                                    "6 up to 130 mm")],
    outputs=[Output("key_width", "mm", "key width b"), Output("key_height", "mm", "key height h"),
             Output("shaft_keyway_depth", "mm", "keyway depth in the shaft t1"),
             Output("hub_keyway_depth", "mm", "keyway depth in the hub t2")],
    formula=["b, h, t1, t2 = table(DIN 6885-1, shaft diameter band 'over a up to b')"],
    assumptions=["form A/B parallel keys, normal series", "verify keyway tolerances (P9/N9/JS9) separately"],
    citations=[cite("DIN 6885-1:1968, Drive type fastenings without taper action - Parallel keys, keyways, deep "
                    "pattern", "Table 1")],
    confidence="medium",
    tags=["key", "keyway", "parallel key", "din 6885", "key size", "shaft key", "feather key"],
    golden=[
        Golden({"shaft_diameter": "25 mm"}, {"key_width": 8.0, "key_height": 7.0, "shaft_keyway_depth": 4.0,
                                             "hub_keyway_depth": 3.3},
               source="DIN 6885-1: shaft over 22 to 30 mm -> 8 x 7 key, t1 = 4.0, t2 = 3.3 mm", kind="standard"),
        Golden({"shaft_diameter": "40 mm"}, {"key_width": 12.0, "key_height": 8.0},
               source="DIN 6885-1: shaft over 38 to 44 mm -> 12 x 8 key", kind="standard"),
        Golden({"shaft_diameter": "150 mm"}, raises="RangeError", source="above the table", kind="hand"),
    ],
)
def parallel_key_size_din6885(shaft_diameter):
    v = band_values("machine_elements.din6885_parallel_keys", shaft_diameter, ["b", "h", "t1", "t2"],
                    what="shaft diameter")
    return {"key_width": v["b"], "key_height": v["h"], "shaft_keyway_depth": v["t1"], "hub_keyway_depth": v["t2"]}


@calculator(
    id="parallel_key_stresses",
    title="Parallel key shear and bearing (crushing) stress and factors of safety for a torque",
    description="Force on a shaft key from the torque, the key shear stress over b x l and the bearing (crushing) "
                "stress on half the key height, with factors of safety against the key material yield strength "
                "(shear via Ssy = 0.577 Sy). Also the key length needed for a design factor.",
    inputs=[Input("torque", "N*m", "transmitted torque", gt=0), Input("shaft_diameter", "mm", "shaft diameter", gt=0),
            Input("key_width", "mm", "key width b", gt=0), Input("key_height", "mm", "key height h", gt=0),
            Input("key_length", "mm", "effective (bearing) key length l", gt=0),
            Input("key_yield_strength", "MPa", "yield strength Sy of the key (weakest of key, shaft, hub)", gt=0),
            Input("design_factor", "1", "design factor for the required-length output", default=2.0,
                  default_note="a typical static design factor (user choice)", gt=1, max=10)],
    outputs=[Output("force", "N", "tangential force at the shaft surface F = 2T/d"),
             Output("shear_stress", "MPa", "key shear stress F/(b l)"),
             Output("bearing_stress", "MPa", "bearing stress F/(l h/2)"),
             Output("shear_safety_factor", "1", "0.577 Sy / tau"),
             Output("bearing_safety_factor", "1", "Sy / sigma_bearing"),
             Output("required_length", "mm", "key length for the design factor (larger of shear and bearing)")],
    formula=[("F = T / (d/2);  tau = F / (b l);  sigma = F / (l h / 2);  Ssy = 0.577 Sy", KEYS),
             "l_req = n F / max-allowable: max(n F/(0.577 Sy b), 2 n F/(Sy h))"],
    assumptions=["torque transmitted at the shaft surface radius", "uniform load along the key length",
                 "half the key height bears on the shaft / hub", "static load"],
    citations=[KEYS],
    confidence="high",
    tags=["key stress", "keyway", "key shear", "key crushing", "key length", "parallel key"],
    golden=[
        Golden({"torque": "100 N*m", "shaft_diameter": "25 mm", "key_width": "8 mm", "key_height": "7 mm",
                "key_length": "30 mm", "key_yield_strength": "400 MPa"},
               {"force": 8000.0, "shear_stress": 33.33333, "bearing_stress": 76.19048, "shear_safety_factor": 6.924,
                "bearing_safety_factor": 5.25, "required_length": 11.42857}, rel_tol=2e-6,
               source="hand: F = 100/0.0125 = 8000 N; tau = 8000/(8*30) = 33.333 MPa; sigma = 8000/(30*3.5) = 76.190 MPa; "
                      "ns = 0.577*400/33.333 = 6.924; nb = 400/76.190 = 5.25; l_req = max(2*8000/(230.8*8), 2*2*8000/"
                      "(400*7)) = max(8.666, 11.429) = 11.429 mm", kind="hand"),
        Golden({"torque": "4200 lbf*in", "shaft_diameter": "1.4375 in", "key_width": "0.375 in",
                "key_height": "0.375 in", "key_length": "1.25 in", "key_yield_strength": "65 ksi"},
               {"force": "5843.48 lbf", "shear_safety_factor": 3.008562, "bearing_safety_factor": 2.607073},
               rel_tol=2e-6,
               source="hand (Shigley 10e Example 7-6 data: 1 7/16 in shaft, 40 hp at 600 rpm -> T = 4200 lbf*in, 3/8 in "
                      "square 1020 CD key Sy = 65 kpsi): F = 4200/0.71875 = 5843.48 lbf; tau = 5843.48/(0.375*1.25) = "
                      "12466 psi -> 0.577*65000/12466 = 3.00856; sigma = 24932 psi -> 2.60707", kind="hand"),
    ],
)
def parallel_key_stresses(torque, shaft_diameter, key_width, key_height, key_length, key_yield_strength,
                          design_factor):
    f = torque * 1000.0 / (shaft_diameter / 2)
    tau = f / (key_width * key_length)
    sb = f / (key_length * key_height / 2)
    ssy = 0.577 * key_yield_strength
    lreq = max(design_factor * f / (ssy * key_width), design_factor * f / (key_yield_strength * key_height / 2))
    out = {"force": f, "shear_stress": tau, "bearing_stress": sb, "shear_safety_factor": ssy / tau,
           "bearing_safety_factor": key_yield_strength / sb, "required_length": lreq}
    if key_length > 1.5 * shaft_diameter:
        out["_warnings"] = ["key longer than 1.5 x shaft diameter: twisting of the shaft loads the key unevenly "
                            "(Shigley Sec. 7-7); consider two keys or a spline"]
    return out


@calculator(
    id="disc_clutch_torque",
    title="Disc (plate) clutch or brake torque capacity: uniform wear or uniform pressure",
    description="Torque capacity and actuating force of an axial disc clutch or disc brake with annular friction "
                "faces (outer diameter D, inner d), by the uniform-wear (worn-in, conservative) or uniform-pressure "
                "(new) model, for one or more friction surfaces. Give the actuating force or the maximum pressure.",
    inputs=[Input("outer_diameter", "mm", "outer diameter of the friction face D", gt=0),
            Input("inner_diameter", "mm", "inner diameter of the friction face d", gt=0),
            Input("friction", "1", "coefficient of friction f", gt=0, max=1),
            Input("actuating_force", "N", "axial clamping force (give this OR max_pressure)", optional=True, gt=0),
            Input("max_pressure", "MPa", "maximum allowable lining pressure pa (give this OR actuating_force)",
                  optional=True, gt=0),
            Input("friction_surfaces", "1", "number of friction surfaces (pairs of faces)", integer=True, min=1,
                  max=50, default=1, default_note="single-plate brake face; a single-plate clutch has 2"),
            Input("model", description="pressure distribution model",
                  choices={"uniform_wear": "worn-in: p r = const (conservative, Shigley)",
                           "uniform_pressure": "new: p = const"}, default="uniform_wear",
                  default_note="uniform wear is the conservative design assumption (Shigley Sec. 16-5)")],
    outputs=[Output("torque", "N*m", "torque capacity (all surfaces)"),
             Output("actuating_force", "N", "axial clamping force"),
             Output("max_pressure", "MPa", "maximum lining pressure")],
    formula=[("uniform wear: F = pi pa d (D - d) / 2;  T = N F f (D + d) / 4", CLUTCH),
             ("uniform pressure: F = pi pa (D^2 - d^2) / 4;  T = N F f (D^3 - d^3) / (3 (D^2 - d^2))", CLUTCH)],
    constraints=[Constraint.exactly(1, ["actuating_force", "max_pressure"]),
                 Constraint("outer_diameter > inner_diameter", lambda v: v["outer_diameter"] > v["inner_diameter"],
                            fix="D must exceed d")],
    assumptions=["flat annular faces, constant friction coefficient", "uniform wear: maximum pressure at the inner "
                 "radius"],
    citations=[CLUTCH],
    confidence="high",
    tags=["clutch", "disc brake", "plate clutch", "friction torque", "clamping force", "uniform wear"],
    golden=[
        Golden({"outer_diameter": "200 mm", "inner_diameter": "100 mm", "friction": 0.3, "max_pressure": "0.5 MPa",
                "friction_surfaces": 2}, {"actuating_force": 7853.982, "torque": 353.4292}, rel_tol=2e-6,
               source="hand: F = pi*0.5*100*(200 - 100)/2 = 7853.98 N; T = 2*7853.98*0.3*300/4 = 353429 N*mm = 353.43 "
                      "N*m", kind="hand"),
        Golden({"outer_diameter": "200 mm", "inner_diameter": "100 mm", "friction": 0.3, "max_pressure": "0.5 MPa",
                "friction_surfaces": 2, "model": "uniform_pressure"},
               {"actuating_force": 11780.97, "torque": 549.7787}, rel_tol=2e-6,
               source="hand: F = pi*0.5*(40000 - 10000)/4 = 11781.0 N; T = 2*11781.0*0.3*(8e6 - 1e6)/(3*30000) = 549.78 "
                      "N*m", kind="hand"),
        Golden({"outer_diameter": "200 mm", "inner_diameter": "100 mm", "friction": 0.3, "actuating_force": "5000 N"},
               {"max_pressure": 0.3183099, "torque": 112.5}, rel_tol=2e-6,
               source="hand: pa = 2*5000/(pi*100*100) = 0.31831 MPa; T = 5000*0.3*300/4 = 112500 N*mm", kind="hand"),
    ],
)
def disc_clutch_torque(outer_diameter, inner_diameter, friction, actuating_force, max_pressure, friction_surfaces,
                       model):
    big, small, f, n = outer_diameter, inner_diameter, friction, friction_surfaces
    if model == "uniform_wear":
        k = math.pi * small * (big - small) / 2
        arm = (big + small) / 4
    else:
        k = math.pi * (big ** 2 - small ** 2) / 4
        arm = (big ** 3 - small ** 3) / (3 * (big ** 2 - small ** 2))
    if actuating_force is None:
        actuating_force = k * max_pressure
    else:
        max_pressure = actuating_force / k
    return {"torque": n * actuating_force * f * arm / 1000.0, "actuating_force": actuating_force,
            "max_pressure": max_pressure}


COUPLING = shig("Sec. 8-12 (Bolted and Riveted Joints Loaded in Shear): bolts on a circle under a pure moment carry "
                "F = M r / sum(r^2) = T / (n R) each; friction (slip-critical) capacity mu Fi per bolt per interface")


@calculator(
    id="flange_coupling_capacity",
    title="Rigid flange coupling: bolt shear force/stress and friction slip torque",
    description="Bolted rigid flange coupling transmitting a torque: shear force and stress in each bolt on the "
                "bolt circle (bolts in shear), factor of safety against an allowable bolt shear strength, and the "
                "torque the coupling can carry by friction from the bolt preload before slipping.",
    inputs=[Input("torque", "N*m", "transmitted torque", gt=0),
            Input("bolt_count", "1", "number of bolts n", integer=True, min=2, max=64),
            Input("bolt_circle_diameter", "mm", "bolt circle diameter", gt=0),
            Input("bolt_shear_diameter", "mm", "bolt diameter at the shear plane (shank, or minor diameter if threads "
                  "cross the joint)", gt=0),
            Input("bolt_shear_strength", "MPa", "allowable / yield shear strength of the bolt (for a factor of safety)",
                  optional=True, gt=0),
            Input("preload", "N", "bolt preload Fi (for the friction capacity)", optional=True, gt=0),
            Input("friction", "1", "friction coefficient between the flanges (for the friction capacity)",
                  optional=True, gt=0, max=1)],
    outputs=[Output("bolt_force", "N", "shear force per bolt F = 2 T / (n D_bc)"),
             Output("bolt_shear_stress", "MPa", "average shear stress per bolt"),
             Output("shear_safety_factor", "1", "bolt shear strength / stress (0 if no strength given)"),
             Output("friction_slip_torque", "N*m", "slip torque mu n Fi D_bc / 2 (0 if preload/friction not given)")],
    formula=[("F = T / (n R),  R = D_bc / 2;  tau = F / (pi d^2 / 4)", COUPLING),
             ("T_slip = mu n Fi R", COUPLING)],
    constraints=[Constraint("preload and friction together", lambda v: (v["preload"] is None) == (v["friction"] is None),
                            fix="give both preload and friction for the slip torque, or neither")],
    assumptions=["equal bolts, equally spaced on one circle", "single shear plane between the flanges",
                 "load shared equally (fitted bolts) or carried by friction (slip-critical), not both"],
    citations=[COUPLING],
    confidence="high",
    tags=["flange coupling", "coupling bolts", "shaft coupling", "bolt circle", "slip torque", "rigid coupling"],
    golden=[
        Golden({"torque": "500 N*m", "bolt_count": 6, "bolt_circle_diameter": "100 mm", "bolt_shear_diameter": "10 mm",
                "bolt_shear_strength": "200 MPa"},
               {"bolt_force": 1666.667, "bolt_shear_stress": 21.22066, "shear_safety_factor": 9.424778,
                "friction_slip_torque": 0.0}, rel_tol=2e-6,
               source="hand: F = 2*500000/(6*100) = 1666.67 N; tau = 1666.67/(pi*100/4) = 21.2207 MPa; n = 200/21.2207 "
                      "= 9.42478", kind="hand"),
        Golden({"torque": "500 N*m", "bolt_count": 6, "bolt_circle_diameter": "100 mm", "bolt_shear_diameter": "10 mm",
                "preload": "20 kN", "friction": 0.2}, {"friction_slip_torque": 1200.0}, rel_tol=1e-9,
               source="hand: T_slip = 0.2*6*20000*0.05 = 1200 N*m", kind="hand"),
    ],
)
def flange_coupling_capacity(torque, bolt_count, bolt_circle_diameter, bolt_shear_diameter, bolt_shear_strength,
                             preload, friction):
    r = bolt_circle_diameter / 2
    f = torque * 1000.0 / (bolt_count * r)
    tau = f / (math.pi * bolt_shear_diameter ** 2 / 4)
    slip = friction * bolt_count * preload * r / 1000.0 if preload is not None else 0.0
    out = {"bolt_force": f, "bolt_shear_stress": tau,
           "shear_safety_factor": bolt_shear_strength / tau if bolt_shear_strength is not None else 0.0,
           "friction_slip_torque": slip}
    if preload is not None and slip < torque:
        out["_warnings"] = ["the friction capacity is below the torque: the flanges slip and the bolts go into shear"]
    return out
