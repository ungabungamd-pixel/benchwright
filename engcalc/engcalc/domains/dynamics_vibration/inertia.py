"""Mass moments of inertia of homogeneous solids, composite bodies (parallel-axis theorem), and pendulums
(simple with finite amplitude; physical pendulum, including inertia measurement from a swing test)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, InputError, Output, RangeError, calculator

from . import _refs as R
from ._num import ellipk, g_input

_PI = math.pi

# shape: (axis description, required dims, thin?, volume(d), factor I/m (d))
_SHAPES = {
    "solid_cylinder_axis": (
        "solid cylinder or disk about its own (long) axis", ("radius", "length"), False,
        lambda d: _PI * d["radius"] ** 2 * d["length"], lambda d: d["radius"] ** 2 / 2.0),
    "solid_cylinder_diameter_center": (
        "solid cylinder about a transverse diameter through its centre", ("radius", "length"), False,
        lambda d: _PI * d["radius"] ** 2 * d["length"], lambda d: (3 * d["radius"] ** 2 + d["length"] ** 2) / 12.0),
    "solid_cylinder_diameter_end": (
        "solid cylinder about a transverse diameter of one end face", ("radius", "length"), False,
        lambda d: _PI * d["radius"] ** 2 * d["length"],
        lambda d: (3 * d["radius"] ** 2 + 4 * d["length"] ** 2) / 12.0),
    "hollow_cylinder_axis": (
        "thick-walled tube / ring about its own axis", ("radius", "inner_radius", "length"), False,
        lambda d: _PI * (d["radius"] ** 2 - d["inner_radius"] ** 2) * d["length"],
        lambda d: (d["radius"] ** 2 + d["inner_radius"] ** 2) / 2.0),
    "hollow_cylinder_diameter_center": (
        "thick-walled tube about a transverse diameter through its centre", ("radius", "inner_radius", "length"),
        False, lambda d: _PI * (d["radius"] ** 2 - d["inner_radius"] ** 2) * d["length"],
        lambda d: (3 * (d["radius"] ** 2 + d["inner_radius"] ** 2) + d["length"] ** 2) / 12.0),
    "thin_hoop_axis": ("thin hoop / thin-walled ring about its axis", ("radius",), True, None,
                       lambda d: d["radius"] ** 2),
    "thin_hoop_diameter": ("thin hoop about a diameter", ("radius",), True, None, lambda d: d["radius"] ** 2 / 2.0),
    "thin_disk_diameter": ("thin disk about a diameter", ("radius",), True, None, lambda d: d["radius"] ** 2 / 4.0),
    "solid_sphere": ("solid sphere about a diameter", ("radius",), False,
                     lambda d: 4.0 / 3.0 * _PI * d["radius"] ** 3, lambda d: 0.4 * d["radius"] ** 2),
    "hollow_sphere": ("thick spherical shell about a diameter", ("radius", "inner_radius"), False,
                      lambda d: 4.0 / 3.0 * _PI * (d["radius"] ** 3 - d["inner_radius"] ** 3),
                      lambda d: 0.4 * (d["radius"] ** 5 - d["inner_radius"] ** 5)
                      / (d["radius"] ** 3 - d["inner_radius"] ** 3)),
    "thin_spherical_shell": ("thin spherical shell about a diameter", ("radius",), True, None,
                             lambda d: 2.0 / 3.0 * d["radius"] ** 2),
    "hemisphere_axis": ("solid hemisphere about its axis of symmetry", ("radius",), False,
                        lambda d: 2.0 / 3.0 * _PI * d["radius"] ** 3, lambda d: 0.4 * d["radius"] ** 2),
    "hemisphere_transverse_cm": (
        "solid hemisphere about a transverse axis through its centre of mass (3r/8 from the flat face)",
        ("radius",), False, lambda d: 2.0 / 3.0 * _PI * d["radius"] ** 3, lambda d: 83.0 / 320.0 * d["radius"] ** 2),
    "slender_rod_center": ("slender rod about a perpendicular axis through its centre", ("length",), True, None,
                           lambda d: d["length"] ** 2 / 12.0),
    "slender_rod_end": ("slender rod about a perpendicular axis through one end", ("length",), True, None,
                        lambda d: d["length"] ** 2 / 3.0),
    "cuboid_center": (
        "rectangular block length x width x height about the centroidal axis parallel to the height edges "
        "(for a plate length x width of thickness height: the axis normal to the plate)",
        ("length", "width", "height"), False, lambda d: d["length"] * d["width"] * d["height"],
        lambda d: (d["length"] ** 2 + d["width"] ** 2) / 12.0),
    "cuboid_edge": (
        "rectangular block about one of its height edges (door / lid / plate hinged on an edge)",
        ("length", "width", "height"), False, lambda d: d["length"] * d["width"] * d["height"],
        lambda d: (d["length"] ** 2 + d["width"] ** 2) / 3.0),
    "solid_cone_axis": ("solid right circular cone about its axis", ("radius", "height"), False,
                        lambda d: _PI * d["radius"] ** 2 * d["height"] / 3.0, lambda d: 0.3 * d["radius"] ** 2),
    "solid_cone_transverse_cm": (
        "solid cone about a transverse axis through its centre of mass (h/4 above the base)",
        ("radius", "height"), False, lambda d: _PI * d["radius"] ** 2 * d["height"] / 3.0,
        lambda d: 3.0 / 80.0 * (4 * d["radius"] ** 2 + d["height"] ** 2)),
    "solid_cone_transverse_apex": (
        "solid cone about a transverse axis through its apex", ("radius", "height"), False,
        lambda d: _PI * d["radius"] ** 2 * d["height"] / 3.0,
        lambda d: 3.0 / 5.0 * (d["radius"] ** 2 / 4.0 + d["height"] ** 2)),
}


@calculator(
    id="mass_moment_of_inertia",
    title="Mass moment of inertia of common solids (cylinder, tube, sphere, rod, block, cone, ...)",
    description="Mass moment of inertia (rotational inertia, kg*m^2) of a homogeneous solid about a stated axis, "
                "from its mass OR its density and dimensions (e.g. a 3D-printed part: density times the solid "
                "volume). Also returns the radius of gyration, mass and volume. Thin shapes (hoop, thin disk, "
                "thin shell, slender rod) need the mass. For the AREA moment (m^4) of a beam section use the "
                "structures/mechanics domain instead.",
    inputs=[Input("shape", description="solid and axis", choices={k: v[0] for k, v in _SHAPES.items()}),
            Input("mass", "kg", "mass of the body", optional=True, gt=0, aliases=("m",)),
            Input("density", "kg/m^3", "material density (e.g. '7850 kg/m^3', '1.24 g/cm^3')", optional=True,
                  gt=0, max=25000, range_note="no engineering material is denser than ~22600 kg/m^3 (osmium)"),
            Input("radius", "m", "outer radius (cylinder, tube, sphere, hoop, cone base)", optional=True, gt=0,
                  aliases=("r", "outer_radius")),
            Input("inner_radius", "m", "inner radius (tube, thick spherical shell)", optional=True, gt=0,
                  aliases=("ri",)),
            Input("length", "m", "length (cylinder/tube/rod) or block edge along x", optional=True, gt=0,
                  aliases=("l",)),
            Input("width", "m", "block edge along y", optional=True, gt=0, aliases=("b",)),
            Input("height", "m", "block edge along the rotation axis (thickness), or cone height", optional=True,
                  gt=0, aliases=("h", "thickness"))],
    outputs=[Output("inertia", "kg*m^2", "mass moment of inertia about the stated axis"),
             Output("radius_of_gyration", "m", "radius of gyration k = sqrt(I/m)"),
             Output("mass", "kg", "mass (given, or density x volume)"),
             Output("volume", "m^3", "solid volume (0 for thin idealised shapes)"),
             Output("axis", "text", "the axis the inertia refers to")],
    formula=["solid cylinder (axis): I = m r^2 / 2; about central diameter: m (3 r^2 + L^2) / 12; end diameter: "
             "m (3 r^2 + 4 L^2) / 12",
             "tube (axis): m (r^2 + ri^2) / 2; central diameter: m (3 (r^2 + ri^2) + L^2) / 12",
             "thin hoop: m r^2 (axis), m r^2 / 2 (diameter); thin disk (diameter): m r^2 / 4",
             "solid sphere: 2/5 m r^2; thick shell: 2/5 m (r^5 - ri^5) / (r^3 - ri^3); thin shell: 2/3 m r^2",
             "hemisphere: 2/5 m r^2 (axis), 83/320 m r^2 (transverse through G)",
             "slender rod: m L^2 / 12 (centre), m L^2 / 3 (end)",
             "block a x b x c: m (a^2 + b^2) / 12 (centroid, axis || c), m (a^2 + b^2) / 3 (along a c-edge)",
             "solid cone: 3/10 m r^2 (axis), 3/80 m (4 r^2 + h^2) (transverse through G), "
             "3/5 m (r^2/4 + h^2) (transverse through apex)",
             "m = rho V when the density is given", "k = sqrt(I / m)"],
    assumptions=["homogeneous (uniform density) rigid body", "exact geometric solid (no fillets, holes or infill "
                 "pattern; for FDM parts use the effective density = mass / envelope volume)",
                 "thin shapes: wall/rod thickness negligible compared with the radius/length"],
    citations=[R.C_INERTIA_TABLE, R.C_INERTIA_HRW, R.C_PARALLEL],
    confidence="high",
    constraints=[Constraint.exactly(1, ["mass", "density"])],
    tags=["moment of inertia", "mass moment of inertia", "rotational inertia", "inertia", "cylinder", "disk",
          "sphere", "rod", "tube", "cone", "block", "plate", "flywheel", "radius of gyration", "kg*m^2"],
    golden=[
        Golden({"shape": "solid_sphere", "mass": "5 kg", "radius": "2 m"}, {"inertia": 8.0}, rel_tol=1e-12,
               source="hand: HRW 10e Table 10-2 solid sphere I = 2/5 M R^2 = 0.4*5*4 = 8 kg*m^2", kind="hand"),
        Golden({"shape": "solid_cylinder_axis", "mass": "2 kg", "radius": "100 mm", "length": "50 mm"},
               {"inertia": 0.01, "radius_of_gyration": 0.07071067811865475, "volume": 0.0015707963267948969},
               rel_tol=1e-12, source="hand: I = 0.5*2*0.1^2 = 0.01 kg*m^2; k = sqrt(0.005) = 0.0707107 m; "
                                     "V = pi*0.01*0.05 = 1.5708e-3 m^3", kind="hand"),
        Golden({"shape": "solid_cylinder_axis", "density": "7850 kg/m^3", "radius": "100 mm", "length": "20 mm"},
               {"mass": 4.932300466135976, "inertia": 0.024661502330679878}, rel_tol=1e-12,
               source="hand: V = pi*0.1^2*0.02 = 6.28319e-4 m^3; m = 7850*V = 4.93230 kg; I = 0.5*4.93230*0.01 = "
                      "0.0246615 kg*m^2", kind="hand"),
        Golden({"shape": "slender_rod_end", "mass": "3 kg", "length": "2 m"}, {"inertia": 4.0}, rel_tol=1e-12,
               source="hand: I = m L^2/3 = 3*4/3 = 4 kg*m^2", kind="hand"),
        Golden({"shape": "cuboid_center", "mass": "12 kg", "length": "1 m", "width": "2 m", "height": "0.1 m"},
               {"inertia": 5.0}, rel_tol=1e-12, source="hand: I = 12*(1 + 4)/12 = 5 kg*m^2", kind="hand"),
        Golden({"shape": "solid_cone_transverse_cm", "mass": "80 kg", "radius": "1 m", "height": "2 m"},
               {"inertia": 24.0}, rel_tol=1e-12,
               source="hand: I = 3/80*80*(4*1 + 4) = 24 kg*m^2 (= apex value 3/5*80*(1/4 + 4) - 80*(1.5)^2 = "
                      "204 - 180 = 24)", kind="hand"),
        Golden({"shape": "hemisphere_transverse_cm", "mass": "320 kg", "radius": "1 m"}, {"inertia": 83.0},
               rel_tol=1e-12, source="hand: I = 83/320*320*1 = 83 kg*m^2 (= 2/5 - (3/8)^2 = 0.259375 per m r^2)",
               kind="hand"),
        Golden({"shape": "hollow_sphere", "mass": "1 kg", "radius": "2 m", "inner_radius": "1 m"},
               {"inertia": 1.7714285714285716}, rel_tol=1e-12,
               source="hand: I = 0.4*1*(32 - 1)/(8 - 1) = 1.771429 kg*m^2", kind="hand"),
        Golden({"shape": "hollow_cylinder_axis", "mass": "2 kg", "radius": "0.1 m", "inner_radius": "0.05 m",
                "length": "0.1 m"}, {"inertia": 0.0125}, rel_tol=1e-12,
               source="hand: I = 0.5*2*(0.01 + 0.0025) = 0.0125 kg*m^2", kind="hand"),
        Golden({"shape": "solid_cylinder_axis", "mass": "2 kg", "radius": "0.1 m"}, raises="InputError",
               source="length missing for a solid cylinder -> refused with the list of needed dimensions",
               kind="hand"),
        Golden({"shape": "slender_rod_center", "density": "1000 kg/m^3", "length": "1 m"}, raises="InputError",
               source="thin shapes have no volume: density cannot be used -> refused", kind="hand"),
    ],
)
def mass_moment_of_inertia(shape, mass, density, radius, inner_radius, length, width, height):
    desc, need, thin, vol_fn, fac_fn = _SHAPES[shape]
    dims = {"radius": radius, "inner_radius": inner_radius, "length": length, "width": width, "height": height}
    missing = [k for k in need if dims[k] is None]
    if missing:
        raise InputError(f"shape {shape!r} needs {', '.join(need)}; missing {', '.join(missing)}",
                         fix=f"give {', '.join(need)} (with units)", field=missing[0])
    w = [f"input {k} is not used by shape {shape!r}" for k, v in dims.items() if v is not None and k not in need]
    if "inner_radius" in need and inner_radius >= radius:
        raise RangeError(f"inner_radius ({inner_radius:g} m) must be smaller than radius ({radius:g} m)",
                         fix="radius is the OUTER radius", field="inner_radius")
    d = {k: dims[k] for k in need}
    volume = vol_fn(d) if vol_fn is not None else 0.0
    if density is not None:
        if thin:
            raise InputError(f"shape {shape!r} is an idealised thin body with no volume: give its mass",
                             fix="pass mass instead of density, or use the thick shape (e.g. hollow_cylinder_axis)",
                             field="density")
        mass = density * volume
    if thin:
        w.append("thin idealised shape: volume reported as 0")
    i = mass * fac_fn(d)
    return {"inertia": i, "radius_of_gyration": math.sqrt(i / mass), "mass": mass, "volume": volume,
            "axis": desc, "_warnings": w}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="composite_inertia_parallel_axis",
    title="Composite inertia / parallel-axis theorem: sum of parts about a common axis",
    description="Total mass moment of inertia of an assembly about one axis: each part contributes its own "
                "centroidal inertia plus m d^2 (parallel-axis / Steiner theorem), d = distance between the part's "
                "centroidal axis and the common axis (all axes parallel). A single part gives the plain "
                "parallel-axis theorem. Holes can be subtracted by giving negative masses with their inertias.",
    inputs=[Input("masses", "kg", "list of part masses (negative for removed material / holes)", many=True,
                  min_items=1, max_items=1000),
            Input("inertias_cm", "kg*m^2", "list of each part's inertia about its own centroidal axis (parallel "
                  "to the common axis)", many=True, min_items=1, max_items=1000),
            Input("distances", "m", "list of distances from each part's centroidal axis to the common axis",
                  many=True, min_items=1, max_items=1000, min=0)],
    outputs=[Output("inertia", "kg*m^2", "total inertia about the common axis"),
             Output("total_mass", "kg", "total mass"),
             Output("radius_of_gyration", "m", "radius of gyration sqrt(I / M)"),
             Output("parallel_axis_part", "kg*m^2", "sum of the m d^2 terms")],
    formula=["I = sum(I_cm,i + m_i d_i^2)", "k = sqrt(I / sum m_i)"],
    assumptions=["all axes are parallel", "each I_cm,i is about an axis through that part's centre of mass"],
    citations=[R.C_PARALLEL],
    confidence="high",
    constraints=[Constraint("lists have equal length",
                            lambda v: len(v["masses"]) == len(v["inertias_cm"]) == len(v["distances"]),
                            fix="give one inertia and one distance per mass")],
    tags=["parallel axis theorem", "steiner", "composite inertia", "assembly inertia", "moment of inertia",
          "robot arm", "rotor", "offset axis"],
    golden=[
        Golden({"masses": ["3 kg"], "inertias_cm": ["1 kg*m^2"], "distances": ["1 m"]}, {"inertia": 4.0},
               rel_tol=1e-12, source="hand: rod 3 kg, 2 m: I_cm = 3*4/12 = 1; about the end I = 1 + 3*1^2 = 4 = "
                                     "m L^2/3 (consistency with HRW 10e Table 10-2)", kind="hand"),
        Golden({"masses": ["1 kg", "2 kg"], "inertias_cm": ["0.1 kg*m^2", "0.2 kg*m^2"],
                "distances": ["0 m", "0.5 m"]},
               {"inertia": 0.8, "total_mass": 3.0, "radius_of_gyration": 0.5163977794943222}, rel_tol=1e-12,
               source="hand: I = 0.1 + 0.2 + 2*0.25 = 0.8 kg*m^2; k = sqrt(0.8/3) = 0.516398 m", kind="hand"),
        Golden({"masses": ["1 kg"], "inertias_cm": ["0.1 kg*m^2", "0.2 kg*m^2"], "distances": ["0 m"]},
               raises="InputError", source="list lengths differ -> refused", kind="hand"),
    ],
)
def composite_inertia_parallel_axis(masses, inertias_cm, distances):
    pa = sum(m * d * d for m, d in zip(masses, distances))
    i = sum(inertias_cm) + pa
    mt = sum(masses)
    if mt <= 0.0 or i <= 0.0:
        raise RangeError("total mass and total inertia must be positive", fix="check the negative (hole) entries",
                         field="masses")
    return {"inertia": i, "total_mass": mt, "radius_of_gyration": math.sqrt(i / mt), "parallel_axis_part": pa}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="physical_pendulum",
    title="Physical (compound) pendulum: period from inertia, or inertia from a measured swing period",
    description="Small-amplitude period of a rigid body swinging about a pivot, T = 2 pi sqrt(I/(m g h)), with "
                "I about the pivot and h the pivot-to-CG distance. Give the inertia to get the period, or a "
                "measured period to get the inertia (a standard way to measure the rotational inertia of a part "
                "by hanging it from a pin). Returns the inertia about the CG too.",
    inputs=[Input("mass", "kg", "mass of the body", gt=0, aliases=("m",)),
            Input("pivot_to_cg", "m", "distance from the pivot to the centre of mass", gt=0, aliases=("h", "d")),
            Input("inertia_pivot", "kg*m^2", "moment of inertia about the pivot axis", optional=True, gt=0,
                  aliases=("i",)),
            Input("period", "s", "measured period of small oscillations", optional=True, gt=0, aliases=("t",)),
            g_input()],
    outputs=[Output("period", "s", "small-amplitude period"),
             Output("inertia_pivot", "kg*m^2", "inertia about the pivot"),
             Output("inertia_cg", "kg*m^2", "inertia about the parallel axis through the CG, I_p - m h^2"),
             Output("equivalent_length", "m", "length of the equivalent simple pendulum I_p / (m h)")],
    formula=["T = 2 pi sqrt(I_p / (m g h))", "I_p = m g h T^2 / (4 pi^2)", "I_cg = I_p - m h^2",
             "L_eq = I_p / (m h)"],
    assumptions=["small amplitude (< ~10 deg: period error < 0.2 %)", "rigid body, frictionless pivot",
                 "no air drag"],
    citations=[R.C_PEND, R.C_PARALLEL],
    confidence="high",
    constraints=[Constraint.exactly(1, ["inertia_pivot", "period"])],
    tags=["physical pendulum", "compound pendulum", "period", "measure inertia", "swing test", "pivot",
          "moment of inertia", "pendulum"],
    golden=[
        Golden({"mass": "1 kg", "pivot_to_cg": "0.9936213855661317 m", "inertia_pivot": "0.9872834578543593 kg*m^2"},
               {"period": 2.0, "inertia_cg": 0.0}, rel_tol=1e-9, abs_tol=1e-9,
               source="hand: point mass I = m h^2 with h = g/pi^2 = 0.993621 m reduces to the simple pendulum, "
                      "T = 2 pi sqrt(h/g) = 2 pi/pi = 2 s", kind="hand"),
        Golden({"mass": "2 kg", "pivot_to_cg": "0.5 m", "inertia_pivot": "0.6666666666666666 kg*m^2"},
               {"period": 1.638226327340569, "equivalent_length": 0.6666666666666666}, rel_tol=1e-9,
               source="hand: 1 m rod pivoted at its end, I = m L^2/3 = 0.66667; T = 2 pi sqrt(0.66667/(2*9.80665*"
                      "0.5)) = 1.638226 s; L_eq = 2L/3 = 0.66667 m", kind="hand"),
        Golden({"mass": "1 kg", "pivot_to_cg": "0.3 m", "period": "1.5 s"},
               {"inertia_pivot": 0.16767360881428472, "inertia_cg": 0.07767360881428473}, rel_tol=1e-9,
               source="hand: I_p = 1*9.80665*0.3*2.25/(4 pi^2) = 6.619489/39.47842 = 0.1676736 kg*m^2; "
                      "I_cg = 0.1676736 - 0.09 = 0.0776736 kg*m^2", kind="hand"),
        Golden({"mass": "1 kg", "pivot_to_cg": "1 m", "inertia_pivot": "0.5 kg*m^2"}, raises="RangeError",
               source="I about the pivot below m h^2 violates the parallel-axis theorem -> refused", kind="hand"),
    ],
)
def physical_pendulum(mass, pivot_to_cg, inertia_pivot, period, g):
    mh = mass * pivot_to_cg
    if inertia_pivot is None:
        inertia_pivot = mh * g * period * period / (4.0 * _PI * _PI)
    i_cg = inertia_pivot - mh * pivot_to_cg
    if i_cg < -1e-9 * inertia_pivot:
        raise RangeError(f"inertia about the pivot ({inertia_pivot:.6g} kg*m^2) is below m h^2 = "
                         f"{mh * pivot_to_cg:.6g} kg*m^2, impossible by the parallel-axis theorem",
                         fix="check the inertia, the mass and the pivot-to-CG distance", field="inertia_pivot")
    i_cg = max(0.0, i_cg)
    t = 2.0 * _PI * math.sqrt(inertia_pivot / (mh * g))
    return {"period": t, "inertia_pivot": inertia_pivot, "inertia_cg": i_cg, "equivalent_length": inertia_pivot / mh}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="simple_pendulum",
    title="Simple pendulum period, exact for large amplitude (or length for a given period)",
    description="Period of a point mass on a light rod/string of length L. The exact finite-amplitude period "
                "T = 4 sqrt(L/g) K(sin(theta0/2)) is computed with the complete elliptic integral K (AGM method), "
                "together with the small-angle period 2 pi sqrt(L/g). Give the length to get the period, or the "
                "period to get the length.",
    inputs=[Input("length", "m", "pendulum length (pivot to the centre of the bob)", optional=True, gt=0,
                  aliases=("l",)),
            Input("period", "s", "period (full back-and-forth swing)", optional=True, gt=0, aliases=("t",)),
            Input("amplitude", "deg", "release angle from vertical", default=0.0, min=0, lt=180,
                  default_note="0 = small-angle limit"),
            g_input()],
    outputs=[Output("period", "s", "exact period at the given amplitude"),
             Output("period_small_angle", "s", "small-angle period 2 pi sqrt(L/g)"),
             Output("length", "m", "pendulum length"), Output("frequency", "Hz", "1 / period"),
             Output("amplitude_correction", "1", "ratio exact / small-angle period")],
    formula=["T0 = 2 pi sqrt(L/g)", "T = 4 sqrt(L/g) K(k), k = sin(theta0 / 2)",
             "K(k) = pi / (2 AGM(1, sqrt(1 - k^2)))"],
    assumptions=["point mass on a massless rigid rod or taut string", "no friction or air drag", "planar motion"],
    citations=[R.C_PEND, R.C_PEND_EXACT, R.C_AGM],
    confidence="high",
    constraints=[Constraint.exactly(1, ["length", "period"])],
    tags=["pendulum", "simple pendulum", "period", "large amplitude", "elliptic integral", "swing", "clock"],
    golden=[
        Golden({"length": "0.9936213855661317 m"}, {"period": 2.0, "period_small_angle": 2.0}, rel_tol=1e-9,
               source="hand: L = g/pi^2 = 0.993621 m -> T = 2 pi sqrt(1/pi^2) = 2 s (seconds pendulum)",
               kind="hand"),
        Golden({"length": "0.9936213855661317 m", "amplitude": "90 deg"},
               {"period": 2.3606811980321925, "amplitude_correction": 1.1803405990160962}, rel_tol=1e-9,
               source="hand: K(sin 45 deg) = 1.8540746773 (complete elliptic integral, tabulated in Abramowitz & "
                      "Stegun Table 17.1); T/T0 = (2/pi) K = 1.1803406; T = 4*(1/pi)*1.8540747 = 2.360681 s",
               kind="hand"),
        Golden({"period": "2 s"}, {"length": 0.9936213855661317}, rel_tol=1e-9,
               source="hand: L = g (T/(2 pi))^2 = 9.80665/pi^2 = 0.993621 m", kind="hand"),
    ],
)
def simple_pendulum(length, period, amplitude, g):
    k = math.sin(math.radians(amplitude) / 2.0)
    kk = ellipk(k)
    ratio = 2.0 * kk / _PI
    if length is None:
        length = g * (period / (4.0 * kk)) ** 2
    t0 = 2.0 * _PI * math.sqrt(length / g)
    t = t0 * ratio
    w = []
    if amplitude > 0 and amplitude < 10:
        w.append(f"amplitude {amplitude:g} deg changes the period by {100 * (ratio - 1):.3f} %")
    return {"period": t, "period_small_angle": t0, "length": length, "frequency": 1.0 / t,
            "amplitude_correction": ratio, "_warnings": w}
