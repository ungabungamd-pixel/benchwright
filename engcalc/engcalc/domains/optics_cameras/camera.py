"""Camera geometry: field of view, focal length for a wanted view, scene coverage, ground sample distance (GSD),
pinhole intrinsics and (back-)projection, monocular size/distance, stereo depth, motion blur, video data rate,
lens-mount adapters and close-up / extension-tube magnification."""
from __future__ import annotations

import math

from engcalc.core import Constraint, Golden, Input, Output, RangeError, calculator, cite, get_table

from ._helpers import FULL_FRAME_DIAGONAL_MM, SENSOR_CONSTRAINT, resolve_sensor, sensor_inputs
from ._refs import HECHT_THIN, HZ_CAMERA, POYNTON2, RAY_CLOSEUP, RAY_FORMATS, SZ_STEREO, WOLF_SCALE

MOUNTS_BASLER = cite("Basler AG, C-mount lenses (manufacturer product information, retrieved 2026)",
                     "C- and CS-mount differ only in flange focal distance; a 5 mm adapter ring lets a C-mount "
                     "lens work on a CS-mount camera, the reverse cannot reach focus",
                     url="https://www.baslerweb.com/en/lenses/c-mount/")
MOUNTS_OPTO = cite("Opto Engineering, Basics: camera mounts (manufacturer knowledge base, retrieved 2026)",
                   "flange focal distance definitions: C-mount 17.526 mm, CS-mount 12.526 mm",
                   url="https://www.opto-e.com/de/basics/camera-mounts")

_F_RANGE = dict(gt=0, max=10000, range_note="camera lenses: about 0.5 mm (phone / board cameras) to a few metres")


# =====================================================================================================
@calculator(
    id="camera_fov",
    title="Camera field of view (horizontal / vertical / diagonal) from focal length and sensor size",
    description="Angular field of view of a rectilinear lens focused at infinity: FOV = 2 atan(d / 2f) for the "
                "sensor width, height and diagonal, plus the crop factor and the 35 mm-equivalent focal length. "
                "Give a sensor_format (e.g. 'rpi_hq_camera', 'full_frame_35mm', 'type_1_2_3_inch') or the "
                "sensor width and height.",
    inputs=[Input("focal_length", "mm", "lens focal length", **_F_RANGE)] + sensor_inputs(),
    outputs=[Output("horizontal_fov", "deg", "horizontal field of view (across the sensor width)"),
             Output("vertical_fov", "deg", "vertical field of view (across the sensor height)"),
             Output("diagonal_fov", "deg", "diagonal field of view"),
             Output("sensor_diagonal", "mm", "sensor diagonal sqrt(w^2 + h^2)"),
             Output("crop_factor", "1", "43.27 mm (35 mm full-frame diagonal) / sensor diagonal"),
             Output("equivalent_focal_length", "mm", "35 mm-equivalent focal length f x crop factor")],
    formula=["FOV = 2 atan(d / (2 f)) for d = width, height, diagonal",
             "crop = 43.267 mm / diagonal (35 mm frame 36 x 24 mm)", "f_equiv = f * crop"],
    assumptions=["rectilinear (distortion-free) lens; fisheye lenses do NOT follow this",
                 "focused at infinity (at close focus the view narrows; use optics_cameras.scene_coverage)",
                 "the whole sensor area is used (video crops and binning modes reduce it)"],
    citations=[HECHT_THIN, RAY_FORMATS],
    confidence="high",
    constraints=[SENSOR_CONSTRAINT],
    tags=["field of view", "fov", "angle of view", "hfov", "vfov", "focal length", "sensor size", "crop factor",
          "35mm equivalent", "camera lens", "raspberry pi camera", "wide angle"],
    golden=[
        Golden({"focal_length": "3.04 mm", "sensor_format": "rpi_camera_module_2"},
               {"horizontal_fov": 62.2, "vertical_fov": 48.8}, tol={"horizontal_fov": 5e-3, "vertical_fov": 2e-3},
               source="Raspberry Pi camera documentation, Camera Module 2 (3.04 mm lens, 3.68 x 2.76 mm IMX219): "
                      "horizontal FoV 62.2 deg, vertical FoV 48.8 deg", kind="published",
               note="the 0.3 % difference is lens distortion / rounding of the published sensor area"),
        Golden({"focal_length": "3.04 mm", "sensor_width": "3.68 mm", "sensor_height": "2.76 mm"},
               {"horizontal_fov": 62.369949, "vertical_fov": 48.831097, "diagonal_fov": 74.220764,
                "sensor_diagonal": 4.6, "crop_factor": 9.4057859, "equivalent_focal_length": 28.593589},
               source="hand: 2 atan(1.84/3.04) = 62.369949 deg; 2 atan(1.38/3.04) = 48.831097 deg; diag = "
                      "sqrt(3.68^2 + 2.76^2) = 4.6 mm, 2 atan(2.3/3.04) = 74.220764 deg; crop = 43.266615/4.6 = "
                      "9.4057859; f_eq = 3.04*9.4057859 = 28.593589 mm", kind="hand"),
        Golden({"focal_length": "50 mm", "sensor_format": "full_frame_35mm"},
               {"horizontal_fov": 39.597753, "vertical_fov": 26.991467, "diagonal_fov": 46.793003,
                "crop_factor": 1.0},
               source="hand: 2 atan(18/50) = 39.597753 deg; 2 atan(12/50) = 26.991467 deg; 2 atan(21.633308/50) = "
                      "46.793003 deg", kind="hand"),
        Golden({"focal_length": "50 mm"}, raises="InputError", source="no sensor given -> refused", kind="hand"),
    ],
)
def camera_fov(focal_length, sensor_format, sensor_width, sensor_height):
    w, h = resolve_sensor(sensor_format, sensor_width, sensor_height)
    dg = math.hypot(w, h)
    fov = lambda d: math.degrees(2.0 * math.atan(d / (2.0 * focal_length)))  # noqa: E731
    crop = FULL_FRAME_DIAGONAL_MM / dg
    return {"horizontal_fov": fov(w), "vertical_fov": fov(h), "diagonal_fov": fov(dg), "sensor_diagonal": dg,
            "crop_factor": crop, "equivalent_focal_length": focal_length * crop}


