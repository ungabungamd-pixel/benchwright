"""Belt and chain drives (Shigley 10e Ch. 17): open/crossed belt geometry, belt tensions (capstan), timing
(synchronous) belt drives and roller chain drives."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from ._common import bisect, shig

GEO = shig("Sec. 17-2 (Flat and Round Belt Drives), Eqs. 17-1 (open belt) and 17-2 (crossed belt): contact "
           "angles and belt length")
TENS = shig("Sec. 17-2: belt tension ratio (F1 - Fc)/(F2 - Fc) = exp(f phi); Fc = m' V^2; initial tension "
            "Fi = (F1 + F2)/2 - Fc; Sec. 17-3 (V belts: effective f = 0.5123)")
TIMING = cite("ISO 5296:2012, Synchronous belt drives - Belts with pitch codes MXL, XXL, XL, L, H, XH and XXH",
              "pitch circle: pulley pitch diameter d = z p / pi; belt pitch length = number of teeth x pitch")
CHAIN = shig("Sec. 17-5 (Roller Chain): pitch diameter D = p / sin(180 deg / N); chordal speed variation; chain "
             "length in pitches; center distance for a link count")
CHAIN_CD = cite("Tsubaki, Roller Chain General Catalog", "pp. 260-261, center distance between sprockets: 'Sprockets "
                "can be separated by any distance as long as their teeth do not touch'; optimum 30 to 50 chain "
                "pitches (up to 20 pitches for pulsating loads)",
                url="https://catalog.ustsubaki.com/view/304010177/260-261/")

CROSSED = Input("crossed", "bool", "true for a crossed (figure-8) belt", default=False,
                default_note="open belt drive (the usual layout)")


def _open_len(dl, ds, c):
    a = math.asin((dl - ds) / (2 * c))
    return math.sqrt(4 * c * c - (dl - ds) ** 2) + 0.5 * (dl * (math.pi + 2 * a) + ds * (math.pi - 2 * a)), \
        math.pi - 2 * a, math.pi + 2 * a


def _cross_len(dl, ds, c):
    a = math.asin((dl + ds) / (2 * c))
    th = math.pi + 2 * a
    return math.sqrt(4 * c * c - (dl + ds) ** 2) + 0.5 * (dl + ds) * th, th, th


def _geometry(dl, ds, c, length, crossed, length_field="belt_length", pitch=None):
    """Exact two-pulley geometry on the pitch circles. Open and crossed drives both need C > (D + d)/2: for any
    smaller C the pitch circles (and so the pulleys) intersect, whatever the belt formula would return."""
    f = _cross_len if crossed else _open_len
    touch = (dl + ds) / 2                          # pitch circles touch at C = R + r
    cmin = touch * (1 + 1e-12) + 1e-12
    if c is None:
        lmin = f(dl, ds, cmin)[0]
        if length <= lmin:
            given = f"{length / pitch:.5g}-tooth belt ({length:.5g} mm)" if pitch else f"belt length {length:.5g} mm"
            need = f"{lmin:.5g} mm = {lmin / pitch:.5g} teeth" if pitch else f"{lmin:.5g} mm"
            raise RangeError(f"{given} is too short for these pulleys: even with the pitch circles touching "
                             f"(C = (D + d)/2 = {touch:.5g} mm) the belt must be {need}",
                             fix="use a longer belt or smaller pulleys (and leave clearance between the pulley rims)",
                             field=length_field)
        c = bisect(lambda x: f(dl, ds, x)[0] - length, cmin, length)
    elif c <= cmin:
        raise RangeError(f"center distance {c:g} mm is too small: the pulley pitch circles overlap (they touch at "
                         f"C = (D + d)/2 = {touch:.5g} mm)", field="center_distance",
                         fix=f"use a center distance > {touch:.5g} mm plus clearance for the pulley rims, flanges "
                             "and hubs")
    length, ws, wl = f(dl, ds, c)
    return c, length, ws, wl


@calculator(
    id="belt_drive_geometry",
    title="Belt drive geometry: belt length <-> center distance, wrap angles (open or crossed)",
    description="Exact geometry of a two-pulley open or crossed belt drive: belt (pitch) length from the center "
                "distance, or the center distance for a belt length, wrap (contact) angles on both pulleys and the "
                "speed ratio. Use pitch diameters for V-belts and timing belts.",
    inputs=[Input("large_diameter", "mm", "larger pulley (pitch) diameter D", gt=0),
            Input("small_diameter", "mm", "smaller pulley (pitch) diameter d", gt=0),
            Input("center_distance", "mm", "center distance C (give this OR belt_length)", optional=True, gt=0),
            Input("belt_length", "mm", "belt (pitch) length L (give this OR center_distance)", optional=True, gt=0),
            CROSSED],
    outputs=[Output("belt_length", "mm", "belt (pitch) length"),
             Output("center_distance", "mm", "center distance"),
             Output("wrap_small", "deg", "contact (wrap) angle on the small pulley"),
             Output("wrap_large", "deg", "contact angle on the large pulley"),
             Output("speed_ratio", "1", "speed ratio D/d (small pulley speed / large pulley speed)")],
    formula=[("open: theta_d = pi - 2 asin((D - d)/(2C)), theta_D = pi + 2 asin((D - d)/(2C)); L = sqrt(4C^2 - (D - d)^2)"
              " + (D theta_D + d theta_d)/2", GEO),
             ("crossed: theta = pi + 2 asin((D + d)/(2C)); L = sqrt(4C^2 - (D + d)^2) + (D + d) theta / 2", GEO),
             "C for a given L: bisection on the exact L(C)"],
    constraints=[Constraint.exactly(1, ["center_distance", "belt_length"]),
                 Constraint("large_diameter >= small_diameter", lambda v: v["large_diameter"] >= v["small_diameter"],
                            fix="large_diameter is the bigger pulley")],
    assumptions=["belt follows the pitch circles, straight spans, no sag", "two pulleys",
                 "refuses C <= (D + d)/2 (pitch circles touch or overlap); real rims, flanges and hubs need more "
                 "clearance than that"],
    citations=[GEO],
    confidence="high",
    tags=["belt length", "center distance", "pulley", "wrap angle", "belt drive", "v belt", "flat belt", "crossed belt"],
    golden=[
        Golden({"large_diameter": "200 mm", "small_diameter": "100 mm", "center_distance": "500 mm"},
               {"belt_length": 1476.243, "wrap_small": 168.5217, "wrap_large": 191.4783, "speed_ratio": 2.0},
               rel_tol=2e-6,
               source="hand: asin(0.1) = 0.100167; L = sqrt(1e6 - 1e4) + (200*3.341927 + 100*2.941259)/2 = 994.987 + "
                      "481.256 = 1476.243 mm (approx. formula 2C + pi(D + d)/2 + (D - d)^2/(4C) = 1476.239); wraps "
                      "168.522 / 191.478 deg", kind="hand"),
        Golden({"large_diameter": "200 mm", "small_diameter": "100 mm", "belt_length": "1476.243 mm"},
               {"center_distance": 500.0}, rel_tol=1e-6, source="hand: inverse of the previous case -> C = 500 mm",
               kind="hand"),
        Golden({"large_diameter": "200 mm", "small_diameter": "100 mm", "center_distance": "500 mm", "crossed": True},
               {"belt_length": 1516.586, "wrap_small": 214.9152}, rel_tol=2e-6,
               source="hand: asin(0.3) = 0.304693; theta = pi + 0.609385 = 3.750978 rad = 214.915 deg; L = sqrt(1e6 - "
                      "9e4) + 300*3.750978/2 = 953.939 + 562.647 = 1516.586 mm", kind="hand"),
        Golden({"large_diameter": "200 mm", "small_diameter": "100 mm", "center_distance": "60 mm"},
               raises="RangeError", source="hand: R + r = 100 + 50 = 150 mm > 60 mm -> the pulleys overlap (the open "
                                           "formula alone returned L = 636 mm)", kind="hand"),
        Golden({"large_diameter": "200 mm", "small_diameter": "100 mm", "center_distance": "140 mm"},
               raises="RangeError", source="hand: (D - d)/2 = 50 < C = 140 < (D + d)/2 = 150 mm -> pitch circles still "
                                           "intersect", kind="hand"),
        Golden({"large_diameter": "200 mm", "small_diameter": "100 mm", "belt_length": "780 mm"},
               raises="RangeError", source="hand: shortest open belt, pitch circles touching at C = 150 mm: L = "
                                           "sqrt(90000 - 10000) + (200*3.821266 + 100*2.461919)/2 = 788.07 mm > 780 mm",
               kind="hand"),
    ],
)
def belt_drive_geometry(large_diameter, small_diameter, center_distance, belt_length, crossed):
    c, length, ws, wl = _geometry(large_diameter, small_diameter, center_distance, belt_length, crossed)
    return {"belt_length": length, "center_distance": c, "wrap_small": math.degrees(ws), "wrap_large": math.degrees(wl),
            "speed_ratio": large_diameter / small_diameter}


@calculator(
    id="belt_tension_capstan",
    title="Belt tight- and slack-side tensions for a transmitted power (flat or V-belt, capstan)",
    description="Tight-side F1, slack-side F2, centrifugal tension Fc and required initial tension Fi of a belt "
                "transmitting a power at a belt speed, from the belt-friction (capstan) equation with the wrap "
                "angle of the small pulley. V-belts use Shigley's effective friction 0.5123.",
    inputs=[Input("power", "W", "transmitted power", gt=0),
            Input("belt_speed", "m/s", "belt speed V", gt=0),
            Input("wrap_angle", "deg", "wrap angle on the controlling (small) pulley", gt=0, max="360 deg"),
            Input("belt_type", description="flat belt (give friction) or V-belt",
                  choices={"flat": "flat belt: use the given friction coefficient",
                           "v_belt": "V-belt: effective friction f = 0.5123 (Shigley Sec. 17-3)"}),
            Input("friction", "1", "belt-pulley friction coefficient (flat belts)", optional=True, gt=0, max=1.5),
            Input("mass_per_length", "kg/m", "belt mass per unit length m'", default="0 kg/m",
                  default_note="0 = neglect centrifugal tension", min=0)],
    outputs=[Output("tight_side_tension", "N", "F1"), Output("slack_side_tension", "N", "F2"),
             Output("centrifugal_tension", "N", "Fc = m' V^2"), Output("initial_tension", "N", "Fi = (F1+F2)/2 - Fc"),
             Output("effective_pull", "N", "F1 - F2 = P / V"), Output("friction_used", "1", "friction coefficient used")],
    formula=[("(F1 - Fc) / (F2 - Fc) = exp(f phi);  F1 - F2 = P / V;  Fc = m' V^2;  Fi = (F1 + F2)/2 - Fc", TENS)],
    constraints=[Constraint("flat belts need friction", lambda v: v["belt_type"] == "v_belt" or v["friction"] is not None,
                            fix="give friction for a flat belt (e.g. 0.3 leather on cast iron)")],
    assumptions=["belt at the point of slip on the controlling pulley (full friction developed)",
                 "steady speed, belt creep ignored"],
    citations=[TENS],
    confidence="high",
    tags=["belt tension", "tight side", "slack side", "capstan", "v belt", "flat belt", "initial tension", "euler"],
    golden=[
        Golden({"power": "5 kW", "belt_speed": "20 m/s", "wrap_angle": "180 deg", "belt_type": "flat", "friction": 0.3,
                "mass_per_length": "0.2 kg/m"},
               {"tight_side_tension": 489.6085, "slack_side_tension": 239.6085, "centrifugal_tension": 80.0,
                "initial_tension": 284.6085, "effective_pull": 250.0}, rel_tol=2e-6,
               source="hand: exp(0.3 pi) = 2.566332; dF = 5000/20 = 250 N; Fc = 0.2*400 = 80 N; F1 = 80 + 250*2.566332/"
                      "1.566332 = 489.609 N; F2 = 80 + 250/1.566332 = 239.609 N; Fi = 364.609 - 80 = 284.609 N",
               kind="hand"),
        Golden({"power": "4.5 kW", "belt_speed": "15 m/s", "wrap_angle": "160 deg", "belt_type": "v_belt",
                "mass_per_length": "0.1 kg/m"},
               {"tight_side_tension": 416.8024, "slack_side_tension": 116.8024, "friction_used": 0.5123}, rel_tol=2e-6,
               source="hand: exp(0.5123*2.792527) = 4.181255; dF = 300 N; Fc = 0.1*225 = 22.5 N; F1 = 22.5 + 300*4.181255/"
                      "3.181255 = 416.802 N; F2 = 22.5 + 300/3.181255 = 116.802 N", kind="hand"),
    ],
)
def belt_tension_capstan(power, belt_speed, wrap_angle, belt_type, friction, mass_per_length):
    f = 0.5123 if belt_type == "v_belt" else friction
    e = math.exp(f * math.radians(wrap_angle))
    dF = power / belt_speed
    fc = mass_per_length * belt_speed ** 2
    f1 = fc + dF * e / (e - 1)
    f2 = fc + dF / (e - 1)
    return {"tight_side_tension": f1, "slack_side_tension": f2, "centrifugal_tension": fc,
            "initial_tension": (f1 + f2) / 2 - fc, "effective_pull": dF, "friction_used": f}


@calculator(
    id="timing_belt_drive",
    title="Timing (synchronous) belt drive: pulley pitch diameters, belt teeth <-> center distance",
    description="Synchronous belt drive (GT2, HTD, T5, XL ...): pulley pitch diameters from tooth counts and pitch, "
                "belt pitch length, center distance for a belt tooth count (or belt teeth for a center distance), "
                "wrap angle and teeth in mesh on the small pulley, speed ratio.",
    inputs=[Input("profile", description="belt profile (gives the pitch); give this OR pitch",
                  table="machine_elements.timing_belt_pitches", optional=True),
            Input("pitch", "mm", "belt pitch (give this OR profile)", optional=True, gt=0),
            Input("small_pulley_teeth", "1", "teeth on the small pulley", integer=True, min=8, max=500),
            Input("large_pulley_teeth", "1", "teeth on the large pulley", integer=True, min=8, max=2000),
            Input("belt_teeth", "1", "belt tooth count (give this OR center_distance)", optional=True, integer=True,
                  min=10, max=100000),
            Input("center_distance", "mm", "center distance (give this OR belt_teeth)", optional=True, gt=0)],
    outputs=[Output("small_pitch_diameter", "mm", "small pulley pitch diameter z p / pi"),
             Output("large_pitch_diameter", "mm", "large pulley pitch diameter"),
             Output("belt_length", "mm", "belt pitch length"),
             Output("belt_teeth_exact", "1", "belt teeth for the center distance (round to an available belt)"),
             Output("center_distance", "mm", "center distance"),
             Output("wrap_small", "deg", "wrap angle on the small pulley"),
             Output("teeth_in_mesh", "1", "teeth in mesh on the small pulley (aim for >= 6)"),
             Output("speed_ratio", "1", "large / small teeth")],
    formula=[("d = z p / pi;  L = z_belt p", TIMING), ("open-belt geometry L(C) on the pitch circles", GEO),
             "teeth in mesh = z_small * wrap_small / 360 deg"],
    constraints=[Constraint.exactly(1, ["profile", "pitch"]), Constraint.exactly(1, ["belt_teeth", "center_distance"]),
                 Constraint("large_pulley_teeth >= small_pulley_teeth",
                            lambda v: v["large_pulley_teeth"] >= v["small_pulley_teeth"],
                            fix="large_pulley_teeth is the bigger pulley")],
    assumptions=["belt pitch line on the pulley pitch circles", "no tensioner / idler",
                 "refuses C <= (d1 + d2)/2 (pitch circles touch or overlap); flanges and hubs need extra clearance"],
    citations=[TIMING, GEO],
    confidence="high",
    tags=["timing belt", "gt2", "htd", "synchronous belt", "pulley", "belt teeth", "3d printer belt", "center distance"],
    golden=[
        Golden({"profile": "GT2", "small_pulley_teeth": 20, "large_pulley_teeth": 20, "belt_teeth": 200},
               {"small_pitch_diameter": 12.73240, "belt_length": 400.0, "center_distance": 180.0, "teeth_in_mesh": 10.0},
               rel_tol=1e-6, source="hand: d = 20*2/pi = 12.7324 mm; L = 200*2 = 400 mm; equal pulleys: C = (400 - pi*"
                                    "12.7324)/2 = (400 - 40)/2 = 180 mm; half wrap -> 10 teeth in mesh", kind="hand"),
        Golden({"pitch": "2 mm", "small_pulley_teeth": 20, "large_pulley_teeth": 60, "center_distance": "150 mm"},
               {"large_pitch_diameter": 38.19719, "belt_length": 381.0814, "belt_teeth_exact": 190.5407,
                "wrap_small": 170.2614, "teeth_in_mesh": 9.458969}, rel_tol=2e-6,
               source="hand: d = 12.73240 / 38.19719 mm; asin((38.19719 - 12.73240)/300) = 0.084986 rad; L = sqrt(90000 - "
                      "648.45) + (38.19719*3.311565 + 12.73240*2.971620)/2 = 381.081 mm = 190.54 teeth; wrap = 170.261 deg"
                      " -> 9.459 teeth in mesh", kind="hand"),
        Golden({"pitch": "2 mm", "small_pulley_teeth": 20, "large_pulley_teeth": 60, "center_distance": "20 mm"},
               raises="RangeError", source="hand: pitch radii 6.366 + 19.099 = 25.465 mm > C = 20 mm -> the pulleys "
                                           "overlap (the open formula alone returned 64.2 belt teeth)", kind="hand"),
        Golden({"pitch": "2 mm", "small_pulley_teeth": 20, "large_pulley_teeth": 60, "belt_teeth": 60},
               raises="RangeError", source="hand: even with the pitch circles touching (C = 25.465 mm) the belt needs "
                                           "137.44 mm = 68.7 teeth > 60", kind="hand"),
    ],
)
def timing_belt_drive(profile, pitch, small_pulley_teeth, large_pulley_teeth, belt_teeth, center_distance):
    if pitch is None:
        pitch = get_table("machine_elements.timing_belt_pitches").value("pitch", {"profile": profile})
    ds = small_pulley_teeth * pitch / math.pi
    dl = large_pulley_teeth * pitch / math.pi
    length = None if belt_teeth is None else belt_teeth * pitch
    c, length, ws, _ = _geometry(dl, ds, center_distance, length, False, length_field="belt_teeth", pitch=pitch)
    mesh = small_pulley_teeth * math.degrees(ws) / 360.0
    out = {"small_pitch_diameter": ds, "large_pitch_diameter": dl, "belt_length": length,
           "belt_teeth_exact": length / pitch, "center_distance": c, "wrap_small": math.degrees(ws),
           "teeth_in_mesh": mesh, "speed_ratio": large_pulley_teeth / small_pulley_teeth}
    if mesh < 6:
        out["_warnings"] = [f"only {mesh:.3g} teeth in mesh on the small pulley; belt makers recommend at least 6"]
    return out


@calculator(
    id="roller_chain_drive",
    title="Roller chain drive: sprocket pitch diameters, chain length in links, center distance",
    description="Roller chain drive geometry: sprocket pitch diameters, chain length in pitches for a center "
                "distance, the even link count to buy and the exact center distance for it, chain speed and the "
                "chordal speed variation of the small sprocket.",
    inputs=[Input("chain", description="chain size (gives the pitch); give this OR pitch",
                  table="machine_elements.roller_chain_pitches", optional=True),
            Input("pitch", "mm", "chain pitch (give this OR chain)", optional=True, gt=0),
            Input("small_sprocket_teeth", "1", "teeth on the small sprocket", integer=True, min=6, max=200),
            Input("large_sprocket_teeth", "1", "teeth on the large sprocket", integer=True, min=6, max=500),
            Input("center_distance", "mm", "desired center distance", gt=0),
            Input("small_sprocket_speed", "rad/s", "small sprocket speed (e.g. '1000 rpm')", gt=0)],
    outputs=[Output("small_pitch_diameter", "mm", "small sprocket pitch diameter p / sin(180/N)"),
             Output("large_pitch_diameter", "mm", "large sprocket pitch diameter"),
             Output("length_pitches", "1", "chain length in pitches for the desired center distance"),
             Output("links", "1", "even number of links to use (rounded up)", integer=True),
             Output("center_distance_for_links", "mm", "exact center distance for that link count"),
             Output("chain_speed", "m/s", "chain velocity N p n"),
             Output("chordal_speed_variation", "%", "chordal speed variation of the small sprocket")],
    formula=[("D = p / sin(180 deg / N)", CHAIN),
             ("L/p = 2C/p + (N1 + N2)/2 + (N2 - N1)^2 / (4 pi^2 C/p)", CHAIN),
             ("C = (p/4) [-A + sqrt(A^2 - 8 ((N2 - N1)/(2 pi))^2)],  A = (N1 + N2)/2 - L/p", CHAIN),
             ("dV/V = (pi/N) [1/sin(180/N) - 1/tan(180/N)];  V = N p n", CHAIN),
             ("require C > (D1 + D2)/2 (teeth must not touch); optimum C = 30..50 p", CHAIN_CD)],
    constraints=[Constraint.exactly(1, ["chain", "pitch"]),
                 Constraint("large_sprocket_teeth >= small_sprocket_teeth",
                            lambda v: v["large_sprocket_teeth"] >= v["small_sprocket_teeth"],
                            fix="large_sprocket_teeth is the bigger sprocket")],
    assumptions=["two sprockets, taut chain", "even link count avoids an offset link",
                 "refuses C <= (D1 + D2)/2 (pitch circles touch: the teeth collide); warns outside 30-50 pitches"],
    citations=[CHAIN, CHAIN_CD],
    confidence="high",
    tags=["roller chain", "sprocket", "chain length", "links", "chain drive", "pitch diameter", "bike chain"],
    golden=[
        Golden({"chain": "ANSI_40", "small_sprocket_teeth": 17, "large_sprocket_teeth": 34, "center_distance": "500 mm",
                "small_sprocket_speed": "1000 rpm"},
               {"small_pitch_diameter": 69.11583, "large_pitch_diameter": 137.6420, "length_pitches": 104.4261,
                "links": 106, "center_distance_for_links": 510.0175, "chain_speed": 3.598333,
                "chordal_speed_variation": 1.712420}, rel_tol=2e-6,
               source="hand: D1 = 12.7/sin(10.588 deg) = 69.1158 mm; L/p = 78.7402 + 25.5 + 289/(4 pi^2*39.3701) = "
                      "104.426 -> 106 links; A = 25.5 - 106 = -80.5; C = 3.175*(80.5 + sqrt(6480.25 - 8*(17/2pi)^2)) = "
                      "510.017 mm; V = 17*0.0127*1000/60 = 3.5983 m/s; dV/V = 0.017124", kind="hand"),
        Golden({"pitch": "0.5 in", "small_sprocket_teeth": 20, "large_sprocket_teeth": 20, "center_distance": "254 mm",
                "small_sprocket_speed": "600 rpm"},
               {"length_pitches": 60.0, "links": 60, "center_distance_for_links": 254.0}, rel_tol=1e-9,
               source="hand: equal sprockets: L/p = 2*20 + 20 = 60; C = p/4*(40 + 40) = 20 p = 254 mm", kind="hand"),
        Golden({"chain": "ANSI_40", "small_sprocket_teeth": 17, "large_sprocket_teeth": 34, "center_distance": "50 mm",
                "small_sprocket_speed": "1000 rpm"},
               raises="RangeError", source="hand: pitch radii 34.558 + 68.821 = 103.379 mm > C = 50 mm -> sprockets "
                                           "overlap (the formula alone returned 36 links, C = 56.16 mm)", kind="hand"),
        Golden({"chain": "ANSI_40", "small_sprocket_teeth": 17, "large_sprocket_teeth": 34, "center_distance": "100 mm",
                "small_sprocket_speed": "1000 rpm"},
               raises="RangeError", source="hand: C = 100 mm < (D1 + D2)/2 = 103.379 mm -> the teeth collide",
               kind="hand"),
    ],
)
def roller_chain_drive(chain, pitch, small_sprocket_teeth, large_sprocket_teeth, center_distance, small_sprocket_speed):
    if pitch is None:
        pitch = get_table("machine_elements.roller_chain_pitches").value("pitch", {"chain": chain})
    n1, n2, p, c = small_sprocket_teeth, large_sprocket_teeth, pitch, center_distance
    d1, d2 = p / math.sin(math.pi / n1), p / math.sin(math.pi / n2)
    touch = (d1 + d2) / 2
    if c <= touch * (1 + 1e-12):
        raise RangeError(f"center distance {c:g} mm is too small: the sprocket pitch circles overlap (they touch at "
                         f"C = (D1 + D2)/2 = {touch:.5g} mm) and the teeth would collide",
                         fix=f"use a center distance > {touch:.5g} mm plus clearance for the tooth tips (check the "
                             f"sprockets' outside diameters); 30-50 pitches = {30 * p:.4g}-{50 * p:.4g} mm is optimum",
                         field="center_distance")
    lp = 2 * c / p + (n1 + n2) / 2 + (n2 - n1) ** 2 / (4 * math.pi ** 2 * c / p)
    links = math.ceil(lp - 1e-9)
    if links % 2:
        links += 1
    a = (n1 + n2) / 2 - links
    cl = p / 4 * (-a + math.sqrt(a * a - 8 * ((n2 - n1) / (2 * math.pi)) ** 2))
    t = math.pi / n1
    out = {"small_pitch_diameter": d1, "large_pitch_diameter": d2,
           "length_pitches": lp, "links": links, "center_distance_for_links": cl,
           "chain_speed": n1 * p / 1000.0 * small_sprocket_speed / (2 * math.pi),
           "chordal_speed_variation": 100.0 * t * (1 / math.sin(t) - 1 / math.tan(t))}
    cp = c / p
    if cp < 30:
        out["_warnings"] = [f"center distance {cp:.3g} pitches is below the usual 30-50 pitch optimum (Tsubaki; for "
                            "pulsating loads up to 20 pitches is advised); check that the tooth tips clear: C > (OD1 + OD2)/2 "
                            "with the sprockets' outside diameters"]
    elif cp > 50:
        out["_warnings"] = [f"center distance {cp:.3g} pitches is above the usual 30-50 pitch optimum (Tsubaki)"]
    return out
