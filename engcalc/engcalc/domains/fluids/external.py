"""External flow: drag and lift forces, sphere drag coefficient correlations, terminal (settling) velocity of a
sphere, and the flat-plate boundary layer (thickness, skin-friction drag)."""
from __future__ import annotations

import math

from engcalc.core import Golden, Input, Output, RangeError, calculator, cite

from ._num import bisect
from ._refs import CENGEL4, CLIFT1978, SI_G0, STOKES1851, WHITE8, WHITE_VFF3

DRAG = cite(WHITE8, "Ch. 7, drag and lift coefficients: F_D = C_D (rho V^2/2) A, F_L = C_L (rho V^2/2) A")
STOKES = cite(STOKES1851, "Stokes drag on a sphere in creeping flow: F = 3 pi mu V d, C_D = 24/Re (Re < ~1)")
SCHILLER = cite(CLIFT1978, "Ch. 5, Table 5.2: Schiller-Naumann (1933) C_D = (24/Re)(1 + 0.15 Re^0.687), Re < 800")
WHITE_SPHERE = cite(WHITE_VFF3, "Ch. 3 (flow past a sphere): curve fit C_D ~ 24/Re + 6/(1 + Re^0.5) + 0.4, "
                                "0 <= Re <= 2e5, about +/-10%")
PLATE = cite(CENGEL4, "Ch. 10, Table 10-4 (flat-plate boundary layer: laminar delta/x = 4.91/Re_x^0.5; turbulent "
                      "1/7-power-law fit delta/x = 0.38/Re_x^0.2) and Ch. 11 (flat-plate drag: laminar C_D = "
                      "1.328/Re_L^0.5, turbulent C_D = 0.074/Re_L^0.2 for 5e5 <= Re_L <= 1e7)")

G_IN = dict(default="9.80665 m/s^2", default_note=SI_G0, gt=0, max=300,
            range_note="local gravity: 9.78-9.83 m/s^2 on Earth")


@calculator(
    id="drag_force",
    title="Aerodynamic / hydrodynamic drag force and power (F = Cd rho V^2 A / 2)",
    description="Drag force on a body (vehicle, drone, robot, projectile, fan blade) from its drag coefficient, "
                "reference (frontal) area, speed and fluid density, and the power needed to overcome it.",
    inputs=[Input("drag_coefficient", "1", "drag coefficient C_D based on the reference area", gt=0, max=3),
            Input("area", "m^2", "reference area for C_D (usually frontal area)", gt=0),
            Input("velocity", "m/s", "speed relative to the fluid", min=0),
            Input("density", "kg/m^3", "fluid density (air ~1.2, water ~998)", gt=0, max=25000)],
    outputs=[Output("drag_force", "N", "drag force"), Output("dynamic_pressure", "Pa", "rho V^2 / 2"),
             Output("power", "W", "power to overcome drag F V")],
    formula=["q = rho V^2 / 2", "F_D = C_D q A", "P = F_D V"],
    assumptions=["C_D valid for this shape, Reynolds number and Mach number (< ~0.3 for constant C_D)",
                 "steady motion, no wind (use relative velocity)"],
    citations=[DRAG],
    confidence="high",
    tags=["drag", "drag force", "air resistance", "aerodynamic", "drag coefficient", "cd", "car", "drone", "wind"],
    golden=[
        Golden({"drag_coefficient": 0.3, "area": "2.2 m^2", "velocity": "30 m/s", "density": "1.225 kg/m^3"},
               {"drag_force": 363.825, "power": 10914.75, "dynamic_pressure": 551.25}, rel_tol=1e-12, kind="hand",
               source="hand: q = 0.5*1.225*30^2 = 551.25 Pa; F = 0.3*551.25*2.2 = 363.825 N; P = 363.825*30 = "
                      "10914.75 W (car at 108 km/h)"),
        Golden({"drag_coefficient": 0.47, "area": "0.01 m^2", "velocity": "100 km/h", "density": "1.2 kg/m^3"},
               {"drag_force": 2.17592593}, rel_tol=1e-8, kind="hand",
               source="hand: V = 27.77778 m/s; F = 0.47*0.5*1.2*27.77778^2*0.01 = 2.175926 N"),
    ],
)
def drag_force(drag_coefficient, area, velocity, density):
    q = 0.5 * density * velocity ** 2
    f = drag_coefficient * q * area
    return {"drag_force": f, "dynamic_pressure": q, "power": f * velocity}