# =====================================================================================================
@calculator(
    id="focal_length_for_fov",
    title="Lens focal length needed for a wanted field of view or scene width at a distance",
    description="Focal length that gives a wanted angular field of view (at infinity focus), or that images a "
                "wanted scene size at a given distance onto the sensor dimension (thin-lens, exact at close "
                "range). Give the sensor dimension along the same direction (width for horizontal).",
    inputs=[Input("sensor_size", "mm", "sensor dimension in the direction of interest (e.g. width for a "
                  "horizontal FOV)", gt=0, max=200),
            Input("fov", "deg", "wanted full field of view; omit when giving scene_size and distance",
                  optional=True, gt=0, lt=180),
            Input("scene_size", "m", "wanted scene size at the object distance; omit when giving fov",
                  optional=True, gt=0),
            Input("distance", "m", "object distance from the lens; omit when giving fov", optional=True, gt=0)],
    outputs=[Output("focal_length", "mm", "required focal length"),
             Output("fov", "deg", "field of view along the sensor dimension (at infinity focus)"),
             Output("magnification", "1", "image/object size ratio (0 when the FOV was given: object at "
                    "infinity)")],
    formula=["from FOV: f = d / (2 tan(FOV/2))",
             "from scene: m = d / S, f = D m / (1 + m) (thin lens, object distance D)"],
    assumptions=["rectilinear lens", "thin-lens model with the distance measured from the lens",
                 "pick the nearest SHORTER stock focal length so the scene still fits"],
    citations=[HECHT_THIN],
    confidence="high",
    constraints=[Constraint("give fov, or both scene_size and distance",
                            lambda v: (v["fov"] is not None and v["scene_size"] is None and v["distance"] is None)
                            or (v["fov"] is None and v["scene_size"] is not None and v["distance"] is not None),
                            fix="pass fov alone, or scene_size together with distance")],
    tags=["focal length", "lens selection", "field of view", "choose lens", "scene width", "working distance",
          "lens calculator", "what focal length do i need", "which lens", "see wide", "cover width at distance"],
    golden=[
        Golden({"sensor_size": "36 mm", "fov": "39.597753 deg"}, {"focal_length": 50.0, "magnification": 0.0},
               abs_tol=1e-12, rel_tol=1e-7,
               source="hand: f = 18/tan(19.798876 deg) = 18/0.36 = 50 mm", kind="hand"),
        Golden({"sensor_size": "6.287 mm", "scene_size": "2 m", "distance": "5 m"},
               {"focal_length": 15.668247, "magnification": 0.0031435, "fov": 22.689129},
               source="hand: m = 6.287/2000 = 0.0031435; f = 5000*0.0031435/1.0031435 = 15.668247 mm; FOV = "
                      "2 atan(3.1435/15.668247) = 22.689129 deg", kind="hand"),
        Golden({"sensor_size": "6 mm", "fov": "90 deg", "distance": "2 m"}, raises="InputError",
               source="fov together with distance -> refused (ambiguous)", kind="hand"),
    ],
)
def focal_length_for_fov(sensor_size, fov, scene_size, distance):
    if fov is not None:
        f = sensor_size / (2.0 * math.tan(math.radians(fov) / 2.0))
        return {"focal_length": f, "fov": fov, "magnification": 0.0}
    m = sensor_size / (scene_size * 1000.0)
    f = distance * 1000.0 * m / (1.0 + m)
    return {"focal_length": f, "fov": math.degrees(2.0 * math.atan(sensor_size / (2.0 * f))), "magnification": m}


# =====================================================================================================
@calculator(
    id="scene_coverage",
    title="Scene coverage (field of view in metres) at a working distance",
    description="Width, height and diagonal of the area a camera sees at a given object distance, from the "
                "focal length and sensor size (thin-lens, valid from close-up to far), and the magnification.",
    inputs=[Input("focal_length", "mm", "lens focal length", **_F_RANGE),
            Input("distance", "m", "object (working) distance from the lens", gt=0)] + sensor_inputs(),
    outputs=[Output("scene_width", "m", "covered width at the object"),
             Output("scene_height", "m", "covered height at the object"),
             Output("scene_diagonal", "m", "covered diagonal at the object"),
             Output("magnification", "1", "image size / object size = f/(D - f)"),
             Output("image_distance", "mm", "lens-to-sensor distance when focused at D")],
    formula=["m = f / (D - f)", "scene = sensor / m = sensor (D - f) / f", "s_i = f D / (D - f)"],
    assumptions=["thin lens focused at the object distance", "rectilinear lens", "flat object plane "
                 "perpendicular to the optical axis"],
    citations=[HECHT_THIN],
    confidence="high",
    constraints=[SENSOR_CONSTRAINT],
    tags=["field of view", "scene width", "coverage", "footprint", "working distance", "how much can the camera see",
          "fov at distance", "inspection camera"],
    golden=[
        Golden({"focal_length": "3.04 mm", "distance": "1 m", "sensor_format": "rpi_camera_module_2"},
               {"scene_width": 1.2068463, "scene_height": 0.90513474, "scene_diagonal": 1.5085579,
                "magnification": 0.0030492698, "image_distance": 3.0492698},
               source="hand: w = 3.68*(1000 - 3.04)/3.04 = 1206.8463 mm; h = 2.76*996.96/3.04 = 905.13474 mm; "
                      "diag 4.6*996.96/3.04 = 1508.5579 mm; m = 3.04/996.96 = 0.0030492698", kind="hand"),
        Golden({"focal_length": "50 mm", "distance": "5 m", "sensor_width": "36 mm", "sensor_height": "24 mm"},
               {"scene_width": 3.564, "scene_height": 2.376, "image_distance": 50.505051},
               source="hand: 36*4950/50 = 3564 mm; 24*4950/50 = 2376 mm; s_i = 50*5000/4950 = 50.505051 mm",
               kind="hand"),
        Golden({"focal_length": "50 mm", "distance": "40 mm", "sensor_format": "full_frame_35mm"},
               raises="RangeError", source="object inside the focal length -> no real image, refused", kind="hand"),
    ],
)
def scene_coverage(focal_length, distance, sensor_format, sensor_width, sensor_height):
    w, h = resolve_sensor(sensor_format, sensor_width, sensor_height)
    d_mm = distance * 1000.0
    if d_mm <= focal_length:
        raise RangeError(f"the object distance ({d_mm:g} mm) must exceed the focal length ({focal_length:g} mm) "
                         "for a real image", fix="increase the distance or use a shorter focal length")
    k = (d_mm - focal_length) / focal_length / 1000.0
    return {"scene_width": w * k, "scene_height": h * k, "scene_diagonal": math.hypot(w, h) * k,
            "magnification": focal_length / (d_mm - focal_length),
            "image_distance": focal_length * d_mm / (d_mm - focal_length)}


