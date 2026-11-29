"""Plastic parts: snap-fit cantilevers, infill / cellular-solid scaling, moulding (and printing) shrinkage
compensation, injection clamp force and cooling time."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, TableError, calculator, cite, get_table

from ._refs import (DESHPANDE2001, GIBSON_ASHBY2, INCROPERA7, ISO294_4, bayer, groover)

NIST811 = ("A. Thompson and B. N. Taylor, Guide for the Use of the International System of Units (SI), NIST "
           "Special Publication 811, 2008 ed.")
ABRAMOWITZ = ("M. Abramowitz, I. A. Stegun, Handbook of Mathematical Functions, NBS Applied Mathematics Series "
              "55 (1964)")
J0_ZERO1 = 2.404825557695773          # first zero of J0 (A&S Table 9.5)
J1_AT_J0_ZERO1 = 0.5191474972894669    # J1 at that zero (A&S Table 9.5)


# ------------------------------------------------------------------------------------------------------------
_SNAP_DESIGNS = {"constant": "constant rectangular cross-section along the arm (Bayer design type 1): "
                             "y = 0.67*eps*l^2/h",
                 "tapered_half": "thickness tapering linearly from h at the root to h/2 at the tip (Bayer design "
                                 "type 2): y = 1.09*eps*l^2/h"}
_SNAP_COEF = {"constant": 2.0 / 3.0, "tapered_half": 1.09}


@calculator(
    id="snap_fit_cantilever",
    title="Snap-fit cantilever hook: allowable deflection, root strain, deflection and mating force",
    description="Rectangular-section cantilever snap-fit arm (constant or tapered to half thickness) per the Bayer "
                "snap-fit design guide: give the undercut (deflection) to get the root strain, or a permissible "
                "strain (number or resin from table) to get the allowable undercut; then deflection force "
                "P = b h^2 Es eps/(6 l) and mating force W = P (mu + tan a)/(1 - mu tan a). Works for molded and "
                "3D-printed snaps (use the printed material's secant modulus and a lower strain).",
    inputs=[Input("length", "mm", "arm length l from root to hook", gt=0, aliases=("l",)),
            Input("width", "mm", "arm width b at the root", gt=0, aliases=("b",)),
            Input("thickness", "mm", "arm thickness h at the root (bending direction)", gt=0, aliases=("h",)),
            Input("deflection", "mm", "undercut = deflection y during assembly", optional=True, gt=0,
                  aliases=("undercut", "y")),
            Input("strain", "1", "permissible root strain as a fraction (e.g. '2 %')", optional=True, gt=0,
                  max=0.25, range_note="short-term snap-fit strains of plastics are a few percent",
                  aliases=("permissible_strain", "epsilon")),
            Input("resin", description="resin row of manufacturing.snap_fit_permissible_strain (gives the "
                                       "permissible strain)", table="manufacturing.snap_fit_permissible_strain",
                  optional=True),
            Input("frequent_disassembly", "bool", "joint is separated and rejoined often (use 60 % of the table "
                                                  "strain)", default=False,
                  default_note="single joining operation, as in the Bayer table"),
            Input("secant_modulus", "MPa", "secant modulus Es of the plastic at the strain used", gt=0, max=50000,
                  aliases=("modulus", "es", "e")),
            Input("mu", "1", "friction coefficient between the mating parts", optional=True, min=0, max=2,
                  aliases=("friction",)),
            Input("plastic", description="plastic row of manufacturing.snap_fit_friction (mid-range mu is used)",
                  table="manufacturing.snap_fit_friction", optional=True),
            Input("same_material", "bool", "both mating parts are the same plastic (applies the table factor)",
                  default=False, default_note="mating part assumed to be steel or a different plastic"),
            Input("angle", "deg", "lead (insertion) angle alpha of the hook face", gt=0, lt=90,
                  aliases=("lead_angle", "alpha")),
            Input("design", description="arm shape", choices=_SNAP_DESIGNS, default="constant",
                  default_note="constant cross-section, the basic Bayer design type 1")],
    outputs=[Output("strain", "1", "root outer-fibre strain at full deflection"),
             Output("deflection", "mm", "deflection (undercut) y"),
             Output("deflection_force", "N", "force P to deflect the arm by y"),
             Output("mating_force", "N", "assembly (push-in) force W"),
             Output("mu_used", "1", "friction coefficient used"),
             Output("strain_check", "text", "comparison with the permissible strain")],
    formula=[("y = C * eps * l^2 / h;  C = 0.67 (constant section), 1.09 (thickness tapering to h/2)",
              bayer("Table 1 (cantilever design equations, shape A rectangle) and Calculation example I")),
             ("P = b * h^2 * Es * eps / (6 * l)", bayer("Table 1 (deflection force) and Calculation example I")),
             ("W = P * (mu + tan a) / (1 - mu * tan a)", bayer("Mating force section and Fig. 17")),
             "constant section: C = 2/3 exactly from beam theory (y = P l^3/(3 E I), eps = M h/(2 E I))"],
    assumptions=["mating part rigid (if both deflect, each takes part of the undercut)",
                 "linear stress-strain with the secant modulus at the working strain",
                 "short-term, single assembly strain limits unless frequent_disassembly"],
    citations=[bayer("Cantilever snap joints: Table 1, Table 2, Table 3, Calculation example I (pp. 7-16)")],
    confidence="medium",
    accuracy="design-guide method; the secant modulus and the friction coefficient dominate the uncertainty",
    tags=["snap fit", "snap-fit", "cantilever", "hook", "clip", "undercut", "mating force", "assembly force",
          "plastic", "3d printed clip", "permissible strain"],
    constraints=[Constraint("give the deflection, a strain or a resin",
                            lambda v: v["deflection"] is not None or v["strain"] is not None
                            or v["resin"] is not None,
                            fix="give deflection (undercut), or strain / resin to get the allowable deflection"),
                 Constraint("give at most one of strain or resin",
                            lambda v: not (v["strain"] is not None and v["resin"] is not None),
                            fix="give either a strain value or a resin from the table, not both"),
                 Constraint.exactly(1, ["mu", "plastic"],
                                    fix="give mu (friction coefficient) or plastic (table row)")],
    golden=[
        Golden({"length": "19 mm", "width": "9.5 mm", "thickness": "3.28 mm", "strain": "2 %",
                "secant_modulus": "1815 MPa", "mu": 0.6, "angle": "30 deg", "design": "tapered_half"},
               {"deflection": 2.4, "deflection_force": 32.5, "mating_force": 58.5}, rel_tol=3e-3,
               source="Bayer snap-fit guide Calculation example I (Makrolon PC hook, l = 19 mm, b = 9.5 mm, "
                      "h = 3.28 mm for eps = 2 %, Es = 1815 N/mm^2, mu = 0.6, alpha = 30 deg): y = 2.4 mm, "
                      "P = 32.5 N, W = 58.5 N", kind="published"),
        Golden({"length": "20 mm", "width": "5 mm", "thickness": "2 mm", "strain": 0.03,
                "secant_modulus": "2000 MPa", "mu": 0.3, "angle": "45 deg"},
               {"deflection": 4.0, "deflection_force": 10.0, "mating_force": 18.571428571}, rel_tol=1e-8,
               source="hand: y = (2/3)*0.03*400/2 = 4.0 mm; P = 5*2^2*2000*0.03/(6*20) = 1200/120 = 10 N; "
                      "W = 10*(0.3 + 1)/(1 - 0.3) = 18.5714 N", kind="hand"),
        Golden({"length": "19 mm", "width": "9.5 mm", "thickness": "3.28 mm", "deflection": "2.4 mm",
                "resin": "makrolon_pc", "secant_modulus": "1815 MPa", "plastic": "pc", "same_material": True,
                "angle": "30 deg", "design": "tapered_half"},
               {"strain": 0.02000559, "mu_used": 0.6}, rel_tol=1e-5,
               source="hand: eps = 2.4*3.28/(1.09*19^2) = 7.872/393.49 = 0.02000559; mu = 0.50 (mid of 0.45-0.55) "
                      "x 1.2 = 0.6 (Bayer Table 3, as in Calculation example I)", kind="hand"),
        Golden({"length": "20 mm", "width": "5 mm", "thickness": "2 mm", "strain": 0.03,
                "secant_modulus": "2000 MPa", "mu": 0.7, "angle": "60 deg"},
               raises="RangeError", source="mu*tan(60 deg) = 1.21 >= 1: the hook self-locks -> refused",
               kind="hand"),
    ],
)
def snap_fit_cantilever(length, width, thickness, deflection, strain, resin, frequent_disassembly,
                        secant_modulus, mu, plastic, same_material, angle, design):
    c = _SNAP_COEF[design]
    perm = None
    if resin is not None:
        perm = get_table("manufacturing.snap_fit_permissible_strain").value("strain", {"resin": resin}) / 100.0
    elif strain is not None:
        perm = strain
    if perm is not None and frequent_disassembly:
        perm *= 0.6
    if deflection is not None:
        eps = deflection * thickness / (c * length ** 2)
        y = deflection
    else:
        eps = perm
        y = c * eps * length ** 2 / thickness
    warnings = []
    if mu is None:
        tbl = get_table("manufacturing.snap_fit_friction")
        row = tbl.lookup({"plastic": plastic}, None, ["mu_min", "mu_max"])["values"]
        mu = 0.5 * (row["mu_min"]["value"] + row["mu_max"]["value"])
        if same_material:
            try:
                fac = tbl.value("same_material_factor", {"plastic": plastic})
            except TableError:
                fac = None
            if fac is None:
                warnings.append("the table gives no same-material factor for this plastic: mu for plastic on "
                                "steel is used (identical plastics usually rub with higher friction)")
            else:
                mu *= fac
    ta = math.tan(math.radians(angle))
    if mu * ta >= 1.0:
        raise RangeError(f"mu*tan(alpha) = {mu * ta:.3f} >= 1: the hook self-locks and cannot be pushed in",
                         fix="use a smaller lead angle (e.g. 20-30 deg) or a lower-friction pairing")
    p = width * thickness ** 2 * secant_modulus * eps / (6.0 * length)
    w = p * (mu + ta) / (1.0 - mu * ta)
    if perm is None:
        check = "no permissible strain given (give strain or resin to check the design)"
    elif eps <= perm * (1 + 1e-9):
        check = f"OK: strain {eps * 100:.3g} % <= permissible {perm * 100:.3g} %"
    else:
        check = f"TOO HIGH: strain {eps * 100:.3g} % > permissible {perm * 100:.3g} % (lengthen or thin the arm)"
    return {"strain": eps, "deflection": y, "deflection_force": p, "mating_force": w, "mu_used": mu,
            "strain_check": check, "_warnings": warnings}


# ------------------------------------------------------------------------------------------------------------
_ARCH = {"open_cell_foam": "bending-dominated cell walls (open-cell foam): E/Es = (rho)^2, "
                           "sigma/sigma_s = 0.3*(rho)^1.5 (Gibson-Ashby)",
         "stretch_dominated_lattice": "fully triangulated truss lattice (e.g. octet): E/Es = rho/3, "
                                      "sigma/sigma_s = rho/3 (Deshpande-Ashby-Fleck)",
         "prismatic_axial": "prismatic walls (honeycomb, grid, rectilinear) loaded ALONG the walls: "
                            "E/Es = rho, sigma/sigma_s = rho (parallel walls)"}


@calculator(
    id="infill_cellular_scaling",
    title="Infill / lattice stiffness and strength vs density (Gibson-Ashby cellular-solid scaling)",
    description="Order-of-magnitude modulus and strength of a cellular structure (3D-print infill, lattice, foam) "
                "from its relative density and the solid material properties: bending-dominated foams "
                "E ~ rho^2, sigma ~ 0.3 rho^1.5; stretch-dominated lattices E, sigma ~ rho/3; prismatic walls "
                "loaded along their length E, sigma ~ rho.",
    inputs=[Input("relative_density", "1", "relative density rho*/rho_s (infill fraction, e.g. '20 %')", gt=0,
                  max=1, soft_max=0.3, soft_note="the foam scaling laws are derived for rho* < ~0.3",
                  aliases=("infill", "infill_density", "density_ratio")),
            Input("solid_modulus", "MPa", "Young's modulus of the solid (printed) material", gt=0, max=500000,
                  aliases=("es", "modulus")),
            Input("solid_strength", "MPa", "yield/tensile strength of the solid (printed) material", gt=0,
                  max=5000, aliases=("strength", "sigma_s")),
            Input("architecture", description="cell architecture", choices=_ARCH)],
    outputs=[Output("modulus", "MPa", "effective modulus of the cellular structure"),
             Output("strength", "MPa", "effective collapse/failure strength"),
             Output("modulus_ratio", "1", "E*/Es"), Output("strength_ratio", "1", "sigma*/sigma_s")],
    formula=[("open cell (bending): E*/Es = (rho*/rho_s)^2;  sigma*/sigma_ys = 0.3*(rho*/rho_s)^1.5",
              cite(GIBSON_ASHBY2, "Ch. 5 (open-cell foams: linear elasticity C1 ~ 1; plastic collapse C5 ~ 0.3)")),
             ("stretch-dominated: E*/Es ~ (1/3)*rho*/rho_s;  sigma*/sigma_ys ~ (1/3)*rho*/rho_s",
              cite(DESHPANDE2001, "bending versus stretching dominated scaling (stretch-dominated lattices)")),
             ("prismatic, loaded along the walls: E*/Es = rho*/rho_s;  sigma*/sigma_s = rho*/rho_s",
              cite(GIBSON_ASHBY2, "Ch. 4 (honeycombs: out-of-plane modulus E3*/Es = rho*/rho_s)"))],
    assumptions=["isotropic solid material with the given (printed) properties",
                 "scaling constants of idealised cells; real FDM infill patterns, layer bonding and perimeters "
                 "change the result", "low relative density (thin cell walls)"],
    citations=[cite(GIBSON_ASHBY2, "Ch. 4 and 5 (scaling of honeycomb and foam properties with relative density)"),
               cite(DESHPANDE2001, "stretching vs bending dominated architectures")],
    confidence="low",
    accuracy="order-of-magnitude scaling for real infill patterns; use test data for design",
    tags=["infill", "infill strength", "infill stiffness", "lattice", "gyroid", "honeycomb", "foam",
          "relative density", "gibson ashby", "3d printing", "cellular solid"],
    golden=[
        Golden({"relative_density": "20 %", "solid_modulus": "2680 MPa", "solid_strength": "39 MPa",
                "architecture": "open_cell_foam"},
               {"modulus_ratio": 0.04, "modulus": 107.2, "strength_ratio": 0.0268328157, "strength": 1.04647981},
               rel_tol=1e-8,
               source="hand: 0.2^2 = 0.04; 0.04*2680 = 107.2 MPa; 0.3*0.2^1.5 = 0.3*0.089442719 = 0.026832816; "
                      "*39 = 1.0464798 MPa", kind="hand"),
        Golden({"relative_density": 0.3, "solid_modulus": "70 GPa", "solid_strength": "250 MPa",
                "architecture": "stretch_dominated_lattice"},
               {"modulus": 7000.0, "strength": 25.0}, rel_tol=1e-9,
               source="hand: E = 0.3/3*70000 = 7000 MPa; sigma = 0.3/3*250 = 25 MPa", kind="hand"),
        Golden({"relative_density": "15 %", "solid_modulus": "2000 MPa", "solid_strength": "40 MPa",
                "architecture": "prismatic_axial"},
               {"modulus": 300.0, "strength": 6.0}, rel_tol=1e-9,
               source="hand: E = 0.15*2000 = 300 MPa; sigma = 0.15*40 = 6 MPa", kind="hand"),
    ],
)
def infill_cellular_scaling(relative_density, solid_modulus, solid_strength, architecture):
    r = relative_density
    if architecture == "open_cell_foam":
        er, sr = r ** 2, 0.3 * r ** 1.5
    elif architecture == "stretch_dominated_lattice":
        er, sr = r / 3.0, r / 3.0
    else:
        er, sr = r, r
    return {"modulus": er * solid_modulus, "strength": sr * solid_strength, "modulus_ratio": er,
            "strength_ratio": sr}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="shrinkage_compensation",
    title="Shrinkage compensation: mold/model size, part size or shrinkage (molding, 3D printing)",
    description="Moulding shrinkage S = (L_mold - L_part)/L_mold (ISO 294-4 definition). Give any two of the "
                "mold (cavity or CAD model) size, the part size and the shrinkage: the oversize mold dimension "
                "for a wanted part, the part that a mold gives, or the shrinkage measured on a trial part. Also "
                "the scale factor to enter in a slicer or CAD.",
    inputs=[Input("part_size", "mm", "part dimension (after cooling)", optional=True, gt=0,
                  aliases=("part", "target")),
            Input("mold_size", "mm", "mold cavity (or printed/CAD model) dimension", optional=True, gt=0,
                  aliases=("mold", "cavity", "model_size")),
            Input("shrinkage", "1", "linear shrinkage as a fraction of the mold size (e.g. '0.6 %')",
                  optional=True, min=0, lt=0.2,
                  range_note="linear shrinkage of thermoplastics and casting alloys is below ~5 %",
                  aliases=("shrink", "shrink_rate"))],
    outputs=[Output("part_size", "mm", "part dimension"), Output("mold_size", "mm", "mold / model dimension"),
             Output("shrinkage", "1", "linear shrinkage S"),
             Output("scale_percent", "%", "scale to apply to the model: 100/(1 - S)"),
             Output("oversize", "mm", "mold_size - part_size")],
    formula=[("S = (L_mold - L_part) / L_mold", cite(ISO294_4, "Clause 3 (moulding shrinkage, referred to the "
                                                               "cavity dimension)")),
             "L_mold = L_part / (1 - S);  L_part = L_mold * (1 - S)",
             "scale = 100 % / (1 - S)  (note: L_part*(1 + S) is only an approximation)"],
    assumptions=["uniform linear shrinkage in the direction considered (flow and cross-flow shrinkage differ; "
                 "FDM XY and Z differ)", "shrinkage value measured or taken for the same material, wall "
                 "thickness and process conditions"],
    citations=[cite(ISO294_4, "Clause 3 (terms and definitions: moulding shrinkage)")],
    confidence="high",
    tags=["shrinkage", "shrink", "mold shrinkage", "scale factor", "oversize", "injection molding", "casting",
          "3d printing", "compensation", "shrink rate"],
    constraints=[Constraint.exactly(2, ["part_size", "mold_size", "shrinkage"])],
    golden=[
        Golden({"part_size": "100 mm", "shrinkage": "0.6 %"},
               {"mold_size": 100.603621730, "scale_percent": 100.603621730, "oversize": 0.603621730},
               rel_tol=1e-9, source="hand: L_mold = 100/(1 - 0.006) = 100/0.994 = 100.6036217 mm", kind="hand"),
        Golden({"part_size": "50.0 mm", "mold_size": "50.3 mm"}, {"shrinkage": 0.005964215},
               rel_tol=1e-7, source="hand: S = (50.3 - 50.0)/50.3 = 0.3/50.3 = 0.005964215", kind="hand"),
        Golden({"mold_size": "80 mm", "shrinkage": "2 %"}, {"part_size": 78.4}, rel_tol=1e-9,
               source="hand: L_part = 80*(1 - 0.02) = 78.4 mm", kind="hand"),
        Golden({"part_size": "50 mm", "mold_size": "49 mm"}, raises="RangeError",
               source="part larger than the mold = negative shrinkage -> refused", kind="hand"),
    ],
)
def shrinkage_compensation(part_size, mold_size, shrinkage):
    if shrinkage is None:
        shrinkage = (mold_size - part_size) / mold_size
        if shrinkage < 0:
            raise RangeError(f"part ({part_size:g} mm) is larger than the mold ({mold_size:g} mm): negative "
                             "shrinkage", fix="check that the sizes are not swapped (mold/model is the larger one)")
        if shrinkage >= 0.2:
            raise RangeError(f"shrinkage {shrinkage * 100:.3g} % is implausibly large",
                             fix="check the two sizes and their units")
    elif mold_size is None:
        mold_size = part_size / (1.0 - shrinkage)
    else:
        part_size = mold_size * (1.0 - shrinkage)
    return {"part_size": part_size, "mold_size": mold_size, "shrinkage": shrinkage,
            "scale_percent": 100.0 / (1.0 - shrinkage), "oversize": mold_size - part_size}


# ------------------------------------------------------------------------------------------------------------
_KGF_N = 9.80665            # 1 kgf = 9.80665 N exactly (NIST SP 811 App. B.8)
_LBF_N = 4.4482216152605    # 1 lbf = 4.4482216152605 N exactly (NIST SP 811 App. B.8)


@calculator(
    id="injection_clamp_force",
    title="Injection molding clamp force / machine tonnage from projected area and cavity pressure",
    description="Clamp force needed to keep an injection mold closed: cavity pressure x total projected area "
                "(all cavities plus runners) x safety factor, in kN, metric tonnes-force and US tons-force.",
    inputs=[Input("projected_area", "cm^2", "projected area of ONE cavity (plus its share of the runner) on the "
                                            "parting plane", gt=0, aliases=("area",)),
            Input("cavities", "1", "number of cavities", default=1, default_note="single-cavity mold",
                  integer=True, min=1, max=512),
            Input("cavity_pressure", "MPa", "mean melt pressure in the cavity", gt=0, max=300,
                  range_note="melt pressures in injection molding stay below ~300 MPa",
                  aliases=("pressure",)),
            Input("safety_factor", "1", "margin on the clamp force", default=1.0,
                  default_note="1.0 = no margin", min=1.0, max=3.0)],
    outputs=[Output("clamp_force", "kN", "required clamp force F = p*A*n*SF"),
             Output("clamp_tonnes_metric", "1", "same force in metric tonnes-force (1 tf = 1000 kgf)"),
             Output("clamp_tons_us", "1", "same force in US tons-force (1 ton = 2000 lbf)")],
    formula=[("F = p_cavity * A_projected * n_cavities * SF", groover("Sec. 13.6 (injection molding: clamping "
                                                                       "force = cavity pressure x projected area)")),
             ("1 kgf = 9.80665 N; 1 lbf = 4.4482216152605 N (exact)", cite(NIST811, "App. B.8 (force)"))],
    assumptions=["uniform mean cavity pressure over the projected area", "clamp acts normal to the parting plane",
                 "the cavity pressure must come from the material supplier, a simulation or a trial"],
    citations=[groover("Sec. 13.6 (injection molding machine clamping unit)")],
    confidence="high",
    tags=["injection molding", "clamp force", "tonnage", "press size", "projected area", "cavity pressure",
          "mold", "tons"],
    golden=[
        Golden({"projected_area": "100 cm^2", "cavities": 2, "cavity_pressure": "50 MPa"},
               {"clamp_force": 1000.0, "clamp_tonnes_metric": 101.971621298, "clamp_tons_us": 112.404471549},
               rel_tol=1e-9,
               source="hand: F = 50e6*0.0200 = 1.0e6 N = 1000 kN; /9806.65 = 101.9716 tf; /(2000*4.4482216) = "
                      "/8896.4432 = 112.4045 US tons", kind="hand"),
        Golden({"projected_area": "25 cm^2", "cavity_pressure": "30 MPa", "safety_factor": 1.2},
               {"clamp_force": 90.0}, rel_tol=1e-9, source="hand: F = 30e6*25e-4*1.2 = 90000 N = 90 kN",
               kind="hand"),
    ],
)
def injection_clamp_force(projected_area, cavities, cavity_pressure, safety_factor):
    f_n = cavity_pressure * 1e6 * projected_area * 1e-4 * cavities * safety_factor
    return {"clamp_force": f_n / 1000.0, "clamp_tonnes_metric": f_n / (1000.0 * _KGF_N),
            "clamp_tons_us": f_n / (2000.0 * _LBF_N)}


# ------------------------------------------------------------------------------------------------------------
@calculator(
    id="molding_cooling_time",
    title="Injection molding (or cast part) cooling time: plate or rod, centre or mean temperature",
    description="Time for a molded wall (cooled on both faces) or a long round rod to cool from melt temperature "
                "to the ejection temperature at its centre line (or on average), with the mold surface at the "
                "mold temperature: one-term solution of transient conduction with a fixed surface temperature "
                "(t = s^2/(pi^2 alpha) ln(4/pi * (Tm - Tw)/(Te - Tw)) for a plate).",
    inputs=[Input("geometry", description="part shape", choices={
                "plate": "wall of thickness s cooled on both faces", "rod": "long round rod of diameter D"}),
            Input("thickness", "mm", "wall thickness s (plate) or diameter D (rod)", gt=0, max=200,
                  aliases=("wall_thickness", "diameter", "s")),
            Input("alpha", "mm^2/s", "thermal diffusivity of the plastic (k/(rho*cp), melt-to-solid average)",
                  gt=0, max=100, aliases=("thermal_diffusivity",)),
            Input("t_melt", "degC", "melt (injection) temperature Tm", aliases=("melt_temperature",)),
            Input("t_mold", "degC", "mold wall temperature Tw", aliases=("mold_temperature",)),
            Input("t_eject", "degC", "ejection temperature Te (centre or mean)", aliases=("ejection_temperature",)),
            Input("criterion", description="which temperature must reach Te", default="centerline",
                  default_note="centre-line criterion (conservative, usual for ejection)",
                  choices={"centerline": "centre line reaches Te", "average": "mean temperature reaches Te"})],
    outputs=[Output("cooling_time", "s", "cooling time"),
             Output("fourier_number", "1", "Fo = alpha*t/L^2 (L = half thickness or radius)")],
    formula=[("theta/theta_i = C1 * exp(-zeta1^2 * Fo)  (one-term solution, fixed surface temperature, Bi -> inf)",
              cite(INCROPERA7, "Secs. 5.5-5.6 (plane wall and radial systems: one-term approximation) and "
                               "Table 5.1 (Bi -> inf)")),
             "plate: zeta1 = pi/2, C1 = 4/pi (centre), 8/pi^2 (mean);  t = s^2/(pi^2*alpha) * ln(C*(Tm-Tw)/(Te-Tw))",
             ("rod: zeta1 = 2.404826 (first zero of J0), C1 = 2/(zeta1*J1(zeta1)) = 1.60197 (centre), "
              "4/zeta1^2 = 0.69166 (mean); t = R^2/(zeta1^2*alpha) * ln(C*(Tm-Tw)/(Te-Tw))",
              cite(ABRAMOWITZ, "Table 9.5 (zeros of J0 and values of J1 there)"))],
    assumptions=["mold surface held at Tw from the start (perfect contact, Bi -> infinity)",
                 "constant thermal diffusivity; latent heat of crystallisation neglected (semi-crystalline "
                 "resins cool slower)", "1-D conduction (wide plate or long rod)",
                 "one-term series valid for Fo >= 0.2"],
    citations=[cite(INCROPERA7, "Secs. 5.5-5.6 (plane wall and radial systems with convection; one-term "
                                "approximation) and Table 5.1")],
    confidence="medium",
    accuracy="one-term approximation within about 2 % of the series solution for Fo > 0.2 (Incropera 7e Secs. "
             "5.5-5.6); real cycle times also depend on contact, crystallisation and the ejection criterion",
    tags=["cooling time", "injection molding", "cycle time", "ejection temperature", "wall thickness",
          "mold temperature", "transient conduction"],
    constraints=[Constraint("t_melt > t_eject > t_mold",
                            lambda v: v["t_melt"] > v["t_eject"] > v["t_mold"],
                            fix="the ejection temperature must lie between the mold and melt temperatures")],
    golden=[
        Golden({"geometry": "plate", "thickness": "2 mm", "alpha": "0.1 mm^2/s", "t_melt": "230 degC",
                "t_mold": "50 degC", "t_eject": "90 degC"},
               {"cooling_time": 7.07482, "fourier_number": 0.707482}, rel_tol=1e-6,
               source="hand: (Tm-Tw)/(Te-Tw) = 180/40 = 4.5; ln(4/pi*4.5) = ln(5.7295780) = 1.7456419; "
                      "t = 2^2/(pi^2*0.1)*1.7456419 = 4.0528473*1.7456419 = 7.074820 s; Fo = 0.1*7.07482/1^2",
               kind="hand"),
        Golden({"geometry": "rod", "thickness": "6 mm", "alpha": "0.12 mm^2/s", "t_melt": "250 degC",
                "t_mold": "40 degC", "t_eject": "60 degC", "criterion": "average"},
               {"cooling_time": 25.71309, "fourier_number": 0.3428412}, rel_tol=1e-5,
               source="hand: 210/20 = 10.5; C = 4/2.4048256^2 = 0.6916603; ln(0.6916603*10.5) = ln(7.2624329) = "
                      "1.9827149; Fo = 1.9827149/5.7831860 = 0.3428413; t = 0.3428412*3^2/0.12 = 25.71309 s",
               kind="hand"),
        Golden({"geometry": "plate", "thickness": "2 mm", "alpha": "0.1 mm^2/s", "t_melt": "230 degC",
                "t_mold": "50 degC", "t_eject": "220 degC"}, raises="RangeError",
               source="Te close to Tm gives Fo < 0.2 where the one-term solution is invalid -> refused", kind="hand"),
    ],
)
def molding_cooling_time(geometry, thickness, alpha, t_melt, t_mold, t_eject, criterion):
    ratio = (t_melt - t_mold) / (t_eject - t_mold)
    if geometry == "plate":
        half = thickness / 2.0
        z1 = math.pi / 2.0
        c = 4.0 / math.pi if criterion == "centerline" else 8.0 / math.pi ** 2
    else:
        half = thickness / 2.0
        z1 = J0_ZERO1
        c = 2.0 / (z1 * J1_AT_J0_ZERO1) if criterion == "centerline" else 4.0 / z1 ** 2
    arg = c * ratio
    fo = math.log(arg) / z1 ** 2 if arg > 1.0 else 0.0
    if fo < 0.2:
        raise RangeError(f"Fourier number Fo = {fo:.3g} < 0.2: the ejection temperature is too close to the melt "
                         "temperature for the one-term solution", fix="use a lower ejection temperature, or a "
                         "full series / numerical transient solution")
    t = fo * half ** 2 / alpha
    return {"cooling_time": t, "fourier_number": fo}
