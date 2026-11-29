"""Section properties of plane areas: area, centroid, second moments, elastic and plastic section moduli,
radii of gyration and torsion constants. x is the horizontal centroidal axis (bending about x = 'strong-axis'
bending of an upright section), y the vertical one."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite

from ._refs import (AISC_MANUAL15, C_GERE_SECTIONS, C_ROARK_TORSION, C_SHIG_TORSION, GERE8, inp_i)

C_AISC_SHAPES = cite(AISC_MANUAL15, "Part 1, Table 1-1 (W-shapes: dimensions and properties) - golden "
                                    "reference values")
C_PLASTIC = cite(GERE8, "Ch. 6 (inelastic bending: plastic modulus Z, rectangle Z = b h^2 / 4, circle Z = d^3 / 6, "
                        "doubly symmetric I-section)")


def _rect_torsion_j(w: float, t: float) -> float:
    """Roark 8e Table 10.7 case 4 torsion constant of a solid w x t rectangle (w >= t), full dimensions."""
    a, b = max(w, t), min(w, t)
    r = b / a
    return a * b ** 3 * (1.0 / 3.0 - 0.21 * r * (1.0 - r ** 4 / 12.0))


# ------------------------------------------------------------------------------------------------ rectangle
@calculator(
    id="section_rectangle",
    title="Section properties of a solid rectangle (A, I, S, Z, r, torsion J)",
    description="Area, centroidal second moments of area, elastic section moduli, plastic moduli, radii of "
                "gyration and the St-Venant torsion constant of a solid rectangular cross-section b x h.",
    inputs=[Input("width", "m", "width b (horizontal, parallel to the x bending axis)", gt=0, aliases=("b",)),
            Input("height", "m", "height h (vertical, depth in strong-axis bending)", gt=0, aliases=("h", "depth"))],
    outputs=[Output("area", "m^2", "cross-sectional area A = b h"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis, b h^3 / 12"),
             Output("i_y", "m^4", "second moment about the vertical centroidal axis, h b^3 / 12"),
             Output("s_x", "m^3", "elastic section modulus for bending about x, b h^2 / 6"),
             Output("s_y", "m^3", "elastic section modulus for bending about y, h b^2 / 6"),
             Output("z_x", "m^3", "plastic section modulus about x, b h^2 / 4"),
             Output("z_y", "m^3", "plastic section modulus about y, h b^2 / 4"),
             Output("r_x", "m", "radius of gyration about x, h / sqrt(12)"),
             Output("r_y", "m", "radius of gyration about y, b / sqrt(12)"),
             Output("j_torsion", "m^4", "St-Venant torsion constant (NOT the polar moment), Roark formula")],
    formula=["A = b h", "I_x = b h^3 / 12, I_y = h b^3 / 12", "S = I / c with c = half depth",
             ("Z_x = b h^2 / 4", C_PLASTIC), "r = sqrt(I / A)",
             ("J = a c^3 [1/3 - 0.21 (c/a) (1 - (c/a)^4 / 12)]  (a = longer side, c = shorter side)",
              C_ROARK_TORSION)],
    assumptions=["solid rectangle, sharp corners", "axes through the centroid parallel to the sides",
                 "J is the torsion constant of a solid section (for torsion stress use torsion_rectangular_bar)"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["section properties", "moment of inertia", "second moment of area", "area moment", "rectangle",
          "section modulus", "plastic modulus", "radius of gyration", "bar", "plate", "beam section"],
    golden=[
        Golden({"width": "100 mm", "height": "200 mm"},
               {"area": "20000 mm^2", "i_x": "66666666.67 mm^4", "i_y": "16666666.67 mm^4",
                "s_x": "666666.67 mm^3", "z_x": "1000000 mm^3", "r_x": "57.73502692 mm", "r_y": "28.86751346 mm",
                "j_torsion": "45776041.67 mm^4"}, rel_tol=1e-8,
               source="hand: A = 100*200 = 20000 mm^2; Ix = 100*200^3/12 = 6.6666667e7 mm^4; Iy = 200*100^3/12 = "
                      "1.6666667e7; Sx = 100*200^2/6 = 666666.67 mm^3; Zx = 100*200^2/4 = 1e6 mm^3; "
                      "rx = 200/sqrt(12) = 57.735027 mm; J = 200*100^3*(1/3 - 0.21*0.5*(1 - 0.5^4/12)) = "
                      "2e8*0.22888021 = 45776041.67 mm^4", kind="hand"),
        Golden({"width": "50 mm", "height": "50 mm"},
               {"j_torsion": "878750 mm^4", "i_x": "520833.33 mm^4"}, tol={"j_torsion": 3e-3, "i_x": 1e-7},
               source="Beer, Johnston, DeWolf, Mazurek, Mechanics of Materials 7e Table 3.1, square bar a/b = 1.0: "
                      "c2 = 0.1406 -> J = 0.1406*50^4 = 878750 mm^4 (Roark's formula gives 880208, 0.17% higher); "
                      "Ix = 50^4/12 = 520833.33 mm^4", kind="published"),
        Golden({"width": "0 mm", "height": "10 mm"}, raises="RangeError", source="zero width is refused",
               kind="hand"),
    ],
)
def section_rectangle(width, height):
    b, h = width, height
    a = b * h
    ix, iy = b * h ** 3 / 12.0, h * b ** 3 / 12.0
    return {"area": a, "i_x": ix, "i_y": iy, "s_x": b * h * h / 6.0, "s_y": h * b * b / 6.0,
            "z_x": b * h * h / 4.0, "z_y": h * b * b / 4.0, "r_x": h / math.sqrt(12.0), "r_y": b / math.sqrt(12.0),
            "j_torsion": _rect_torsion_j(b, h)}


# ------------------------------------------------------------------------------------------------ round / tube
@calculator(
    id="section_circle",
    title="Section properties of a solid round bar or round tube (A, I, J, S, Z, r)",
    description="Area, second moment about a diameter, polar moment J, elastic and plastic section moduli and "
                "radius of gyration of a solid circle or a hollow circular tube (give d_inner for a tube).",
    inputs=[Input("d_outer", "m", "outer diameter", gt=0, aliases=("diameter", "d", "od")),
            Input("d_inner", "m", "inner diameter of a tube (omit for a solid bar)", min=0, optional=True,
                  aliases=("id",))],
    outputs=[Output("area", "m^2", "cross-sectional area pi (do^2 - di^2) / 4"),
             Output("i", "m^4", "second moment about any diameter pi (do^4 - di^4) / 64"),
             Output("j_polar", "m^4", "polar moment of area pi (do^4 - di^4) / 32 (= torsion constant of a "
                                      "circular section)"),
             Output("s", "m^3", "elastic section modulus I / (do / 2)"),
             Output("z_plastic", "m^3", "plastic section modulus (do^3 - di^3) / 6"),
             Output("r", "m", "radius of gyration sqrt(do^2 + di^2) / 4")],
    formula=["A = pi (do^2 - di^2) / 4", "I = pi (do^4 - di^4) / 64", "J = 2 I", "S = 2 I / do",
             ("Z = (do^3 - di^3) / 6", C_PLASTIC), "r = sqrt(I / A) = sqrt(do^2 + di^2) / 4"],
    assumptions=["circular section, concentric bore", "di = 0 for a solid bar"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["section properties", "moment of inertia", "polar moment", "round bar", "shaft", "tube", "pipe",
          "hollow circle", "circle", "section modulus", "radius of gyration"],
    constraints=[Constraint("d_inner < d_outer", lambda v: v["d_inner"] is None or v["d_inner"] < v["d_outer"],
                            fix="d_inner must be smaller than d_outer")],
    golden=[
        Golden({"d_outer": "100 mm"},
               {"area": "7853.9816 mm^2", "i": "4908738.52 mm^4", "j_polar": "9817477.04 mm^4",
                "s": "98174.770 mm^3", "z_plastic": "166666.667 mm^3", "r": "25 mm"}, rel_tol=1e-8,
               source="hand: A = pi*100^2/4 = 7853.9816 mm^2; I = pi*100^4/64 = 4908738.52 mm^4; J = 2I = "
                      "9817477.04; S = pi*100^3/32 = 98174.770 mm^3; Z = 100^3/6 = 166666.667 mm^3; r = d/4 = 25 mm",
               kind="hand"),
        Golden({"d_outer": "100 mm", "d_inner": "80 mm"},
               {"area": "2827.4334 mm^2", "i": "2898119.22 mm^4", "s": "57962.3845 mm^3",
                "z_plastic": "81333.333 mm^3", "r": "32.015621 mm"}, rel_tol=1e-8,
               source="hand: A = pi*(100^2 - 80^2)/4 = pi*3600/4 = 2827.4334 mm^2; I = pi*(1e8 - 4.096e7)/64 = "
                      "pi*5.904e7/64 = 2898119.22 mm^4; S = I/50 = 57962.3845 mm^3; Z = (1e6 - 512000)/6 = "
                      "81333.333 mm^3; r = sqrt(10000 + 6400)/4 = 32.015621 mm", kind="hand"),
        Golden({"d_outer": "50 mm", "d_inner": "60 mm"}, raises="InputError",
               source="bore larger than the outside diameter is refused", kind="hand"),
    ],
)
def section_circle(d_outer, d_inner):
    do, di = d_outer, (d_inner or 0.0)
    i = math.pi * (do ** 4 - di ** 4) / 64.0
    a = math.pi * (do * do - di * di) / 4.0
    return {"area": a, "i": i, "j_polar": 2.0 * i, "s": 2.0 * i / do, "z_plastic": (do ** 3 - di ** 3) / 6.0,
            "r": math.sqrt(do * do + di * di) / 4.0}


# ------------------------------------------------------------------------------------------------ box
@calculator(
    id="section_box",
    title="Section properties of a rectangular tube / box section (uniform wall)",
    description="Area, second moments, section moduli, plastic moduli, radii of gyration and Bredt torsion "
                "constant of a rectangular hollow section (RHS / SHS) with sharp corners and uniform wall.",
    inputs=[Input("width", "m", "outer width B (horizontal)", gt=0, aliases=("b",)),
            Input("height", "m", "outer height H (vertical)", gt=0, aliases=("h", "depth")),
            Input("wall", "m", "wall thickness t (uniform)", gt=0, aliases=("t", "thickness"))],
    outputs=[Output("area", "m^2", "cross-sectional area B H - b h"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis"),
             Output("i_y", "m^4", "second moment about the vertical centroidal axis"),
             Output("s_x", "m^3", "elastic section modulus about x, I_x / (H / 2)"),
             Output("s_y", "m^3", "elastic section modulus about y, I_y / (B / 2)"),
             Output("z_x", "m^3", "plastic section modulus about x, (B H^2 - b h^2) / 4"),
             Output("z_y", "m^3", "plastic section modulus about y, (H B^2 - h b^2) / 4"),
             Output("r_x", "m", "radius of gyration about x"),
             Output("r_y", "m", "radius of gyration about y"),
             Output("j_torsion", "m^4", "torsion constant 4 A_m^2 t / p (thin-walled closed section, Bredt)")],
    formula=["b = B - 2 t, h = H - 2 t", "A = B H - b h", "I_x = (B H^3 - b h^3) / 12", "I_y = (H B^3 - h b^3) / 12",
             ("Z_x = (B H^2 - b h^2) / 4", C_PLASTIC),
             ("J = 4 A_m^2 t / p, A_m = (B - t)(H - t), p = 2 [(B - t) + (H - t)]", C_SHIG_TORSION)],
    assumptions=["sharp (unrounded) corners; rounded corners of real tubes reduce A and I by a few %",
                 "uniform wall thickness", "J uses thin-wall theory (accurate for t << B, H)"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["section properties", "box section", "rectangular tube", "square tube", "RHS", "SHS", "hollow section",
          "moment of inertia", "section modulus", "torsion constant"],
    constraints=[Constraint("2 * wall < min(width, height)", lambda v: 2 * v["wall"] < min(v["width"], v["height"]),
                            fix="the wall must be thinner than half the smaller outer dimension")],
    golden=[
        Golden({"width": "100 mm", "height": "200 mm", "wall": "10 mm"},
               {"area": "5600 mm^2", "i_x": "27786666.67 mm^4", "i_y": "8986666.67 mm^4", "s_x": "277866.667 mm^3",
                "z_x": "352000 mm^3", "j_torsion": "20886428.57 mm^4"}, rel_tol=1e-8,
               source="hand: b = 80, h = 180; A = 20000 - 14400 = 5600 mm^2; Ix = (100*200^3 - 80*180^3)/12 = "
                      "(8e8 - 4.6656e8)/12 = 27786666.67; Iy = (200*100^3 - 180*80^3)/12 = 8986666.67; Sx = Ix/100; "
                      "Zx = (100*200^2 - 80*180^2)/4 = 352000; J = 4*(90*190)^2*10/(2*(90+190)) = "
                      "4*17100^2*10/560 = 20886428.57 mm^4", kind="hand"),
        Golden({"width": "50 mm", "height": "50 mm", "wall": "5 mm"},
               {"area": "900 mm^2", "i_x": "307500 mm^4", "s_x": "12300 mm^3", "z_x": "15250 mm^3",
                "r_x": "18.484228 mm", "j_torsion": "455625 mm^4"}, rel_tol=1e-7,
               source="hand: A = 2500 - 1600 = 900; I = (50^4 - 40^4)/12 = 3690000/12 = 307500 mm^4; S = 307500/25 "
                      "= 12300; Z = (50*2500 - 40*1600)/4 = 15250; r = sqrt(307500/900) = 18.484228 mm; "
                      "J = 4*45^4*5/180 = 455625 mm^4", kind="hand"),
        Golden({"width": "40 mm", "height": "40 mm", "wall": "20 mm"}, raises="InputError",
               source="wall of half the width leaves no hole -> refused", kind="hand"),
    ],
)
def section_box(width, height, wall):
    bo, ho, t = width, height, wall
    bi, hi = bo - 2 * t, ho - 2 * t
    a = bo * ho - bi * hi
    ix = (bo * ho ** 3 - bi * hi ** 3) / 12.0
    iy = (ho * bo ** 3 - hi * bi ** 3) / 12.0
    am = (bo - t) * (ho - t)
    p = 2.0 * ((bo - t) + (ho - t))
    return {"area": a, "i_x": ix, "i_y": iy, "s_x": ix / (ho / 2), "s_y": iy / (bo / 2),
            "z_x": (bo * ho * ho - bi * hi * hi) / 4.0, "z_y": (ho * bo * bo - hi * bi * bi) / 4.0,
            "r_x": math.sqrt(ix / a), "r_y": math.sqrt(iy / a), "j_torsion": 4.0 * am * am * t / p}


# ------------------------------------------------------------------------------------------------ I-beam
@calculator(
    id="section_i_beam",
    title="Section properties of a doubly symmetric I-beam / W / H section (no fillets)",
    description="Area, strong- and weak-axis second moments, section moduli, plastic moduli, radii of gyration "
                "and approximate torsion constant of a doubly symmetric I-section from depth, flange and web "
                "dimensions (web-flange fillets ignored).",
    inputs=[Input("depth", "m", "overall depth d (outside of flange to outside of flange)", gt=0, aliases=("d",)),
            Input("flange_width", "m", "flange width b_f", gt=0, aliases=("bf",)),
            Input("flange_thickness", "m", "flange thickness t_f", gt=0, aliases=("tf",)),
            Input("web_thickness", "m", "web thickness t_w", gt=0, aliases=("tw",))],
    outputs=[Output("area", "m^2", "cross-sectional area"),
             Output("i_x", "m^4", "strong-axis second moment"),
             Output("i_y", "m^4", "weak-axis second moment"),
             Output("s_x", "m^3", "strong-axis elastic section modulus I_x / (d / 2)"),
             Output("s_y", "m^3", "weak-axis elastic section modulus I_y / (b_f / 2)"),
             Output("z_x", "m^3", "strong-axis plastic section modulus"),
             Output("z_y", "m^3", "weak-axis plastic section modulus"),
             Output("r_x", "m", "strong-axis radius of gyration"),
             Output("r_y", "m", "weak-axis radius of gyration"),
             Output("j_torsion", "m^4", "torsion constant (2 b_f t_f^3 + h_w t_w^3) / 3 (thin open section)")],
    formula=["h_w = d - 2 t_f", "A = 2 b_f t_f + h_w t_w", "I_x = [b_f d^3 - (b_f - t_w) h_w^3] / 12",
             "I_y = 2 t_f b_f^3 / 12 + h_w t_w^3 / 12",
             ("Z_x = b_f t_f (d - t_f) + t_w h_w^2 / 4,  Z_y = b_f^2 t_f / 2 + h_w t_w^2 / 4", C_PLASTIC),
             ("J = (2 b_f t_f^3 + h_w t_w^3) / 3", C_SHIG_TORSION)],
    assumptions=["doubly symmetric section, flanges and web are rectangles",
                 "web-flange fillets ignored: rolled shapes have 1-3% larger A, I and Z than this model"],
    citations=[C_GERE_SECTIONS, C_AISC_SHAPES],
    confidence="high",
    accuracy="within ~3% of tabulated rolled-shape properties (fillets omitted)",
    tags=["section properties", "I-beam", "W shape", "wide flange", "H beam", "universal beam", "moment of inertia",
          "section modulus", "plastic modulus", "steel section"],
    constraints=[Constraint("2 * flange_thickness < depth and web_thickness <= flange_width",
                            lambda v: 2 * v["flange_thickness"] < v["depth"] and v["web_thickness"] <= v["flange_width"],
                            fix="flanges must leave a web (2 tf < d) and the web cannot be wider than the flange")],
    golden=[
        Golden({"depth": "300 mm", "flange_width": "200 mm", "flange_thickness": "20 mm", "web_thickness": "10 mm"},
               {"area": "10600 mm^2", "i_x": "171713333.33 mm^4", "i_y": "26688333.33 mm^4",
                "z_x": "1289000 mm^3", "s_x": "1144755.56 mm^3"}, rel_tol=1e-8,
               source="hand: hw = 260; A = 2*200*20 + 260*10 = 10600; Ix = (200*300^3 - 190*260^3)/12 = "
                      "(5.4e9 - 3.33944e9)/12 = 171713333.33; Iy = 2*20*200^3/12 + 260*10^3/12 = 26688333.33; "
                      "Zx = 200*20*280 + 10*260^2/4 = 1289000; Sx = Ix/150 = 1144755.56 mm^3", kind="hand"),
        Golden({"depth": "8.00 in", "flange_width": "7.995 in", "flange_thickness": "0.435 in",
                "web_thickness": "0.285 in"},
               {"i_x": "110 in^4", "i_y": "37.1 in^4", "z_x": "30.4 in^3", "area": "9.13 in^2"}, rel_tol=0.03,
               source="AISC Steel Construction Manual 15th ed. (2017) Table 1-1, W8x31: Ix = 110 in^4, Iy = 37.1 "
                      "in^4, Zx = 30.4 in^3, A = 9.13 in^2 (tabulated values include fillets; this no-fillet model "
                      "gives Ix = 108.2, Zx = 29.9, A = 8.99 -> 3% tolerance)", kind="published"),
    ],
)
def section_i_beam(depth, flange_width, flange_thickness, web_thickness):
    d, bf, tf, tw = depth, flange_width, flange_thickness, web_thickness
    hw = d - 2.0 * tf
    a = 2.0 * bf * tf + hw * tw
    ix = (bf * d ** 3 - (bf - tw) * hw ** 3) / 12.0
    iy = 2.0 * tf * bf ** 3 / 12.0 + hw * tw ** 3 / 12.0
    return {"area": a, "i_x": ix, "i_y": iy, "s_x": ix / (d / 2), "s_y": iy / (bf / 2),
            "z_x": bf * tf * (d - tf) + tw * hw * hw / 4.0, "z_y": bf * bf * tf / 2.0 + hw * tw * tw / 4.0,
            "r_x": math.sqrt(ix / a), "r_y": math.sqrt(iy / a),
            "j_torsion": (2.0 * bf * tf ** 3 + hw * tw ** 3) / 3.0}


# ------------------------------------------------------------------------------------------------ tee
@calculator(
    id="section_tee",
    title="Section properties of a T-section (centroid, I, top/bottom section moduli)",
    description="Centroid position, centroidal second moments and the two elastic section moduli of a T-section "
                "(flange on top, stem below), as for a tee beam or a rib under a plate.",
    inputs=[Input("flange_width", "m", "flange width b_f", gt=0, aliases=("bf",)),
            Input("flange_thickness", "m", "flange thickness t_f", gt=0, aliases=("tf",)),
            Input("stem_height", "m", "stem (web) height below the flange, h_s (excluding the flange)", gt=0),
            Input("stem_thickness", "m", "stem (web) thickness t_w", gt=0, aliases=("tw",))],
    outputs=[Output("area", "m^2", "cross-sectional area"),
             Output("y_bar", "m", "centroid distance measured DOWN from the top of the flange"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis"),
             Output("i_y", "m^4", "second moment about the vertical axis of symmetry"),
             Output("s_x_top", "m^3", "section modulus to the top fibre, I_x / y_bar"),
             Output("s_x_bottom", "m^3", "section modulus to the bottom of the stem, I_x / (d - y_bar)"),
             Output("r_x", "m", "radius of gyration about x")],
    formula=["A = b_f t_f + h_s t_w", "y_bar = [b_f t_f (t_f / 2) + h_s t_w (t_f + h_s / 2)] / A",
             "I_x = sum[b h^3 / 12 + A_i (y_i - y_bar)^2]  (parallel-axis theorem)",
             "I_y = t_f b_f^3 / 12 + h_s t_w^3 / 12", "S_top = I_x / y_bar, S_bottom = I_x / (t_f + h_s - y_bar)"],
    assumptions=["flange and stem are rectangles; fillets ignored", "stem centred on the flange"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["section properties", "tee", "T-section", "T beam", "rib", "centroid", "neutral axis",
          "moment of inertia", "section modulus"],
    constraints=[Constraint("stem_thickness <= flange_width", lambda v: v["stem_thickness"] <= v["flange_width"],
                            fix="the stem cannot be wider than the flange")],
    golden=[
        Golden({"flange_width": "100 mm", "flange_thickness": "20 mm", "stem_height": "80 mm",
                "stem_thickness": "20 mm"},
               {"area": "3600 mm^2", "y_bar": "32.222222 mm", "i_x": "3142222.222 mm^4", "i_y": "1720000 mm^4",
                "s_x_top": "97517.241 mm^3", "s_x_bottom": "46360.656 mm^3"}, rel_tol=1e-7,
               source="hand: A1 = 2000 at 10, A2 = 1600 at 60 -> y = 116000/3600 = 32.222222 mm; Ix = 66666.67 + "
                      "2000*22.2222^2 + 853333.33 + 1600*27.7778^2 = 3142222.22 mm^4; Iy = 20*100^3/12 + 80*20^3/12 "
                      "= 1720000; S_top = Ix/32.2222 = 97517.24; S_bot = Ix/67.7778 = 46360.66 mm^3", kind="hand"),
        Golden({"flange_width": "6 in", "flange_thickness": "1 in", "stem_height": "5 in", "stem_thickness": "1 in"},
               {"area": "11 in^2", "y_bar": "1.8636364 in", "i_x": "35.462121 in^4"}, rel_tol=1e-7,
               source="hand: y = (6*0.5 + 5*3.5)/11 = 20.5/11 = 1.8636364 in; Ix = 6/12 + 6*1.3636364^2 + 125/12 "
                      "+ 5*1.6363636^2 = 0.5 + 11.157025 + 10.416667 + 13.388430 = 35.462121 in^4", kind="hand"),
    ],
)
def section_tee(flange_width, flange_thickness, stem_height, stem_thickness):
    bf, tf, hs, tw = flange_width, flange_thickness, stem_height, stem_thickness
    a1, a2 = bf * tf, hs * tw
    y1, y2 = tf / 2.0, tf + hs / 2.0
    a = a1 + a2
    yb = (a1 * y1 + a2 * y2) / a
    ix = bf * tf ** 3 / 12.0 + a1 * (yb - y1) ** 2 + tw * hs ** 3 / 12.0 + a2 * (y2 - yb) ** 2
    iy = tf * bf ** 3 / 12.0 + hs * tw ** 3 / 12.0
    return {"area": a, "y_bar": yb, "i_x": ix, "i_y": iy, "s_x_top": ix / yb, "s_x_bottom": ix / (tf + hs - yb),
            "r_x": math.sqrt(ix / a)}


# ------------------------------------------------------------------------------------------------ triangle
@calculator(
    id="section_triangle",
    title="Section properties of a triangle (centroid, I about centroid and base, S)",
    description="Area, centroid height and second moments of a triangle of base b and height h (gussets, ribs, "
                "triangular fillets): about the horizontal centroidal axis, about the base, and the section moduli "
                "to the apex and to the base. I_y is given for an isosceles triangle.",
    inputs=[Input("base", "m", "base width b (horizontal)", gt=0, aliases=("b",)),
            Input("height", "m", "height h perpendicular to the base", gt=0, aliases=("h",))],
    outputs=[Output("area", "m^2", "area b h / 2"), Output("y_bar", "m", "centroid height above the base h / 3"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis b h^3 / 36"),
             Output("i_base", "m^4", "second moment about the base b h^3 / 12"),
             Output("i_y_isosceles", "m^4", "second moment about the vertical axis of symmetry h b^3 / 48 "
                                            "(isosceles triangle)"),
             Output("s_apex", "m^3", "section modulus to the apex I_x / (2h/3)"),
             Output("s_base", "m^3", "section modulus to the base I_x / (h/3)")],
    formula=["A = b h / 2, y_bar = h / 3", "I_x = b h^3 / 36", "I_base = b h^3 / 12 (= I_x + A (h/3)^2)",
             "I_y = h b^3 / 48 (isosceles)"],
    assumptions=["triangle with a horizontal base", "I_x and I_base hold for any triangle with that base and height; "
                 "I_y only for the isosceles case"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["section properties", "triangle", "gusset", "rib", "centroid", "moment of inertia", "triangular section"],
    golden=[
        Golden({"base": "60 mm", "height": "90 mm"},
               {"area": "2700 mm^2", "y_bar": "30 mm", "i_x": "1215000 mm^4", "i_base": "3645000 mm^4",
                "i_y_isosceles": "405000 mm^4", "s_apex": "20250 mm^3", "s_base": "40500 mm^3"}, rel_tol=1e-9,
               source="hand: A = 60*90/2 = 2700; y = 30; Ix = 60*90^3/36 = 1215000; I_base = 60*90^3/12 = 3645000 "
                      "(= 1215000 + 2700*30^2); Iy = 90*60^3/48 = 405000; S = 1215000/60 = 20250, 1215000/30 = 40500",
               kind="hand"),
        Golden({"base": "3 in", "height": "3 in"}, {"i_x": "2.25 in^4", "area": "4.5 in^2"}, rel_tol=1e-9,
               source="hand: Ix = 3*27/36 = 2.25 in^4; A = 4.5 in^2", kind="hand"),
    ],
)
def section_triangle(base, height):
    b, h = base, height
    ix = b * h ** 3 / 36.0
    return {"area": b * h / 2.0, "y_bar": h / 3.0, "i_x": ix, "i_base": b * h ** 3 / 12.0,
            "i_y_isosceles": h * b ** 3 / 48.0, "s_apex": ix / (2.0 * h / 3.0), "s_base": ix / (h / 3.0)}


# ------------------------------------------------------------------------------------------------ composite
@calculator(
    id="composite_section_rectangles",
    title="Composite section built from rectangles (and rectangular holes): centroid, I, S",
    description="Section properties of any section made of axis-aligned rectangles: channels, angles, Z, built-up "
                "and unsymmetric sections, plates with slots. Each rectangle is given by width, height and the "
                "position of its centre; holes are subtracted. Returns centroid, centroidal I_x, I_y, product I_xy, "
                "principal moments and the extreme-fibre section moduli.",
    inputs=[Input("widths", "m", "width (x extent) of each rectangle", gt=0, many=True, max_items=200),
            Input("heights", "m", "height (y extent) of each rectangle", gt=0, many=True, max_items=200),
            Input("y_centers", "m", "y coordinate of each rectangle's centre (any datum, e.g. bottom of section)",
                  many=True, max_items=200),
            Input("x_centers", "m", "x coordinate of each rectangle's centre (omit: all 0, i.e. centred)",
                  many=True, max_items=200, optional=True),
            Input("holes", "bool", "for each rectangle: true if it is a HOLE to subtract (omit: none are holes)",
                  many=True, max_items=200, optional=True)],
    outputs=[Output("area", "m^2", "net area"),
             Output("x_bar", "m", "centroid x (same datum as x_centers)"),
             Output("y_bar", "m", "centroid y (same datum as y_centers)"),
             Output("i_x", "m^4", "second moment about the horizontal centroidal axis"),
             Output("i_y", "m^4", "second moment about the vertical centroidal axis"),
             Output("i_xy", "m^4", "product of area about the centroidal axes (0 for a symmetric section)"),
             Output("i_max", "m^4", "major principal second moment"),
             Output("i_min", "m^4", "minor principal second moment"),
             Output("s_x_top", "m^3", "I_x / (distance from centroid to the topmost edge)"),
             Output("s_x_bottom", "m^3", "I_x / (distance from centroid to the bottommost edge)")],
    formula=["A = sum(+/- b h)", "x_bar = sum(A_i x_i) / A, y_bar = sum(A_i y_i) / A",
             "I_x = sum(+/- [b h^3 / 12 + A_i (y_i - y_bar)^2]), I_y likewise",
             "I_xy = sum(+/- A_i (x_i - x_bar)(y_i - y_bar))",
             "I_max,min = (I_x + I_y)/2 +/- sqrt(((I_x - I_y)/2)^2 + I_xy^2)"],
    assumptions=["rectangles are axis-aligned and do not overlap each other (except holes inside solids)",
                 "holes lie fully inside solid rectangles",
                 "extreme fibres taken from the outer edges of the solid rectangles"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["composite section", "built-up section", "centroid", "parallel axis", "moment of inertia", "channel",
          "angle", "Z section", "unsymmetric", "product of inertia", "principal axes", "hole", "custom section"],
    constraints=[Constraint("all lists have the same length",
                            lambda v: len(v["widths"]) == len(v["heights"]) == len(v["y_centers"])
                            and (v["x_centers"] is None or len(v["x_centers"]) == len(v["widths"]))
                            and (v["holes"] is None or len(v["holes"]) == len(v["widths"])),
                            fix="give one width, height, y_center (and x_center, hole flag) per rectangle")],
    golden=[
        Golden({"widths": ["100 mm", "20 mm"], "heights": ["20 mm", "80 mm"], "y_centers": ["90 mm", "40 mm"]},
               {"area": "3600 mm^2", "y_bar": "67.777778 mm", "i_x": "3142222.222 mm^4", "i_y": "1720000 mm^4",
                "i_xy": 0.0, "s_x_bottom": "46360.656 mm^3"}, rel_tol=1e-7, abs_tol=1e-15,
               source="hand: the 100x20 / 20x80 tee of section_tee with the datum at the stem bottom: y = 100 - "
                      "32.222222 = 67.777778 mm; Ix = 3142222.22 mm^4 (parallel axis, see section_tee golden); "
                      "Iy = 1720000 mm^4; S_bottom = Ix/67.7778 = 46360.66 mm^3", kind="hand"),
        Golden({"widths": ["100 mm", "80 mm"], "heights": ["200 mm", "180 mm"], "y_centers": ["0 mm", "0 mm"],
                "holes": [False, True]},
               {"area": "5600 mm^2", "i_x": "27786666.67 mm^4", "i_y": "8986666.67 mm^4"}, rel_tol=1e-8,
               source="hand: 100x200 box with 10 mm wall as solid minus hole: A = 20000 - 14400 = 5600; "
                      "Ix = (100*200^3 - 80*180^3)/12 = 27786666.67 mm^4; Iy = 8986666.67 mm^4", kind="hand"),
        Golden({"widths": ["60 mm", "10 mm"], "heights": ["10 mm", "50 mm"], "y_centers": ["5 mm", "35 mm"],
                "x_centers": ["30 mm", "5 mm"]},
               {"area": "1100 mm^2", "x_bar": "18.636364 mm", "y_bar": "18.636364 mm",
                "i_x": "354621.212 mm^4", "i_y": "354621.212 mm^4", "i_xy": "-204545.4545 mm^4",
                "i_max": "559166.667 mm^4", "i_min": "150075.758 mm^4"}, rel_tol=1e-7,
               source="hand: 60x60x10 L-angle (outer corner at origin): A = 600 + 500 = 1100; x = y = 20500/1100 = "
                      "18.636364 = 205/11; Ix = 60*10^3/12 + 600*(150/11)^2 + 10*50^3/12 + 500*(180/11)^2 = 5000 + "
                      "111570.248 + 104166.667 + 133884.298 = 354621.212 mm^4 (= Iy by symmetry); Ixy = 600*(125/11)"
                      "*(-150/11) + 500*(-150/11)*(180/11) = -24750000/121 = -204545.4545; Imax,min = 354621.212 +/- "
                      "204545.4545 = 559166.667 / 150075.758 mm^4", kind="hand"),
    ],
)
def composite_section_rectangles(widths, heights, y_centers, x_centers, holes):
    n = len(widths)
    xs = x_centers if x_centers is not None else [0.0] * n
    hs = holes if holes is not None else [False] * n
    sign = [-1.0 if h else 1.0 for h in hs]
    areas = [s * b * h for s, b, h in zip(sign, widths, heights)]
    a = sum(areas)
    if a <= 0:
        raise RangeError("the holes remove all of the area (net area <= 0)", fix="check the hole flags and sizes")
    xb = sum(ai * x for ai, x in zip(areas, xs)) / a
    yb = sum(ai * y for ai, y in zip(areas, y_centers)) / a
    ix = sum(s * b * h ** 3 / 12.0 + ai * (y - yb) ** 2
             for s, b, h, ai, y in zip(sign, widths, heights, areas, y_centers))
    iy = sum(s * h * b ** 3 / 12.0 + ai * (x - xb) ** 2 for s, b, h, ai, x in zip(sign, widths, heights, areas, xs))
    ixy = sum(ai * (x - xb) * (y - yb) for ai, x, y in zip(areas, xs, y_centers))
    if ix <= 0 or iy <= 0:
        raise RangeError("net second moment is not positive (holes larger than the solids?)",
                         fix="holes must lie inside solid rectangles")
    c = (ix + iy) / 2.0
    r = math.hypot((ix - iy) / 2.0, ixy)
    top = max(y + h / 2.0 for y, h, s in zip(y_centers, heights, sign) if s > 0)
    bot = min(y - h / 2.0 for y, h, s in zip(y_centers, heights, sign) if s > 0)
    return {"area": a, "x_bar": xb, "y_bar": yb, "i_x": ix, "i_y": iy, "i_xy": ixy, "i_max": c + r, "i_min": c - r,
            "s_x_top": ix / (top - yb), "s_x_bottom": ix / (yb - bot)}


# ------------------------------------------------------------------------------------------------ parallel axis
@calculator(
    id="parallel_axis_area",
    title="Parallel-axis theorem for second moment of AREA: I = I_c + A d^2",
    description="Second moment of area of a shape about an axis parallel to its centroidal axis at distance d "
                "(for MASS moment of inertia of rotating bodies use a dynamics calculator).",
    inputs=[inp_i("i_centroid", "second moment of the area about its own centroidal axis"),
            Input("area", "m^2", "area A of the shape", gt=0),
            Input("distance", "m", "distance d between the centroidal axis and the parallel axis", min=0)],
    outputs=[Output("i", "m^4", "second moment about the parallel axis")],
    formula=["I = I_c + A d^2"],
    assumptions=["the two axes are parallel", "I_c is about the axis through the centroid"],
    citations=[C_GERE_SECTIONS],
    confidence="high",
    tags=["parallel axis theorem", "steiner", "transfer formula", "moment of inertia", "area moment", "offset axis"],
    golden=[
        Golden({"i_centroid": "66666.667 mm^4", "area": "2000 mm^2", "distance": "22.222222 mm"},
               {"i": "1054320.98 mm^4"}, rel_tol=1e-7,
               source="hand: 100x20 flange of the tee: Ic = 100*20^3/12 = 66666.667; I = 66666.667 + 2000*22.222222^2 "
                      "= 66666.667 + 987654.31 = 1054320.98 mm^4", kind="hand"),
        Golden({"i_centroid": "1 in^4", "area": "2 in^2", "distance": "3 in"}, {"i": "19 in^4"},
               source="hand: I = 1 + 2*3^2 = 19 in^4", kind="hand"),
    ],
)
def parallel_axis_area(i_centroid, area, distance):
    return {"i": i_centroid + area * distance * distance}