# =====================================================================================================
@calculator(
    id="ground_sample_distance",
    title="Ground sample distance (GSD, mm per pixel) and image footprint",
    description="Size of one pixel projected onto the object / ground (GSD) and the footprint of the whole "
                "image, for drone mapping, inspection and machine vision. Give the pixel pitch, or the sensor "
                "width (the pitch is then width / horizontal pixels).",
    inputs=[Input("focal_length", "mm", "lens focal length", **_F_RANGE),
            Input("distance", "m", "distance (flying height above ground / working distance)", gt=0),
            Input("image_width_px", "1", "image width in pixels", integer=True, min=1, max=200000),
            Input("image_height_px", "1", "image height in pixels", integer=True, min=1, max=200000),
            Input("pixel_pitch", "um", "pixel pitch; omit when giving sensor_width", optional=True, gt=0, max=100),
            Input("sensor_width", "mm", "sensor width; omit when giving pixel_pitch", optional=True, gt=0,
                  max=200)],
    outputs=[Output("gsd", "mm", "ground sample distance: object size of one pixel"),
             Output("footprint_width", "m", "image footprint width at the object"),
             Output("footprint_height", "m", "image footprint height at the object"),
             Output("pixel_pitch_used", "um", "pixel pitch used")],
    formula=[("photo scale S = f / H (pinhole); GSD = p H / f", WOLF_SCALE),
             ("thin lens focused at D: GSD = p (D - f) / f", HECHT_THIN),
             "footprint = pixels x GSD", "p = sensor_width / image_width_px when the pitch is not given"],
    assumptions=["camera pointing straight at a flat object / nadir over flat ground",
                 "square pixels", "thin lens focused at the distance (differs from p H / f by f/H)",
                 "GSD is the sampling interval, not the resolvable detail (optics blur and motion blur add)"],
    citations=[WOLF_SCALE, HECHT_THIN],
    confidence="high",
    constraints=[Constraint.exactly(1, ["pixel_pitch", "sensor_width"])],
    tags=["gsd", "ground sample distance", "drone", "mapping", "photogrammetry", "pixel footprint", "mm per pixel",
          "resolution at distance", "machine vision", "pixel size on object"],
    golden=[
        Golden({"focal_length": "8.8 mm", "distance": "100 m", "image_width_px": 5472, "image_height_px": 3648,
                "sensor_width": "13.2 mm"},
               {"gsd": 27.409868, "footprint_width": 149.9868, "footprint_height": 99.9912,
                "pixel_pitch_used": 2.4122807},
               source="hand (1-inch drone camera at 100 m): p = 13.2/5472 = 0.0024122807 mm; GSD = 0.0024122807*"
                      "(100000 - 8.8)/8.8 = 27.409868 mm/px; footprint 5472*27.409868 = 149986.8 mm; 3648*"
                      "27.409868 = 99991.2 mm", kind="hand"),
        Golden({"focal_length": "16 mm", "distance": "0.5 m", "image_width_px": 1456, "image_height_px": 1088,
                "pixel_pitch": "3.45 um"},
               {"gsd": 0.1043625, "footprint_width": 0.1519518, "footprint_height": 0.1135464},
               source="hand (machine vision): GSD = 0.00345*(500 - 16)/16 = 0.1043625 mm; 1456*0.1043625 = "
                      "151.9518 mm; 1088*0.1043625 = 113.5464 mm", kind="hand"),
    ],
)
def ground_sample_distance(focal_length, distance, image_width_px, image_height_px, pixel_pitch, sensor_width):
    p_mm = pixel_pitch / 1000.0 if pixel_pitch is not None else sensor_width / image_width_px
    d_mm = distance * 1000.0
    if d_mm <= focal_length:
        raise RangeError("the distance must exceed the focal length", fix="check the distance unit (m)")
    gsd = p_mm * (d_mm - focal_length) / focal_length
    return {"gsd": gsd, "footprint_width": image_width_px * gsd / 1000.0,
            "footprint_height": image_height_px * gsd / 1000.0, "pixel_pitch_used": p_mm * 1000.0}