@calculator(
    id="lift_force",
    title="Lift force on a wing, foil or rotor blade (L = Cl rho V^2 A / 2)",
    description="Lift force from the lift coefficient, planform area, speed and fluid density.",
    inputs=[Input("lift_coefficient", "1", "lift coefficient C_L (based on planform area)", min=-3, max=4),
            Input("area", "m^2", "planform (wing) area", gt=0),
            Input("velocity", "m/s", "speed relative to the fluid", min=0),
            Input("density", "kg/m^3", "fluid density", gt=0, max=25000)],
    outputs=[Output("lift_force", "N", "lift force (negative = downforce)"),
             Output("dynamic_pressure", "Pa", "rho V^2 / 2")],
    formula=["L = C_L (rho V^2 / 2) A"],
    assumptions=["C_L valid for this angle of attack, Reynolds and Mach number (no stall)"],
    citations=[DRAG],
    confidence="high",
    tags=["lift", "wing", "airfoil", "hydrofoil", "downforce", "lift coefficient", "rc plane", "glider"],
    golden=[
        Golden({"lift_coefficient": 0.5, "area": "1.2 m^2", "velocity": "15 m/s", "density": "1.225 kg/m^3"},
               {"lift_force": 82.6875}, rel_tol=1e-12, kind="hand",
               source="hand: L = 0.5*0.5*1.225*15^2*1.2 = 82.6875 N"),
        Golden({"lift_coefficient": -1.0, "area": "0.5 m^2", "velocity": "40 m/s", "density": "1.2 kg/m^3"},
               {"lift_force": -480.0}, rel_tol=1e-12, kind="hand",
               source="hand: L = -1.0*0.5*1.2*40^2*0.5 = -480 N (downforce)"),
    ],
)
def lift_force(lift_coefficient, area, velocity, density):
    q = 0.5 * density * velocity ** 2
    return {"lift_force": lift_coefficient * q * area, "dynamic_pressure": q}


def _cd_white(re: float) -> float:
    return 24.0 / re + 6.0 / (1.0 + math.sqrt(re)) + 0.4


