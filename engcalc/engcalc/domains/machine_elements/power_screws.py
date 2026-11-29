"""Power screws and lead / ball screws (Shigley 10e Sec. 8-2): raise and lower torque, efficiency,
self-locking, thread stresses, and torque from an efficiency for ball screws and linear actuators."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._common import shig

PSCREW = shig("Sec. 8-2 (The Mechanics of Power Screws): raising torque TR = (F dm/2)(l + pi f dm sec(a))/(pi dm - "
              "f l sec(a)) + F fc dc/2, lowering torque TL = (F dm/2)(pi f dm sec(a) - l)/(pi dm + f l sec(a)) + "
              "F fc dc/2, self-locking pi f dm sec(a) > l, efficiency e = F l / (2 pi TR); Example 8-1")
PSTRESS = shig("Sec. 8-2: body shear tau = 16 T/(pi dr^3), axial sigma = 4 F/(pi dr^2), thread bearing sigma_B = "
               "-2 (0.38 F)/(pi dm nt p), root bending sigma_b = 6 (0.38 F)/(pi dr nt p); first thread carries 0.38 F")
EFF = shig("Sec. 8-2, Eq. 8-4: efficiency e = F l / (2 pi T), rearranged T = F l / (2 pi e)")

FORMS = {"square": ("square thread (alpha = 0)", 0.0),
         "acme": ("Acme thread, 29 deg included (alpha = 14.5 deg)", 14.5),
         "iso_trapezoidal": ("ISO metric trapezoidal (Tr), 30 deg included (alpha = 15 deg)", 15.0)}


@calculator(
    id="power_screw_torque",
    title="Power / lead screw torque to raise and lower a load, efficiency, self-locking",
    description="Torque to raise and to lower a load with a square, Acme or trapezoidal power screw (lead screws "
                "like T8 on 3D printers and CNC), including thrust-collar friction; efficiency and self-locking "
                "check. Give the load to get the torque, or the available torque to get the load it can raise.",
    inputs=[Input("major_diameter", "mm", "screw major diameter d", gt=0),
            Input("pitch", "mm", "thread pitch p", gt=0),
            Input("starts", "1", "number of thread starts (lead = starts x pitch)", integer=True, min=1, max=10,
                  default=1, default_note="single-start screw"),
            Input("thread_form", description="thread form", choices={k: v[0] for k, v in FORMS.items()}),
            Input("friction", "1", "thread friction coefficient f (see machine_elements.screw_thread_friction)",
                  gt=0, max=0.5),
            Input("collar_friction", "1", "thrust collar friction fc", default=0.0,
                  default_note="0 = no thrust collar (e.g. rolling thrust bearing)", min=0, max=0.5),
            Input("collar_diameter", "mm", "mean collar diameter dc", default="0 mm", default_note="no collar", min=0),
            Input("load", "N", "axial load F (give this OR torque)", optional=True, gt=0),
            Input("torque", "N*m", "available raising torque (give this OR load)", optional=True, gt=0)],
    outputs=[Output("raise_torque", "N*m", "torque to raise the load TR"),
             Output("lower_torque", "N*m", "torque to lower the load TL (negative = load drives the screw)"),
             Output("load", "N", "axial load"),
             Output("efficiency", "1", "raising efficiency F l / (2 pi TR)"),
             Output("self_locking", "bool", "true if the load cannot back-drive the screw"),
             Output("lead", "mm", "lead l"), Output("mean_diameter", "mm", "mean (pitch) diameter dm = d - p/2"),
             Output("lead_angle", "deg", "lead angle")],
    formula=[("dm = d - p/2;  l = n p;  alpha = half thread angle", PSCREW),
             ("TR = (F dm/2)(l + pi f dm sec a)/(pi dm - f l sec a) + F fc dc/2", PSCREW),
             ("TL = (F dm/2)(pi f dm sec a - l)/(pi dm + f l sec a) + F fc dc/2", PSCREW),
             ("e = F l / (2 pi TR);  self-locking if pi f dm sec a > l", PSCREW)],
    constraints=[Constraint.exactly(1, ["load", "torque"])],
    assumptions=["dm = d - p/2 (square, Acme, ISO trapezoidal)", "steady motion (running friction)",
                 "collar friction at the mean collar diameter"],
    citations=[PSCREW],
    confidence="high",
    tags=["lead screw", "power screw", "acme", "trapezoidal", "t8", "screw jack", "raise torque", "self locking",
          "linear actuator", "back drive"],
    golden=[
        Golden({"major_diameter": "32 mm", "pitch": "4 mm", "starts": 2, "thread_form": "square", "friction": 0.08,
                "collar_friction": 0.08, "collar_diameter": "40 mm", "load": "6.4 kN"},
               {"raise_torque": 26.18, "lower_torque": 9.77, "efficiency": 0.311, "mean_diameter": 30.0, "lead": 8.0},
               rel_tol=1e-3,
               source="Shigley 10e Example 8-1 (square thread 32 mm x 4 mm double, f = fc = 0.08, dc = 40 mm, F = 6.4 "
                      "kN): dm = 30 mm, l = 8 mm, TR = 15.94 + 10.24 = 26.18 N*m, TL = -0.466 + 10.24 = 9.77 N*m, "
                      "e = 0.311", kind="published"),
        Golden({"major_diameter": "8 mm", "pitch": "2 mm", "starts": 4, "thread_form": "iso_trapezoidal",
                "friction": 0.15, "load": "200 N"},
               {"raise_torque": 0.3851075, "lower_torque": -0.1381401, "efficiency": 0.6612385, "self_locking": False},
               rel_tol=2e-6,
               source="hand (T8 lead screw, 4 starts, lead 8 mm): dm = 7; sec15 = 1.035276; TR = 700*(8 + pi*0.15*7*"
                      "1.035276)/(pi*7 - 0.15*8*1.035276) = 385.108 N*mm; TL = 700*(3.415034 - 8)/(21.99115 + 1.242331) "
                      "= -138.140 N*mm; e = 200*8/(2 pi*385.108) = 0.66124", kind="hand"),
        Golden({"major_diameter": "8 mm", "pitch": "2 mm", "starts": 4, "thread_form": "iso_trapezoidal",
                "friction": 0.15, "torque": "0.5 N*m"}, {"load": 259.6677}, rel_tol=2e-6,
               source="hand: F = 0.5/0.3851075*200 = 259.668 N (TR is linear in F)", kind="hand"),
    ],
)
def power_screw_torque(major_diameter, pitch, starts, thread_form, friction, collar_friction, collar_diameter, load,
                       torque):
    dm = major_diameter - pitch / 2
    lead = starts * pitch
    sec = 1 / math.cos(math.radians(FORMS[thread_form][1]))
    f = friction
    den = math.pi * dm - f * lead * sec
    if den <= 0:
        raise RangeError("lead too large for this friction (raising torque undefined)", field="pitch")
    kr = dm / 2 * (lead + math.pi * f * dm * sec) / den + collar_friction * collar_diameter / 2     # N*mm per N
    kl = dm / 2 * (math.pi * f * dm * sec - lead) / (math.pi * dm + f * lead * sec) + collar_friction * collar_diameter / 2
    if load is None:
        load = torque * 1000.0 / kr
    tr, tl = load * kr / 1000.0, load * kl / 1000.0
    return {"raise_torque": tr, "lower_torque": tl, "load": load, "efficiency": load * lead / (2 * math.pi * tr * 1000.0),
            "self_locking": math.pi * f * dm * sec > lead, "lead": lead, "mean_diameter": dm,
            "lead_angle": math.degrees(math.atan(lead / (math.pi * dm)))}


@calculator(
    id="power_screw_stresses",
    title="Power screw thread and body stresses (shear, axial, thread bearing, thread root bending)",
    description="Stresses in a square-thread power screw (Shigley's method): torsional shear and axial stress in "
                "the screw body at the root diameter, thread bearing stress and thread root bending stress with "
                "the first engaged thread carrying 38 % of the load.",
    inputs=[Input("major_diameter", "mm", "major diameter d", gt=0), Input("pitch", "mm", "pitch p", gt=0),
            Input("load", "N", "axial load F", gt=0), Input("torque", "N*m", "torque in the screw body T", min=0),
            Input("engaged_threads", "1", "number of threads assumed loaded nt", default=1.0,
                  default_note="Shigley Example 8-1: the first thread carries 0.38 F (nt = 1)", min=1, max=50),
            Input("first_thread_share", "1", "fraction of the load on the first thread", default=0.38,
                  default_note="0.38 from Shigley Sec. 8-2 (load distribution in a nut)", gt=0, max=1)],
    outputs=[Output("body_shear_stress", "MPa", "tau = 16 T / (pi dr^3)"),
             Output("axial_stress", "MPa", "sigma = -4 F / (pi dr^2) (compression if pushing)"),
             Output("thread_bearing_stress", "MPa", "sigma_B = -2 (0.38 F) / (pi dm nt p)"),
             Output("thread_bending_stress", "MPa", "sigma_b = 6 (0.38 F) / (pi dr nt p)"),
             Output("root_diameter", "mm", "dr = d - p"), Output("mean_diameter", "mm", "dm = d - p/2")],
    formula=[("dr = d - p;  dm = d - p/2", PSTRESS),
             ("tau = 16 T/(pi dr^3);  sigma = -4F/(pi dr^2)", PSTRESS),
             ("sigma_B = -2 (0.38F)/(pi dm nt p);  sigma_b = 6 (0.38F)/(pi dr nt p)", PSTRESS)],
    assumptions=["square thread (thread depth = width = p/2)", "load share of the first thread 0.38 F",
                 "static load"],
    citations=[PSTRESS],
    confidence="high",
    tags=["power screw stress", "thread stress", "lead screw", "thread bending", "bearing stress", "screw jack"],
    golden=[
        Golden({"major_diameter": "32 mm", "pitch": "4 mm", "load": "6.4 kN", "torque": "26.18 N*m"},
               {"body_shear_stress": 6.07, "axial_stress": -10.39, "thread_bearing_stress": -12.9,
                "thread_bending_stress": 41.5}, rel_tol=1.5e-3,
               source="Shigley 10e Example 8-1(d)-(f): tau = 6.07 MPa, sigma = -10.39 MPa, sigma_B = -12.9 MPa, sigma_b "
                      "= 41.5 MPa", kind="published"),
        Golden({"major_diameter": "32 mm", "pitch": "4 mm", "load": "6.4 kN", "torque": "26.18 N*m"},
               {"body_shear_stress": 6.073872, "thread_bending_stress": 41.47123}, rel_tol=2e-6,
               source="hand: tau = 16*26180/(pi*28^3) = 6.07387 MPa; sigma_b = 6*0.38*6400/(pi*28*4) = 41.4712 MPa",
               kind="hand"),
    ],
)
def power_screw_stresses(major_diameter, pitch, load, torque, engaged_threads, first_thread_share):
    dr = major_diameter - pitch
    dm = major_diameter - pitch / 2
    if dr <= 0:
        raise RangeError("pitch must be smaller than the major diameter", field="pitch")
    t = torque * 1000.0
    share = first_thread_share * load
    return {"body_shear_stress": 16 * t / (math.pi * dr ** 3), "axial_stress": -4 * load / (math.pi * dr ** 2),
            "thread_bearing_stress": -2 * share / (math.pi * dm * engaged_threads * pitch),
            "thread_bending_stress": 6 * share / (math.pi * dr * engaged_threads * pitch),
            "root_diameter": dr, "mean_diameter": dm}


@calculator(
    id="screw_drive_torque_efficiency",
    title="Ball screw / lead screw drive torque, linear speed and power from lead and efficiency",
    description="Motor torque needed to push an axial load with a ball screw or lead screw of known efficiency "
                "(T = F l / (2 pi e)), the back-driving torque the load produces, the linear speed and the power, "
                "for actuator and CNC axis sizing.",
    inputs=[Input("load", "N", "axial load F", gt=0), Input("lead", "mm", "screw lead l", gt=0),
            Input("efficiency", "1", "forward efficiency (maker's value: ball screws ~0.9, sliding lead screws "
                  "0.3-0.7)", gt=0, max=1),
            Input("backdrive_efficiency", "1", "reverse efficiency for the back-driving torque (omit = same as "
                  "forward)", optional=True, gt=0, max=1),
            Input("speed", "rad/s", "screw speed (e.g. '1500 rpm')", min=0)],
    outputs=[Output("drive_torque", "N*m", "torque to drive the load T = F l / (2 pi e)"),
             Output("backdrive_torque", "N*m", "torque the load exerts on the screw F l e' / (2 pi)"),
             Output("linear_speed", "m/s", "linear speed l n"),
             Output("power", "W", "input power T omega")],
    formula=[("T = F l / (2 pi e)", EFF), ("T_back = F l e' / (2 pi);  v = l omega / (2 pi);  P = T omega", EFF)],
    assumptions=["constant efficiency (from the maker)", "inertia and preload torque excluded"],
    citations=[EFF],
    confidence="high",
    tags=["ball screw", "lead screw torque", "linear actuator", "cnc axis", "motor sizing", "screw efficiency"],
    golden=[
        Golden({"load": "1000 N", "lead": "10 mm", "efficiency": 0.9, "speed": "1500 rpm"},
               {"drive_torque": 1.768388, "linear_speed": 0.25, "power": 277.7778, "backdrive_torque": 1.432394},
               rel_tol=2e-6,
               source="hand: T = 1000*0.01/(2 pi*0.9) = 1.76839 N*m; v = 0.01*25 = 0.25 m/s; P = 1000*0.25/0.9 = 277.78 "
                      "W; back = 1000*0.01*0.9/(2 pi) = 1.43239 N*m", kind="hand"),
        Golden({"load": "1000 N", "lead": "10 mm", "efficiency": 0.9, "backdrive_efficiency": 0.8, "speed": "0 rpm"},
               {"backdrive_torque": 1.273240, "power": 0.0}, rel_tol=2e-6,
               source="hand: back = 1000*0.01*0.8/(2 pi) = 1.27324 N*m", kind="hand"),
    ],
)
def screw_drive_torque_efficiency(load, lead, efficiency, backdrive_efficiency, speed):
    eb = efficiency if backdrive_efficiency is None else backdrive_efficiency
    t = load * lead / 1000.0 / (2 * math.pi * efficiency)
    return {"drive_torque": t, "backdrive_torque": load * lead / 1000.0 * eb / (2 * math.pi),
            "linear_speed": lead / 1000.0 * speed / (2 * math.pi), "power": t * speed}