# =====================================================================================================
@calculator(
    id="camera_intrinsics",
    title="Camera intrinsics: focal length in pixels (fx, fy), principal point, FOV",
    description="Pinhole-camera intrinsic parameters for computer vision (OpenCV-style K matrix): focal length "
                "in pixels from the lens focal length and pixel pitch, OR from a known horizontal field of view, "
                "plus the ideal principal point and the fields of view.",
    inputs=[Input("image_width_px", "1", "image width in pixels", integer=True, min=1, max=200000),
            Input("image_height_px", "1", "image height in pixels", integer=True, min=1, max=200000),
            Input("focal_length", "mm", "lens focal length (with pixel_pitch); omit when giving horizontal_fov",
                  optional=True, gt=0, max=10000),
            Input("pixel_pitch", "um", "pixel pitch of the image as captured (multiply by the binning factor)",
                  optional=True, gt=0, max=100),
            Input("horizontal_fov", "deg", "horizontal field of view; omit when giving focal_length and "
                  "pixel_pitch", optional=True, gt=0, lt=180)],
    outputs=[Output("fx", "1", "focal length in pixels, x (alpha_x = f / p)"),
             Output("fy", "1", "focal length in pixels, y (square pixels: = fx)"),
             Output("cx", "1", "principal point x = width/2 (pixel-corner origin; OpenCV pixel-centre origin "
                    "uses (width - 1)/2)"),
             Output("cy", "1", "principal point y = height/2"),
             Output("horizontal_fov", "deg", "horizontal field of view 2 atan(W/(2 fx))"),
             Output("vertical_fov", "deg", "vertical field of view 2 atan(H/(2 fy))"),
             Output("diagonal_fov", "deg", "diagonal field of view")],
    formula=["fx = fy = f / p (f and p in the same unit)", "from FOV: fx = (W/2) / tan(HFOV/2)",
             "cx = W/2, cy = H/2 (ideal, centred optics)", "FOV = 2 atan(size_px / (2 f_px))"],
    assumptions=["pinhole model without distortion", "square pixels, zero skew",
                 "principal point at the image centre (calibrate real cameras)"],
    citations=[HZ_CAMERA],
    confidence="high",
    constraints=[Constraint("give focal_length and pixel_pitch, or horizontal_fov",
                            lambda v: (v["focal_length"] is not None and v["pixel_pitch"] is not None
                                       and v["horizontal_fov"] is None)
                            or (v["focal_length"] is None and v["pixel_pitch"] is None
                                and v["horizontal_fov"] is not None),
                            fix="pass focal_length + pixel_pitch, OR horizontal_fov alone")],
    tags=["intrinsics", "camera matrix", "focal length in pixels", "fx fy", "principal point", "opencv",
          "calibration", "pinhole camera", "computer vision"],
    golden=[
        Golden({"image_width_px": 3280, "image_height_px": 2464, "focal_length": "3.04 mm",
                "pixel_pitch": "1.12 um"},
               {"fx": 2714.2857, "fy": 2714.2857, "cx": 1640.0, "cy": 1232.0, "horizontal_fov": 62.281627,
                "vertical_fov": 48.826096},
               source="hand (RPi Camera Module 2): fx = 3.04/0.00112 = 2714.2857 px; HFOV = 2 atan(1640/2714.2857) = "
                      "62.281627 deg; VFOV = 2 atan(1232/2714.2857) = 48.826096 deg", kind="hand"),
        Golden({"image_width_px": 1920, "image_height_px": 1080, "horizontal_fov": "90 deg"},
               {"fx": 960.0, "cx": 960.0, "cy": 540.0, "vertical_fov": 58.715507, "diagonal_fov": 97.850780},
               source="hand: fx = 960/tan(45 deg) = 960 px; VFOV = 2 atan(540/960) = 58.715507 deg; DFOV = 2 atan("
                      "1101.4535/960) = 97.850780 deg", kind="hand"),
    ],
)
def camera_intrinsics(image_width_px, image_height_px, focal_length, pixel_pitch, horizontal_fov):
    if horizontal_fov is not None:
        fx = (image_width_px / 2.0) / math.tan(math.radians(horizontal_fov) / 2.0)
    else:
        fx = focal_length / (pixel_pitch / 1000.0)
    fov = lambda n: math.degrees(2.0 * math.atan(n / (2.0 * fx)))  # noqa: E731
    return {"fx": fx, "fy": fx, "cx": image_width_px / 2.0, "cy": image_height_px / 2.0,
            "horizontal_fov": fov(image_width_px), "vertical_fov": fov(image_height_px),
            "diagonal_fov": fov(math.hypot(image_width_px, image_height_px))}


# =====================================================================================================
_K_INPUTS = [Input("fx", "1", "focal length in pixels, x", gt=0, max=1e7),
             Input("fy", "1", "focal length in pixels, y", gt=0, max=1e7),
             Input("cx", "1", "principal point x in pixels", min=-1e6, max=1e6),
             Input("cy", "1", "principal point y in pixels", min=-1e6, max=1e6)]


@calculator(
    id="pinhole_projection",
    title="Project a 3-D point (camera frame) to pixel coordinates (pinhole model)",
    description="Pixel coordinates u, v of a 3-D point given in the camera frame (x right, y down, z forward "
                "along the optical axis) through the pinhole intrinsics fx, fy, cx, cy.",
    inputs=[Input("x", "m", "point x (right of the optical axis)", min=-1e6, max=1e6),
            Input("y", "m", "point y (below the optical axis)", min=-1e6, max=1e6),
            Input("z", "m", "point depth along the optical axis (in front of the camera)", gt=0, max=1e6)]
    + _K_INPUTS,
    outputs=[Output("u", "1", "pixel column"), Output("v", "1", "pixel row"),
             Output("x_normalized", "1", "normalised image coordinate x/z"),
             Output("y_normalized", "1", "normalised image coordinate y/z")],
    formula=["u = fx x / z + cx", "v = fy y / z + cy"],
    assumptions=["pinhole camera, no lens distortion", "point in the camera coordinate frame (OpenCV axes)"],
    citations=[HZ_CAMERA],
    confidence="high",
    tags=["projection", "pinhole", "3d to 2d", "pixel coordinates", "camera model", "reprojection"],
    golden=[
        Golden({"x": "0.5 m", "y": "-0.25 m", "z": "2 m", "fx": 1000, "fy": 1000, "cx": 640, "cy": 360},
               {"u": 890.0, "v": 235.0, "x_normalized": 0.25, "y_normalized": -0.125},
               source="hand: u = 1000*0.5/2 + 640 = 890; v = 1000*(-0.25)/2 + 360 = 235", kind="hand"),
        Golden({"x": "0 m", "y": "0 m", "z": "5 m", "fx": 800, "fy": 810, "cx": 320.5, "cy": 240.5},
               {"u": 320.5, "v": 240.5},
               source="hand: a point on the optical axis projects to the principal point (u, v) = (cx, cy)",
               kind="hand"),
    ],
)
def pinhole_projection(x, y, z, fx, fy, cx, cy):
    return {"u": fx * x / z + cx, "v": fy * y / z + cy, "x_normalized": x / z, "y_normalized": y / z}