@calculator(
    id="sphere_drag_coefficient",
    title="Drag coefficient of a sphere vs Reynolds number (Stokes, Schiller-Naumann, White)",
    description="Drag coefficient of a smooth sphere from its Reynolds number with a choice of correlation: Stokes "
                "(Re < 1), Schiller-Naumann (Re < 800) or White's curve fit (Re <= 2e5, below the drag crisis).",
    inputs=[Input("reynolds", "1", "sphere Reynolds number rho V d / mu", gt=0, max=2e5,
                  range_note="all correlations here end before the drag crisis at Re ~ 2-3e5"),
            Input("correlation", description="correlation", default="white",
                  default_note="White curve fit covers the widest range (0 - 2e5)",
                  choices={"stokes": "24/Re, Re < 1", "schiller_naumann": "Re < 800",
                           "white": "24/Re + 6/(1+sqrt(Re)) + 0.4, Re <= 2e5"})],
    outputs=[Output("drag_coefficient", "1", "drag coefficient C_D (frontal area pi d^2/4)")],
    formula=[("stokes: C_D = 24 / Re", STOKES), ("schiller_naumann: C_D = (24/Re)(1 + 0.15 Re^0.687)", SCHILLER),
             ("white: C_D = 24/Re + 6/(1 + sqrt(Re)) + 0.4", WHITE_SPHERE)],
    assumptions=["smooth rigid sphere in steady, unbounded flow", "no wall or particle-interaction effects"],
    citations=[STOKES, SCHILLER, WHITE_SPHERE],
    confidence="medium",
    accuracy="Stokes exact as Re -> 0; Schiller-Naumann ~5%; White fit ~10%",
    tags=["sphere", "drag coefficient", "particle", "ball", "stokes", "schiller-naumann", "settling"],
    golden=[
        Golden({"reynolds": 0.5, "correlation": "stokes"}, {"drag_coefficient": 48.0}, rel_tol=1e-12, kind="hand",
               source="hand: C_D = 24/0.5 = 48"),
        Golden({"reynolds": 100, "correlation": "schiller_naumann"}, {"drag_coefficient": 1.09173109}, rel_tol=1e-8,
               kind="hand", source="hand: C_D = 0.24*(1 + 0.15*100^0.687) = 1.091731"),
        Golden({"reynolds": 1000}, {"drag_coefficient": 0.60792058}, rel_tol=1e-8, kind="hand",
               source="hand: C_D = 0.024 + 6/(1 + 31.6228) + 0.4 = 0.607921 (standard drag curve ~0.47 near 1e4)"),
        Golden({"reynolds": 10, "correlation": "stokes"}, raises="RangeError", kind="hand",
               source="Stokes drag is limited to Re < 1 -> refused"),
    ],
)
def sphere_drag_coefficient(reynolds, correlation):
    if correlation == "stokes":
        if reynolds >= 1.0:
            raise RangeError(f"Re = {reynolds:g}: Stokes drag needs Re < 1", fix="use correlation 'white' or "
                                                                                 "'schiller_naumann'")
        return {"drag_coefficient": 24.0 / reynolds}
    if correlation == "schiller_naumann":
        if reynolds > 800:
            raise RangeError(f"Re = {reynolds:g}: Schiller-Naumann is fitted for Re < 800",
                             fix="use correlation 'white' (Re <= 2e5)")
        return {"drag_coefficient": 24.0 / reynolds * (1.0 + 0.15 * reynolds ** 0.687)}
    return {"drag_coefficient": _cd_white(reynolds)}


