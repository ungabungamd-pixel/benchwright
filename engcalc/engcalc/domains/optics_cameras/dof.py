"""Depth of field, hyperfocal distance, focus distance and f-number for a wanted depth of field, circle of
confusion from viewing conditions, depth of focus (geometric and diffraction)."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator

from ._helpers import SENSOR_TABLE, length_text, resolve_sensor
from ._refs import CIE_V, ISO8596, RAY_DOF, SMITH_DIFF, SMITH_DOF

_F = Input("focal_length", "mm", "lens focal length", gt=0, max=10000)
_N_MIN, _N_MAX = 0.5, 256.0     # f-number envelope of the f-number input, also applied to SOLVED f-numbers
_N = Input("f_number", "1", "f-number (aperture) N", min=_N_MIN, max=_N_MAX)
_COC = Input("circle_of_confusion", "mm", "acceptable circle of confusion on the sensor (see "
             "optics_cameras.circle_of_confusion; 35 mm practice is about 0.03 mm, small sensors far less)",
             gt=0, max=1.0, soft_min=0.0005, soft_max=0.2,
             soft_note="unusual circle of confusion; check that it is in mm on the SENSOR")


def _hyper(f, n, c):
    hp = f * f / (n * c)
    return hp, hp + f


@calculator(
    id="depth_of_field",
    title="Depth of field: near and far limits of acceptable sharpness, hyperfocal distance",
    description="Near limit, far limit (or infinity) and total depth of field for a lens focal length, "
                "f-number, focus distance and circle of confusion, with the hyperfocal distance (thin-lens "
                "formulas, valid from close-up to infinity).",
    inputs=[_F, _N, Input("focus_distance", "m", "focus (subject) distance from the lens", gt=0), _COC],
    outputs=[Output("hyperfocal_distance", "m", "hyperfocal distance H = f^2/(N c) + f"),
             Output("near_limit", "m", "nearest distance that is acceptably sharp"),
             Output("far_limit", "text", "farthest acceptably sharp distance, or 'infinity'"),
             Output("depth_of_field", "text", "total depth of field far - near, or 'infinite'"),
             Output("far_is_infinite", "bool", "true when focused at or beyond the hyperfocal distance"),
             Output("depth_in_front", "m", "sharp zone in front of the subject (s - near)"),
             Output("depth_behind", "text", "sharp zone behind the subject (far - s), or 'infinite'")],
    formula=["H = f^2/(N c) + f", "D_near = s (H - f) / (H + s - 2 f)",
             "D_far = s (H - f) / (H - s) for s < H, else infinity", "DOF = D_far - D_near"],
    assumptions=["thin lens with pupil magnification 1 (symmetric lens)", "distances measured from the lens "
                 "(photographic focus scales measure from the sensor plane; the difference is about 2f)",
                 "geometric optics: diffraction blur is not included (see optics_cameras.diffraction_vs_pixel)",
                 "the circle of confusion defines 'acceptably sharp'"],
    citations=[RAY_DOF, SMITH_DOF],
    confidence="high",
    tags=["depth of field", "dof", "hyperfocal", "near limit", "far limit", "focus", "aperture", "sharpness",
          "circle of confusion", "bokeh", "zone focus"],
    golden=[
        Golden({"focal_length": "50 mm", "f_number": 8, "focus_distance": "5 m", "circle_of_confusion": "0.03 mm"},
               {"hyperfocal_distance": 10.466667, "near_limit": 3.3893709, "far_limit": "9.5274 m",
                "depth_of_field": "6.1381 m", "far_is_infinite": False, "depth_in_front": 1.6106291,
                "depth_behind": "4.5274 m"},
               source="hand: H' = 2500/(8*0.03) = 10416.667 mm, H = 10466.667 mm; near = 5000*10416.667/(10416.667 "
                      "+ 4950) = 3389.3709 mm; far = 5000*10416.667/(10416.667 - 4950) = 9527.439 mm; DOF = 6138.07 "
                      "mm", kind="hand"),
        Golden({"focal_length": "24 mm", "f_number": 11, "focus_distance": "3 m", "circle_of_confusion": "0.03 mm"},
               {"hyperfocal_distance": 1.7694545, "near_limit": 1.1090573, "far_limit": "infinity",
                "far_is_infinite": True, "depth_of_field": "infinite"},
               source="hand: H = 576/0.33 + 24 = 1769.4545 mm < 3000 mm -> far = infinity; near = 3000*1745.4545/"
                      "(1745.4545 + 2976) = 1109.0573 mm", kind="hand"),
        Golden({"focal_length": "50 mm", "f_number": 8, "focus_distance": "40 mm", "circle_of_confusion": "0.03 mm"},
               raises="RangeError", source="focus distance inside the focal length -> refused", kind="hand"),
    ],
)
def depth_of_field(focal_length, f_number, focus_distance, circle_of_confusion):
    f, s = focal_length, focus_distance * 1000.0
    if s <= f:
        raise RangeError(f"the focus distance ({s:g} mm) must exceed the focal length ({f:g} mm)",
                         fix="check the distance unit (m) or use a shorter focal length")
    hp, h = _hyper(f, f_number, circle_of_confusion)
    near = s * hp / (hp + s - f)
    warnings = []
    if s < 10.0 * f:
        warnings.append("close focus (s < 10 f): the result depends on the lens's pupil magnification; treat it "
                        "as an estimate")
    if s >= h:
        return {"hyperfocal_distance": h / 1000.0, "near_limit": near / 1000.0, "far_limit": "infinity",
                "depth_of_field": "infinite", "far_is_infinite": True, "depth_in_front": (s - near) / 1000.0,
                "depth_behind": "infinite", "_warnings": warnings}
    far = s * hp / (h - s)
    return {"hyperfocal_distance": h / 1000.0, "near_limit": near / 1000.0, "far_limit": length_text(far / 1000.0),
            "depth_of_field": length_text((far - near) / 1000.0), "far_is_infinite": False,
            "depth_in_front": (s - near) / 1000.0, "depth_behind": length_text((far - s) / 1000.0),
            "_warnings": warnings}


@calculator(
    id="hyperfocal_distance",
    title="Hyperfocal distance (focus here: sharp from H/2 to infinity)",
    description="Hyperfocal distance H = f^2/(N c) + f: focusing there makes everything from H/2 to infinity "
                "acceptably sharp. Also gives the common approximation f^2/(N c).",
    inputs=[_F, _N, _COC],
    outputs=[Output("hyperfocal_distance", "m", "hyperfocal distance H"),
             Output("near_limit_at_hyperfocal", "m", "near limit when focused at H (= H/2)"),
             Output("hyperfocal_approx", "m", "approximation f^2/(N c)")],
    formula=["H = f^2/(N c) + f", "near limit at s = H: H/2"],
    assumptions=["thin lens, pupil magnification 1", "distances from the lens",
                 "the circle of confusion defines acceptable sharpness"],
    citations=[RAY_DOF],
    confidence="high",
    tags=["hyperfocal", "hyperfocal distance", "landscape focus", "infinity focus", "fixed focus camera",
          "depth of field"],
    golden=[
        Golden({"focal_length": "50 mm", "f_number": 8, "circle_of_confusion": "0.03 mm"},
               {"hyperfocal_distance": 10.466667, "near_limit_at_hyperfocal": 5.2333333,
                "hyperfocal_approx": 10.416667},
               source="hand: 2500/0.24 = 10416.667 mm; + 50 = 10466.667 mm; /2 = 5233.333 mm", kind="hand"),
        Golden({"focal_length": "24 mm", "f_number": 11, "circle_of_confusion": "0.03 mm"},
               {"hyperfocal_distance": 1.7694545, "near_limit_at_hyperfocal": 0.88472727},
               source="hand: 576/0.33 + 24 = 1769.4545 mm; /2 = 884.72727 mm", kind="hand"),
    ],
)
def hyperfocal_distance(focal_length, f_number, circle_of_confusion):
    hp, h = _hyper(focal_length, f_number, circle_of_confusion)
    return {"hyperfocal_distance": h / 1000.0, "near_limit_at_hyperfocal": h / 2000.0,
            "hyperfocal_approx": hp / 1000.0}


@calculator(
    id="focus_for_depth_of_field",
    title="Focus distance and f-number for a wanted sharp zone (near to far)",
    description="Where to focus and which f-number to use so that everything from a near distance to a far "
                "distance (or to infinity, if far is omitted) is acceptably sharp.",
    inputs=[_F, Input("near_limit", "m", "nearest distance that must be sharp", gt=0),
            Input("far_limit", "m", "farthest distance that must be sharp; omit for infinity", optional=True, gt=0),
            _COC],
    outputs=[Output("focus_distance", "m", "focus distance s = 2 D_n D_f / (D_n + D_f) (2 D_n for infinity)"),
             Output("f_number", "1", "required f-number (use this or a larger N); never below f/0.5: when "
                    "any_aperture_works is true it is reported as 0.5"),
             Output("any_aperture_works", "bool", "true when the formula asks for less than f/0.5, i.e. every "
                    "real aperture already gives the wanted sharp zone")],
    formula=["1/D_n + 1/D_f = 2/s  ->  s = 2 D_n D_f / (D_n + D_f)",
             "H - f = 2 (s - f) / (s (1/D_n - 1/D_f));  N = f^2 / (c (H - f))",
             "far = infinity: s = 2 D_n, N = f^2 / (c (2 D_n - f))"],
    assumptions=["same thin-lens depth-of-field model as optics_cameras.depth_of_field (inverted)",
                 "pupil magnification 1", "diffraction not included: very large N softens the whole image",
                 "a required f-number above f/256 is refused (no lens stops down that far); one below f/0.5 is "
                 "reported as 0.5 with any_aperture_works = true (any f-number works)"],
    citations=[RAY_DOF],
    confidence="high",
    constraints=[Constraint("far_limit > near_limit", lambda v: v["far_limit"] is None
                            or v["far_limit"] > v["near_limit"], fix="far_limit must exceed near_limit")],
    tags=["depth of field", "focus distance", "f-number", "aperture for depth of field", "zone focusing",
          "product photography", "sharp from to"],
    golden=[
        Golden({"focal_length": "50 mm", "near_limit": "3389.3709 mm", "far_limit": "9527.4390 mm",
                "circle_of_confusion": "0.03 mm"},
               {"focus_distance": 5.0, "f_number": 8.0}, rel_tol=1e-6,
               source="hand (inverse of the depth_of_field golden): s = 2*3389.3709*9527.439/(12916.810) = 5000 mm; "
                      "H - f = 2*4950/(5000*(1/3389.3709 - 1/9527.439)) = 10416.67 mm; N = 2500/(0.03*10416.67) = 8",
               kind="hand"),
        Golden({"focal_length": "35 mm", "near_limit": "1 m", "far_limit": "3 m", "circle_of_confusion": "0.03 mm"},
               {"focus_distance": 1.5, "f_number": 13.936291},
               source="hand: s = 2*1*3/4 = 1.5 m; H - f = 2*1465/(1500*(0.001 - 0.000333333)) = 2930 mm; N = 1225/"
                      "(0.03*2930) = 13.936291", kind="hand"),
        Golden({"focal_length": "24 mm", "near_limit": "2 m", "circle_of_confusion": "0.03 mm"},
               {"focus_distance": 4.0, "f_number": 4.8289738},
               source="hand (to infinity): s = 2*2000 = 4000 mm; N = 576/(0.03*(4000 - 24)) = 576/119.28 = "
                      "4.8289738", kind="hand"),
        Golden({"focal_length": "50 mm", "near_limit": "1 m", "far_limit": "1.001 m", "circle_of_confusion": "0.03 mm"},
               {"focus_distance": 1.0004998, "f_number": 0.5, "any_aperture_works": True},
               source="hand: s = 2*1000*1001/2001 = 1000.4998 mm; 1/D_n - 1/D_f = 1/1001000; H - f = 2*950.4998*"
                      "1001000/1000.4998 = 1901950 mm; N = 2500/(0.03*1901950) = 0.0438 < f/0.5 -> any aperture "
                      "works, reported as 0.5", kind="hand"),
        Golden({"focal_length": "50 mm", "near_limit": "0.3 m", "circle_of_confusion": "0.01 mm"}, raises="RangeError",
               source="hand: 0.3 m to infinity: N = 2500/(0.01*(600 - 50)) = 454.5 > f/256 -> refused", kind="hand"),
    ],
)
def focus_for_depth_of_field(focal_length, near_limit, far_limit, circle_of_confusion):
    f, dn = focal_length, near_limit * 1000.0
    if dn <= f:
        raise RangeError("the near limit must exceed the focal length", fix="check the units (m)")
    if far_limit is None:
        s, hp = 2.0 * dn, 2.0 * dn - f
    else:
        df = far_limit * 1000.0
        s = 2.0 * dn * df / (dn + df)
        hp = 2.0 * (s - f) / (s * (1.0 / dn - 1.0 / df))
    n = f * f / (circle_of_confusion * hp)
    if n > _N_MAX:
        raise RangeError(f"the wanted sharp zone needs f/{n:.4g}, beyond f/256 (no lens stops down that far)",
                         fix="move near_limit farther away, bring far_limit closer, use a shorter focal_length or "
                             "accept a larger circle_of_confusion; or shoot several focus distances and focus-stack",
                         field="f_number")
    w = []
    any_ok = n < _N_MIN
    if any_ok:
        w.append(f"the formula needs only f/{n:.3g}: every real aperture gives this sharp zone, so use any "
                 "f-number (f_number is reported as 0.5, the widest aperture in range, not as a setting to use)")
        n = _N_MIN
    elif n > 22:
        w.append("f-number above 22: diffraction will soften the image (check optics_cameras.diffraction_vs_pixel)")
    return {"focus_distance": s / 1000.0, "f_number": n, "any_aperture_works": any_ok, "_warnings": w}


@calculator(
    id="circle_of_confusion",
    title="Circle of confusion from sensor size, print/screen size, viewing distance and eyesight",
    description="Largest blur spot on the sensor that still looks sharp to a viewer: the eye's resolution "
                "angle at the viewing distance, scaled down by the enlargement from sensor to print or screen.",
    inputs=[Input("sensor_format", description="sensor format (row of optics_cameras.sensor_formats); omit "
                  "when giving sensor_diagonal", table=SENSOR_TABLE, optional=True),
            Input("sensor_diagonal", "mm", "sensor diagonal; omit when giving sensor_format", optional=True, gt=0,
                  max=300),
            Input("print_diagonal", "mm", "diagonal of the final print or displayed image", gt=0),
            Input("viewing_distance", "mm", "viewing distance of the print or screen", gt=0),
            Input("visual_acuity", "arcmin", "smallest blur angle the viewer resolves", default="1 arcmin",
                  default_note="1 arcmin = decimal visual acuity 1.0 (Landolt-ring gap, ISO 8596:2017); "
                               "lens depth-of-field scales are more lenient", gt=0, max=20)],
    outputs=[Output("circle_of_confusion", "mm", "acceptable circle of confusion on the sensor"),
             Output("enlargement", "1", "print diagonal / sensor diagonal"),
             Output("blur_on_print", "mm", "acceptable blur spot on the print V tan(alpha)")],
    formula=["b = V tan(alpha)", "E = print diagonal / sensor diagonal", "c = b / E"],
    assumptions=["the whole frame is shown (no crop)", "viewer with the stated acuity under good light",
                 "blur is judged on the final image"],
    citations=[RAY_DOF, ISO8596],
    confidence="high",
    constraints=[Constraint.exactly(1, ["sensor_format", "sensor_diagonal"])],
    tags=["circle of confusion", "coc", "acceptable sharpness", "print size", "viewing distance", "depth of field"],
    golden=[
        Golden({"sensor_format": "full_frame_35mm", "print_diagonal": "325.27871 mm",
                "viewing_distance": "250 mm"},
               {"circle_of_confusion": 0.0096730497, "enlargement": 7.5180069, "blur_on_print": 0.072722054},
               source="hand (8 x 10 in print, diagonal sqrt(203.2^2 + 254^2) = 325.27871 mm, at 250 mm, 1 arcmin): "
                      "b = 250 tan(1') = 0.072722054 mm; E = 325.27871/43.266615 = 7.5180069; c = 0.0096730497 mm",
               kind="hand"),
        Golden({"sensor_diagonal": "7.9 mm", "print_diagonal": "300 mm", "viewing_distance": "300 mm",
                "visual_acuity": "3 arcmin"},
               {"circle_of_confusion": 0.0068940523},
               source="hand: b = 300 tan(3') = 0.26179945 mm; E = 300/7.9 = 37.974684; c = 0.0068940523 mm",
               kind="hand"),
    ],
)
def circle_of_confusion(sensor_format, sensor_diagonal, print_diagonal, viewing_distance, visual_acuity):
    if sensor_format is not None:
        w, h = resolve_sensor(sensor_format, None, None)
        sensor_diagonal = math.hypot(w, h)
    b = viewing_distance * math.tan(math.radians(visual_acuity / 60.0))
    e = print_diagonal / sensor_diagonal
    return {"circle_of_confusion": b / e, "enlargement": e, "blur_on_print": b}


@calculator(
    id="depth_of_focus",
    title="Depth of focus at the sensor (geometric and diffraction-limited)",
    description="How far the sensor may sit from best focus: geometric depth of focus 2 N c (1 + m) for a "
                "blur circle c, and the diffraction (Rayleigh quarter-wave) depth of focus 4 lambda N_w^2. "
                "Use it for sensor tilt / flange tolerance and focus-adjustment budgets.",
    inputs=[_N, _COC,
            Input("magnification", "1", "image magnification (0 = object at infinity)", default=0.0,
                  default_note="0 = object at infinity", min=0, max=100),
            Input("wavelength", "nm", "wavelength for the diffraction term", default="555 nm",
                  default_note="555 nm = peak of the CIE photopic V(lambda) curve (CIE 018:2019)", gt=100,
                  max=20000)],
    outputs=[Output("geometric_depth_of_focus", "mm", "total geometric depth of focus 2 N c (1 + m)"),
             Output("diffraction_depth_of_focus", "mm", "total diffraction depth of focus 4 lambda N_w^2"),
             Output("working_f_number", "1", "working f-number N (1 + m)")],
    formula=[("total depth of focus = 2 N c (1 + m)", RAY_DOF),
             ("Rayleigh quarter-wave: +/- lambda/(2 NA^2) = +/- 2 lambda N_w^2 -> total 4 lambda N_w^2",
              SMITH_DIFF), "N_w = N (1 + m)"],
    assumptions=["pupil magnification 1", "image-space NA = 1/(2 N_w)", "aberration-free lens for the "
                 "diffraction term"],
    citations=[RAY_DOF, SMITH_DOF, SMITH_DIFF, CIE_V],
    confidence="high",
    tags=["depth of focus", "focus tolerance", "sensor tilt", "flange tolerance", "back focus", "image side"],
    golden=[
        Golden({"f_number": 8, "circle_of_confusion": "0.03 mm"},
               {"geometric_depth_of_focus": 0.48, "diffraction_depth_of_focus": 0.14208, "working_f_number": 8.0},
               source="hand: 2*8*0.03 = 0.48 mm; 4*0.000555*64 = 0.14208 mm", kind="hand"),
        Golden({"f_number": 2, "circle_of_confusion": "0.005 mm", "magnification": 1},
               {"geometric_depth_of_focus": 0.04, "diffraction_depth_of_focus": 0.03552, "working_f_number": 4.0},
               source="hand (1:1 macro): 2*2*0.005*2 = 0.04 mm; N_w = 4; 4*0.000555*16 = 0.03552 mm", kind="hand"),
    ],
)
def depth_of_focus(f_number, circle_of_confusion, magnification, wavelength):
    nw = f_number * (1.0 + magnification)
    return {"geometric_depth_of_focus": 2.0 * f_number * circle_of_confusion * (1.0 + magnification),
            "diffraction_depth_of_focus": 4.0 * (wavelength * 1e-6) * nw * nw, "working_f_number": nw}