@calculator(
    id="pinhole_back_projection",
    title="Pixel + depth to 3-D point in the camera frame (pinhole back-projection)",
    description="3-D coordinates (camera frame: x right, y down, z forward) of the point seen at pixel (u, v) "
                "at a known depth z (from a depth camera, stereo or a known plane), and its range.",
    inputs=[Input("u", "1", "pixel column", min=-1e6, max=1e6), Input("v", "1", "pixel row", min=-1e6, max=1e6),
            Input("z", "m", "depth along the optical axis", gt=0, max=1e6)] + _K_INPUTS,
    outputs=[Output("x", "m", "point x"), Output("y", "m", "point y"), Output("z", "m", "point z (as given)"),
             Output("range", "m", "Euclidean distance from the camera centre")],
    formula=["x = (u - cx) z / fx", "y = (v - cy) z / fy", "range = sqrt(x^2 + y^2 + z^2)"],
    assumptions=["pinhole camera, no lens distortion (undistort pixels first)", "z is depth, not range"],
    citations=[HZ_CAMERA],
    confidence="high",
    tags=["back projection", "unproject", "depth to point", "pixel to 3d", "point cloud", "depth camera"],
    golden=[
        Golden({"u": 890, "v": 235, "z": "2 m", "fx": 1000, "fy": 1000, "cx": 640, "cy": 360},
               {"x": 0.5, "y": -0.25, "range": 2.0766560},
               source="hand: x = 250*2/1000 = 0.5 m; y = -125*2/1000 = -0.25 m; range = sqrt(0.25 + 0.0625 + 4) = "
                      "2.0766560 m", kind="hand"),
        Golden({"u": 100, "v": 100, "z": "1 m", "fx": 500, "fy": 500, "cx": 100, "cy": 50},
               {"x": 0.0, "y": 0.1, "range": 1.0049876}, abs_tol=1e-12,
               source="hand: x = 0; y = 50/500 = 0.1 m; range = sqrt(1.01) = 1.0049876 m", kind="hand"),
    ],
)
def pinhole_back_projection(u, v, z, fx, fy, cx, cy):
    x = (u - cx) * z / fx
    y = (v - cy) * z / fy
    return {"x": x, "y": y, "z": z, "range": math.sqrt(x * x + y * y + z * z)}


# =====================================================================================================
@calculator(
    id="monocular_size_distance",
    title="Distance from a known object size in pixels, or size from distance (single camera)",
    description="Monocular ranging: distance of an object of known size from its measured extent in pixels, OR "
                "the real size of an object at a known distance (thin-lens).",
    inputs=[Input("focal_length", "mm", "lens focal length", **_F_RANGE),
            Input("pixel_pitch", "um", "pixel pitch (of the image as analysed)", gt=0, max=100),
            Input("size_pixels", "1", "measured object extent in the image, pixels", gt=0, max=1e6),
            Input("object_size", "m", "real object size (to get the distance); omit to compute it", optional=True,
                  gt=0),
            Input("distance", "m", "object distance (to get the size); omit to compute it", optional=True, gt=0)],
    outputs=[Output("object_size", "m", "object size"), Output("distance", "m", "object distance from the lens"),
             Output("magnification", "1", "image size / object size")],
    formula=["image size s' = n p", "m = s' / S", "D = f (1 + 1/m) = f (1 + S/(n p))", "S = n p (D - f) / f"],
    assumptions=["object roughly perpendicular to the optical axis and near the image centre",
                 "thin lens focused at the object", "the pixel extent is measured on an undistorted image"],
    citations=[HECHT_THIN, HZ_CAMERA],
    confidence="high",
    constraints=[Constraint.exactly(1, ["object_size", "distance"])],
    tags=["monocular", "distance estimation", "range from size", "object size", "pixel measurement",
          "how far is it", "size from pixels"],
    golden=[
        Golden({"focal_length": "4 mm", "pixel_pitch": "2 um", "size_pixels": 100, "object_size": "1.7 m"},
               {"distance": 34.004, "magnification": 0.00011764706},
               source="hand: s' = 100*0.002 = 0.2 mm; m = 0.2/1700 = 1.1764706e-4; D = 4 (1 + 8500) = 34004 mm",
               kind="hand"),
        Golden({"focal_length": "8 mm", "pixel_pitch": "3 um", "size_pixels": 50, "distance": "10 m"},
               {"object_size": 0.18735},
               source="hand: S = 50*0.003*(10000 - 8)/8 = 0.15*1249 = 187.35 mm", kind="hand"),
    ],
)
def monocular_size_distance(focal_length, pixel_pitch, size_pixels, object_size, distance):
    s_img = size_pixels * pixel_pitch / 1000.0           # mm
    if distance is None:
        m = s_img / (object_size * 1000.0)
        distance_mm = focal_length * (1.0 + 1.0 / m)
        return {"object_size": object_size, "distance": distance_mm / 1000.0, "magnification": m}
    d_mm = distance * 1000.0
    if d_mm <= focal_length:
        raise RangeError("the distance must exceed the focal length", fix="check the distance unit (m)")
    size_mm = s_img * (d_mm - focal_length) / focal_length
    return {"object_size": size_mm / 1000.0, "distance": distance, "magnification": s_img / size_mm}