@calculator(
    id="terminal_velocity_sphere",
    title="Terminal (settling) velocity of a sphere: particles, drops, balls",
    description="Steady fall (or rise, for a light body) velocity of a sphere where drag balances weight minus "
                "buoyancy, using White's sphere-drag fit (Re <= 2e5); the Stokes-law velocity is given for "
                "comparison (valid when Re < ~1).",
    inputs=[Input("diameter", "m", "sphere diameter", gt=0),
            Input("particle_density", "kg/m^3", "density of the sphere", gt=0, max=25000),
            Input("fluid_density", "kg/m^3", "density of the fluid", gt=0, max=25000),
            Input("dynamic_viscosity", "Pa*s", "fluid dynamic viscosity", gt=0),
            Input("g", "m/s^2", "acceleration of gravity", **G_IN)],
    outputs=[Output("terminal_velocity", "m/s", "terminal speed (direction: down if heavier than the fluid)"),
             Output("reynolds", "1", "Reynolds number at terminal speed"),
             Output("drag_coefficient", "1", "C_D at terminal speed"),
             Output("stokes_velocity", "m/s", "Stokes-law speed (rho_p - rho_f) g d^2 / (18 mu)"),
             Output("direction", "text", "'falls' or 'rises'")],
    formula=["C_D(Re) (rho_f V^2/2)(pi d^2/4) = |rho_p - rho_f| g pi d^3/6, C_D = 24/Re + 6/(1+sqrt(Re)) + 0.4, "
             "solved for V by bisection", "V_Stokes = |rho_p - rho_f| g d^2 / (18 mu)"],
    assumptions=["smooth rigid sphere, steady fall in still unbounded fluid", "no wall effects, no hindered "
                 "settling", "drops/bubbles treated as rigid spheres (they deform at higher Re)"],
    citations=[WHITE_SPHERE, STOKES],
    confidence="medium",
    accuracy="follows the ~10% accuracy of the drag fit (~5% in velocity)",
    tags=["terminal velocity", "settling velocity", "stokes law", "particle", "sedimentation", "falling ball",
          "raindrop", "dust", "free fall drag"],
    golden=[
        Golden({"diameter": "50 um", "particle_density": "2650 kg/m^3", "fluid_density": "998.16 kg/m^3",
                "dynamic_viscosity": "1.0016e-3 Pa*s"},
               {"stokes_velocity": 2.2462694e-3, "terminal_velocity": 2.1970781e-3, "reynolds": 0.10947661},
               rel_tol=1e-6, kind="hand",
               source="hand: Stokes V = 1651.84*9.80665*(50e-6)^2/(18*1.0016e-3) = 2.246269e-3 m/s; with the White "
                      "fit, V = 2.197078e-3 m/s gives Re = 0.109477, C_D = 24/Re + 6/(1+sqrt(Re)) + 0.4 = 224.133 and "
                      "drag 224.133*0.5*998.16*V^2*pi*(50e-6)^2/4 = net weight 1651.84*9.80665*pi*(50e-6)^3/6"),
        Golden({"diameter": "10 mm", "particle_density": "7850 kg/m^3", "fluid_density": "1.2041 kg/m^3",
                "dynamic_viscosity": "1.8134e-5 Pa*s"},
               {"terminal_velocity": 44.2327475, "reynolds": 29370.603, "drag_coefficient": 0.43562426},
               rel_tol=1e-6, kind="hand",
               source="hand: steel ball in air: V = 44.23275 m/s gives Re = 1.2041*44.23275*0.01/1.8134e-5 = 29370.6, "
                      "C_D = 0.435624; drag 0.435624*0.5*1.2041*44.23275^2*(pi/4)(0.01^2) = 0.0403016 N = net "
                      "weight (7850-1.2041)*9.80665*(pi/6)(0.01^3) = 0.0403016 N"),
        Golden({"diameter": "1 m", "particle_density": "7850 kg/m^3", "fluid_density": "1.2 kg/m^3",
                "dynamic_viscosity": "1.8e-5 Pa*s"}, raises="RangeError", kind="hand",
               source="terminal Re far above 2e5 (drag crisis) -> refused"),
    ],
)
def terminal_velocity_sphere(diameter, particle_density, fluid_density, dynamic_viscosity, g):
    drho = abs(particle_density - fluid_density)
    if drho == 0:
        raise RangeError("the sphere is neutrally buoyant: no terminal velocity", fix="check the densities")
    w = drho * g * math.pi * diameter ** 3 / 6.0
    area = math.pi * diameter ** 2 / 4.0

    def resid(v):
        re = fluid_density * v * diameter / dynamic_viscosity
        return _cd_white(re) * 0.5 * fluid_density * v * v * area - w

    v_max = 2e5 * dynamic_viscosity / (fluid_density * diameter)        # speed at Re = 2e5
    if resid(v_max) < 0:
        raise RangeError("the terminal Reynolds number exceeds 2e5 (drag crisis region): the drag fit is not valid",
                         fix="use a drag coefficient for supercritical flow with fluids.drag_force")
    v = bisect(resid, v_max * 1e-15, v_max, log=True)
    re = fluid_density * v * diameter / dynamic_viscosity
    return {"terminal_velocity": v, "reynolds": re, "drag_coefficient": _cd_white(re),
            "stokes_velocity": drho * g * diameter ** 2 / (18.0 * dynamic_viscosity),
            "direction": "falls" if particle_density > fluid_density else "rises"}