# =====================================================================================================
@calculator(
    id="stereo_depth",
    title="Stereo camera depth from disparity, and depth resolution",
    description="Depth of a point from the disparity of a rectified stereo pair, Z = f B / d, and the depth "
                "step caused by one disparity step (depth resolution grows with Z^2).",
    inputs=[Input("focal_length_px", "1", "focal length in pixels (see optics_cameras.camera_intrinsics)", gt=0,
                  max=1e6),
            Input("baseline", "mm", "distance between the two camera centres", gt=0),
            Input("disparity", "1", "disparity in pixels", gt=0, max=1e5),
            Input("disparity_step", "1", "disparity resolution in pixels", default=1.0,
                  default_note="1 px = integer-disparity matching", gt=0, max=10)],
    outputs=[Output("depth", "m", "depth Z along the optical axis"),
             Output("depth_resolution", "mm", "depth change for one disparity step, Z^2 dd / (f B)")],
    formula=[("Z = f B / d", SZ_STEREO), "dZ = Z^2 dd / (f B) (first-order, from dZ/dd = -f B/d^2)"],
    assumptions=["rectified, calibrated stereo pair with parallel optical axes", "disparity in the same pixel "
                 "units as the focal length", "first-order error estimate (valid for dd << d)"],
    citations=[SZ_STEREO],
    confidence="high",
    tags=["stereo", "disparity", "depth", "stereo camera", "baseline", "depth resolution", "3d vision",
          "depth accuracy"],
    golden=[
        Golden({"focal_length_px": 700, "baseline": "120 mm", "disparity": 42},
               {"depth": 2.0, "depth_resolution": 47.619048},
               source="hand: Z = 700*120/42 = 2000 mm; dZ = 2000^2*1/(700*120) = 47.619048 mm", kind="hand"),
        Golden({"focal_length_px": 1000, "baseline": "60 mm", "disparity": 10, "disparity_step": 0.25},
               {"depth": 6.0, "depth_resolution": 150.0},
               source="hand: Z = 1000*60/10 = 6000 mm; dZ = 6000^2*0.25/(1000*60) = 150 mm", kind="hand"),
    ],
)
def stereo_depth(focal_length_px, baseline, disparity, disparity_step):
    z_mm = focal_length_px * baseline / disparity
    return {"depth": z_mm / 1000.0, "depth_resolution": z_mm * z_mm * disparity_step / (focal_length_px * baseline)}


# =====================================================================================================
@calculator(
    id="motion_blur",
    title="Motion blur in pixels from object speed and exposure time",
    description="Image blur of an object moving across the field of view during the exposure, in pixels, and "
                "the longest exposure that keeps the blur under one pixel.",
    inputs=[Input("speed", "m/s", "object (or camera) speed perpendicular to the line of sight", min=0),
            Input("exposure_time", "s", "exposure (shutter) time", gt=0, max=3600),
            Input("focal_length", "mm", "lens focal length", **_F_RANGE),
            Input("pixel_pitch", "um", "pixel pitch", gt=0, max=100),
            Input("distance", "m", "object distance", gt=0)],
    outputs=[Output("blur_pixels", "1", "blur length in pixels"),
             Output("blur_at_object", "mm", "distance moved during the exposure"),
             Output("gsd", "mm", "object size of one pixel at that distance"),
             Output("max_exposure_one_pixel", "s", "exposure time giving 1 pixel of blur (capped at 3600 s, the "
                    "exposure_time input limit, when the motion is slower than that)")],
    formula=["blur_object = v t", ("GSD = p (D - f) / f", HECHT_THIN), "blur_px = v t / GSD",
             "t_max(1 px) = GSD / v"],
    assumptions=["constant speed perpendicular to the optical axis", "global shutter (rolling shutter adds skew)",
                 "thin lens focused at the object"],
    citations=[HECHT_THIN, WOLF_SCALE],
    confidence="high",
    tags=["motion blur", "shutter speed", "exposure time", "blur pixels", "moving object", "conveyor", "fast motion",
          "freeze motion"],
    golden=[
        Golden({"speed": "1 m/s", "exposure_time": "1 ms", "focal_length": "4 mm", "pixel_pitch": "2 um",
                "distance": "2 m"},
               {"blur_pixels": 1.002004, "blur_at_object": 1.0, "gsd": 0.998, "max_exposure_one_pixel": 0.000998},
               source="hand: GSD = 0.002*1996/4 = 0.998 mm; blur = 1 mm -> 1/0.998 = 1.002004 px; t_max = 0.998 mm/"
                      "(1000 mm/s) = 0.998 ms", kind="hand"),
        Golden({"speed": "20 m/s", "exposure_time": "2 ms", "focal_length": "8 mm", "pixel_pitch": "3 um",
                "distance": "30 m"},
               {"blur_pixels": 3.5565040, "gsd": 11.247},
               source="hand: GSD = 0.003*29992/8 = 11.247 mm; blur = 40 mm -> 40/11.247 = 3.5565040 px",
               kind="hand"),
        Golden({"speed": "0.0001 mm/s", "exposure_time": "1 s", "focal_length": "4 mm", "pixel_pitch": "2 um",
                "distance": "2 m"},
               {"blur_pixels": 0.00010020040, "gsd": 0.998, "max_exposure_one_pixel": 3600.0},
               source="hand (very slow motion): GSD = 0.998 mm; blur = 0.0001 mm -> 1.002004e-4 px; t_max = 0.998/"
                      "0.0001 = 9980 s > 3600 s -> reported as the 3600 s cap", kind="hand"),
    ],
)
def motion_blur(speed, exposure_time, focal_length, pixel_pitch, distance):
    d_mm = distance * 1000.0
    if d_mm <= focal_length:
        raise RangeError("the distance must exceed the focal length", fix="check the distance unit (m)")
    gsd = pixel_pitch / 1000.0 * (d_mm - focal_length) / focal_length
    blur = speed * 1000.0 * exposure_time
    t_max = gsd / (speed * 1000.0) if speed > 0 else math.inf
    w = [] if speed > 0 else ["speed is 0: no motion blur (max exposure reported as 3600 s cap)"]
    if speed > 0 and t_max > 3600.0:
        w.append(f"blur stays under 1 pixel for {t_max:.4g} s, longer than the 3600 s exposure limit: any exposure "
                 "up to 3600 s works (max exposure reported as 3600 s cap)")
    t_max = min(t_max, 3600.0)
    return {"blur_pixels": blur / gsd, "blur_at_object": blur, "gsd": gsd, "max_exposure_one_pixel": t_max,
            "_warnings": w}


# =====================================================================================================
_SAMPLES = {"mono": 1.0, "raw_bayer": 1.0, "yuv420": 1.5, "yuv422": 2.0, "rgb_or_yuv444": 3.0}


@calculator(
    id="video_data_rate",
    title="Uncompressed / compressed video data rate and storage per hour",
    description="Bit rate of a video stream from resolution, frame rate, bit depth and sampling (mono, RAW "
                "Bayer, YUV 4:2:0, 4:2:2, RGB/4:4:4), optionally divided by a compression ratio, and the storage "
                "needed per hour. Useful for MIPI CSI / USB / Ethernet bandwidth checks.",
    inputs=[Input("width_px", "1", "frame width in pixels", integer=True, min=1, max=100000),
            Input("height_px", "1", "frame height in pixels", integer=True, min=1, max=100000),
            Input("frame_rate", "Hz", "frames per second (give it in Hz, e.g. '30 Hz')", gt=0, max=100000),
            Input("bit_depth", "1", "bits per sample (8, 10, 12, ...)", integer=True, min=1, max=32),
            Input("sampling", description="pixel sampling format",
                  choices={"mono": "1 sample per pixel", "raw_bayer": "1 sample per pixel (colour filter array)",
                           "yuv420": "1.5 samples per pixel (4:2:0)", "yuv422": "2 samples per pixel (4:2:2)",
                           "rgb_or_yuv444": "3 samples per pixel (RGB or 4:4:4)"}),
            Input("compression_ratio", "1", "compression ratio (1 = uncompressed)", default=1.0,
                  default_note="1 = uncompressed", min=1, max=10000)],
    outputs=[Output("data_rate", "bit/s", "stream data rate"),
             Output("data_rate_bytes", "B/s", "stream data rate in bytes per second"),
             Output("storage_per_hour", "GB", "storage for one hour (decimal GB)"),
             Output("pixel_rate", "Hz", "pixels per second (pixel clock lower bound, no blanking)")],
    formula=["samples/pixel: mono = raw = 1, 4:2:0 = 1.5, 4:2:2 = 2, 4:4:4 = 3",
             "rate = W H fps bits samples / compression", "storage/h = rate * 3600 s / 8 bits per byte"],
    assumptions=["active pixels only (no blanking, headers or packet overhead)", "constant frame rate",
                 "compression ratio is an average (real codecs vary with content)"],
    citations=[POYNTON2],
    confidence="high",
    tags=["video bandwidth", "data rate", "bitrate", "mipi", "usb camera", "storage", "frame rate", "raw10",
          "yuv420", "throughput", "1080p", "4k", "720p", "fps", "bandwidth", "video", "gigabytes per hour"],
    golden=[
        Golden({"width_px": 1920, "height_px": 1080, "frame_rate": "30 Hz", "bit_depth": 8, "sampling": "yuv420"},
               {"data_rate": 746496000.0, "storage_per_hour": 335.9232, "pixel_rate": 62208000.0},
               source="hand: 1920*1080*1.5*8*30 = 746496000 bit/s; *3600/8 = 335923200000 B = 335.9232 GB; "
                      "1920*1080*30 = 62208000 px/s", kind="hand"),
        Golden({"width_px": 4056, "height_px": 3040, "frame_rate": "10 Hz", "bit_depth": 10, "sampling": "raw_bayer"},
               {"data_rate": 1233024000.0, "data_rate_bytes": 154128000.0},
               source="hand (HQ camera RAW10): 4056*3040*10*10 = 1233024000 bit/s = 154128000 B/s", kind="hand"),
        Golden({"width_px": 1920, "height_px": 1080, "frame_rate": "30 fps", "bit_depth": 8, "sampling": "yuv420"},
               raises="DimensionError", source="'30 fps' parses as feet per second, not a frame rate -> refused; "
                                               "pass '30 Hz'", kind="hand"),
    ],
)
def video_data_rate(width_px, height_px, frame_rate, bit_depth, sampling, compression_ratio):
    px = width_px * height_px * frame_rate
    rate = px * bit_depth * _SAMPLES[sampling] / compression_ratio
    return {"data_rate": rate, "data_rate_bytes": rate / 8.0, "storage_per_hour": rate * 3600.0 / 8.0 / 1e9,
            "pixel_rate": px}