@calculator(
    id="flat_plate_boundary_layer",
    title="Flat-plate boundary layer: thickness and skin-friction drag (laminar / turbulent)",
    description="Boundary-layer thickness at the trailing edge, average skin-friction coefficient and friction drag "
                "(one side) of a smooth flat plate parallel to the flow: laminar Blasius for Re_L < 5e5, otherwise a "
                "fully turbulent 1/5-power fit (5e5..1e7).",
    inputs=[Input("velocity", "m/s", "free-stream velocity", gt=0),
            Input("length", "m", "plate length in the flow direction", gt=0),
            Input("width", "m", "plate width (span)", gt=0),
            Input("kinematic_viscosity", "m^2/s", "fluid kinematic viscosity", gt=0),
            Input("density", "kg/m^3", "fluid density", gt=0, max=25000)],
    outputs=[Output("reynolds", "1", "Re_L = V L / nu"), Output("regime", "text", "laminar or turbulent"),
             Output("thickness", "m", "boundary-layer thickness at the trailing edge"),
             Output("drag_coefficient", "1", "average skin-friction coefficient C_D"),
             Output("drag_force", "N", "friction drag on one side C_D (rho V^2/2) b L")],
    formula=["laminar (Re_L < 5e5): delta = 4.91 L / Re_L^0.5, C_D = 1.328 / Re_L^0.5",
             "turbulent (5e5..1e7, turbulent from the leading edge): delta = 0.38 L / Re_L^0.2, C_D = 0.074 / Re_L^0.2",
             "F = C_D (rho V^2/2) b L"],
    assumptions=["smooth plate at zero incidence, zero pressure gradient", "turbulent case assumes turbulence from "
                 "the leading edge (conservative for mixed flow)", "incompressible flow"],
    citations=[PLATE],
    confidence="medium",
    accuracy="laminar exact (Blasius); turbulent fit about +/-5%",
    tags=["boundary layer", "flat plate", "skin friction", "friction drag", "blasius", "laminar", "turbulent"],
    golden=[
        Golden({"velocity": "2 m/s", "length": "0.5 m", "width": "1 m", "kinematic_viscosity": "1.5e-5 m^2/s",
                "density": "1.2 kg/m^3"},
               {"regime": "laminar", "thickness": 0.0095081741, "drag_coefficient": 0.0051433219,
                "drag_force": 0.0061719863}, rel_tol=1e-8, kind="hand",
               source="hand: Re = 2*0.5/1.5e-5 = 66667; delta = 4.91*0.5/sqrt(66667) = 9.50817e-3 m; C_D = 1.328/"
                      "258.199 = 5.14332e-3; F = 5.14332e-3*0.5*1.2*4*0.5*1 = 6.17199e-3 N"),
        Golden({"velocity": "10 m/s", "length": "2 m", "width": "1 m", "kinematic_viscosity": "1.5e-5 m^2/s",
                "density": "1.2 kg/m^3"},
               {"regime": "turbulent", "thickness": 0.0452716, "drag_coefficient": 0.00440802422,
                "drag_force": 0.528962907}, rel_tol=1e-6, kind="hand",
               source="hand: Re = 10*2/1.5e-5 = 1.33333e6; Re^0.2 = 16.7876; delta = 0.38*2/16.7876 = 0.0452716 m; "
                      "C_D = 0.074/16.7876 = 4.40802e-3; F = 4.40802e-3*0.5*1.2*100*2*1 = 0.528963 N"),
        Golden({"velocity": "100 m/s", "length": "10 m", "width": "1 m", "kinematic_viscosity": "1.5e-5 m^2/s",
                "density": "1.2 kg/m^3"}, raises="RangeError", kind="hand",
               source="Re_L = 6.7e7 > 1e7, beyond the turbulent fit -> refused"),
    ],
)
def flat_plate_boundary_layer(velocity, length, width, kinematic_viscosity, density):
    re = velocity * length / kinematic_viscosity
    if re > 1e7:
        raise RangeError(f"Re_L = {re:.3g} is above 1e7, the range of the turbulent fit",
                         fix="use a high-Reynolds-number skin-friction law (e.g. Schlichting) instead")
    if re < 5e5:
        reg, delta, cd = "laminar", 4.91 * length / math.sqrt(re), 1.328 / math.sqrt(re)
    else:
        reg, delta, cd = "turbulent", 0.38 * length / re ** 0.2, 0.074 / re ** 0.2
    return {"reynolds": re, "regime": reg, "thickness": delta, "drag_coefficient": cd,
            "drag_force": cd * 0.5 * density * velocity ** 2 * width * length}