# =====================================================================================================
@calculator(
    id="lens_mount_adapter",
    title="Lens mount adapter length (e.g. C-mount lens on CS-mount camera)",
    description="Length of the adapter / spacer needed to put a lens of one mount on a camera body of another "
                "while keeping infinity focus: the difference of their flange focal distances. A negative value "
                "means the adaptation is impossible without corrective optics.",
    inputs=[Input("lens_mount", description="mount of the lens (row of optics_cameras.lens_mounts)",
                  table="optics_cameras.lens_mounts"),
            Input("camera_mount", description="mount of the camera body (row of optics_cameras.lens_mounts)",
                  table="optics_cameras.lens_mounts")],
    outputs=[Output("adapter_length", "mm", "required adapter length (lens FFD - body FFD)"),
             Output("adaptable", "bool", "true if the adapter length is >= 0 (infinity focus possible)"),
             Output("lens_flange_distance", "mm", "flange focal distance of the lens mount"),
             Output("camera_flange_distance", "mm", "flange focal distance of the camera mount")],
    formula=["L_adapter = FFD_lens - FFD_body", "adaptable if L_adapter >= 0"],
    assumptions=["nominal flange distances (tolerances of a few hundredths of a mm matter for fast lenses)",
                 "mechanical fit (bayonet / thread diameter, protruding rear elements) not checked"],
    citations=[MOUNTS_OPTO, MOUNTS_BASLER],
    confidence="medium",
    tags=["lens mount", "adapter", "c mount", "cs mount", "flange focal distance", "spacer ring", "back focus",
          "lens adapter"],
    golden=[
        Golden({"lens_mount": "c_mount", "camera_mount": "cs_mount"},
               {"adapter_length": 5.0, "adaptable": True, "lens_flange_distance": 17.526},
               source="Basler C-mount lens information: a C-mount lens on a CS-mount camera needs a 5 mm adapter "
                      "ring (17.526 - 12.526 = 5.000 mm, Opto Engineering)", kind="published"),
        Golden({"lens_mount": "nikon_f", "camera_mount": "sony_e"}, {"adapter_length": 28.5, "adaptable": True},
               source="hand: 46.5 - 18.0 = 28.5 mm", kind="hand"),
        Golden({"lens_mount": "cs_mount", "camera_mount": "c_mount"}, {"adapter_length": -5.0, "adaptable": False},
               source="hand: 12.526 - 17.526 = -5 mm -> a CS lens cannot focus to infinity on a C body",
               kind="hand"),
    ],
)
def lens_mount_adapter(lens_mount, camera_mount):
    t = get_table("optics_cameras.lens_mounts")
    fl = t.value("flange_focal_distance", {"mount": lens_mount})
    fb = t.value("flange_focal_distance", {"mount": camera_mount})
    length = fl - fb
    w = [] if length >= 0 else ["the lens needs to sit closer to the sensor than the body allows: no infinity "
                                "focus without an optical adapter (close focus only)"]
    return {"adapter_length": length, "adaptable": length >= 0, "lens_flange_distance": fl,
            "camera_flange_distance": fb, "_warnings": w}


# =====================================================================================================
@calculator(
    id="close_up_magnification",
    title="Extension tube / bellows macro: magnification, working distance, effective f-number",
    description="Magnification gained by moving a lens away from the sensor by an extension (tube, bellows, "
                "helicoid), the object distance, the effective (working) f-number and the exposure loss in stops.",
    inputs=[Input("focal_length", "mm", "lens focal length", **_F_RANGE),
            Input("extension", "mm", "extra lens-to-sensor distance beyond infinity focus", gt=0, max=10000),
            Input("f_number", "1", "marked f-number of the lens", min=0.5, max=256),
            Input("pupil_magnification", "1", "exit / entrance pupil diameter ratio of the lens", default=1.0,
                  default_note="1 = symmetric lens (telephoto lenses < 1, retrofocus > 1)", gt=0.05, max=20)],
    outputs=[Output("magnification", "1", "image/object magnification m = extension / f"),
             Output("object_distance", "mm", "object distance from the front principal plane f (1 + 1/m)"),
             Output("image_distance", "mm", "lens (rear principal plane) to sensor f + extension"),
             Output("working_f_number", "1", "effective f-number N (1 + m/P)"),
             Output("exposure_loss_stops", "1", "light loss 2 log2(1 + m/P) stops"),
             Output("bellows_factor", "1", "exposure factor (1 + m/P)^2")],
    formula=["m = e / f", "s_o = f (1 + 1/m)", "s_i = f + e", "N_w = N (1 + m/P)",
             "loss = 2 log2(1 + m/P) stops", "bellows factor = (1 + m/P)^2"],
    assumptions=["thin lens (principal planes) model", "lens focused at infinity before adding the extension",
                 "pupil magnification P as given (1 = symmetric)"],
    citations=[RAY_CLOSEUP, HECHT_THIN],
    confidence="high",
    tags=["macro", "extension tube", "bellows", "close up", "magnification", "effective aperture",
          "working f-number", "bellows factor", "microscope camera"],
    golden=[
        Golden({"focal_length": "50 mm", "extension": "25 mm", "f_number": 2.8},
               {"magnification": 0.5, "object_distance": 150.0, "image_distance": 75.0, "working_f_number": 4.2,
                "exposure_loss_stops": 1.1699250, "bellows_factor": 2.25},
               source="hand: m = 25/50 = 0.5; s_o = 50*(1 + 2) = 150 mm; N_w = 2.8*1.5 = 4.2; loss = 2 log2(1.5) = "
                      "1.1699250 stops", kind="hand"),
        Golden({"focal_length": "100 mm", "extension": "100 mm", "f_number": 4},
               {"magnification": 1.0, "object_distance": 200.0, "working_f_number": 8.0,
                "exposure_loss_stops": 2.0},
               source="hand (1:1 macro): m = 1; s_o = 200 mm; N_w = 4*2 = 8; 2 log2(2) = 2 stops", kind="hand"),
        Golden({"focal_length": "50 mm", "extension": "25 mm", "f_number": 2.8, "pupil_magnification": 0.7},
               {"working_f_number": 4.8, "exposure_loss_stops": 1.5552152},
               source="hand: 1 + 0.5/0.7 = 1.7142857; N_w = 2.8*1.7142857 = 4.8; 2 log2(1.7142857) = 1.5552152",
               kind="hand"),
    ],
)
def close_up_magnification(focal_length, extension, f_number, pupil_magnification):
    m = extension / focal_length
    k = 1.0 + m / pupil_magnification
    return {"magnification": m, "object_distance": focal_length * (1.0 + 1.0 / m),
            "image_distance": focal_length + extension, "working_f_number": f_number * k,
            "exposure_loss_stops": 2.0 * math.log2(k), "bellows_factor": k * k}

