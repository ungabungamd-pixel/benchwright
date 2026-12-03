"""Read stated specs from a listing's fields, by rule, keeping the field and the words each value came from.

Nothing is inferred: a value is read only when the listing states it with its unit or its word. A listing that names
several values for one spec (variants, "1750KV 1950KV 2100KV") gives a list; the picker then passes it when one
variant passes and tells the buyer which option to choose.

Field precedence: a structured field named for the spec ("Item Weight", "Amperage") first, then the title, then the
rest of the page (bullets, description). The first field that states a spec is the one used.
"""
from __future__ import annotations

import re

from .model import Listing, Value, product_name

N = r"(\d+(?:\.\d+)?)"
P = r"(?:\s*\([^)\n]{0,30}\))?"          # an optional bracketed note after a label
# cylindrical cell sizes (diameter and length in mm), never a capacity: "6S 18650 pack", "21700 cells"
CELL_SIZES = {"10440", "14500", "16340", "18350", "18500", "18650", "21700", "26650", "32650"}

# spec key -> unit, then (regex, scale) pairs; group 1 is the number. Units are converted to the key's unit.
SPECS: dict[str, tuple[str, list]] = {
    "kv": ("rpm/V", [(N + r"\s*kv\b", 1)]),
    "current_cont_a": ("A", [(r"(?:continuous|cont\.?|constant)\s*(?:current)?\s*[:=]?\s*" + N + r"\s*a\b", 1),
                             (N + r"\s*a\s*(?:continuous|cont\b)", 1)]),
    "current_burst_a": ("A", [(r"(?:burst|peak|instantaneous)\s*(?:current)?\s*[:=]?\s*" + N + r"\s*a\b", 1),
                              (N + r"\s*a\s*(?:burst|peak)", 1)]),
    "current_a": ("A", [(r"(?:max(?:imum)?\.?\s*(?:continuous\s*)?current|amperage|rated current)" + P + r"\s*[:=\s]\s*" + N
                         + r"\s*(?:a\b|amps?\b)", 1),
                        (r"(?<![\d.x])" + N + r"\s*a\s*(?:per|/)\s*(?:coil|phase|channel|bridge|motor)\b", 1),
                        (r"(?<![\d.x])" + N + r"\s*a\b(?!h)", 1, "title")]),
    "power_w": ("W", [(r"(?:max(?:imum)?\.?\s*(?:power|watt)|wattage|rated power)\s*[:=\s]\s*" + N
                       + r"\s*(?:w\b|watts?\b)", 1),
                      (N + r"\s*(?:w\b|watts?\b)", 1, "title")]),
    "voltage_v": ("V", [(N + r"\s*(?:v\b|vdc\b|volts?\b)", 1)]),
    "capacity_mah": ("mAh", [(N + r"\s*mah\b", 1), (N + r"\s*ah\b", 1000)]),
    "c_rating": ("1", [(r"(?<![\d.])" + N + r"\s*c\b(?![a-z])", 1)]),
    "mass_g": ("g", [(r"(?:weight|item weight|mass|net weight)" + P + r"\s*[:=\s]\s*" + N + r"\s*(?:g\b|grams?)", 1),
                     # "Frame Weight (Only):** 567g", "Weight: ~166g"
                     (r"\bweight" + P + r"\s*\**\s*:\s*\**\s*~?\s*" + N + r"\s*(?:g\b|grams?)", 1),
                     (r"\bweight" + P + r"\s*\**\s*:\s*\**\s*~?\s*" + N + r"\s*±\s*\d+(?:\.\d+)?\s*(?:g\b|grams?)", 1),
                     (r"(?:weight|item weight|mass|net weight)" + P + r"\s*[:=\s]\s*" + N + r"\s*(?:oz|ounces?)\b", 28.349523),
                     (r"(?:weight|item weight|mass)" + P + r"\s*[:=\s]\s*" + N + r"\s*(?:kg|kilograms?)\b", 1000),
                     (r"(?:weight|item weight|mass)" + P + r"\s*[:=\s]\s*" + N + r"\s*(?:lb|lbs|pounds?)\b", 453.59237)]),
    "resistance_ohm": ("ohm", [(r"(?:internal\s*|interphase\s*|phase\s*|winding\s*)?resistance" + P + r"\s*[:=\s]\s*"
                                + N + r"\s*(?:m\s*[\u03a9\u2126]|mohms?|m-ohms?|m ohms?|milliohms?|mo\b)", 0.001),
                               (r"(?:internal\s*|interphase\s*|phase\s*|winding\s*)?resistance" + P + r"\s*[:=\s]\s*"
                                + N + r"\s*(?:[\u03a9\u2126]|ohms?)\b", 1),
                               (r"\brm\s*[:=]?\s*" + N + r"\s*(?:m\s*[\u03a9\u2126]|mohms?|milliohms?)", 0.001),
                               (r"\brm\s*[:=]?\s*" + N + r"\s*(?:[\u03a9\u2126]|ohms?)", 1)]),
    "no_load_current_a": ("A", [(r"(?:idle|no[- ]?load)\s*current" + P + r"\s*[:=\s]\s*" + N
                                 + r"\s*a\b", 1),
                                (r"\bi0\s*[:=]?\s*" + N + r"\s*a\b", 1)]),
    "cells_max": ("1", [(r"\b\d\s*[-~to]+\s*(\d)\s*s\b", 1), (r"(?<![\d.])(\d)\s*s\b(?:\s*lipo|\s*battery|\b)", 1)]),
    "cells_min": ("1", [(r"\b(\d)\s*[-~to]+\s*\d\s*s\b", 1), (r"(?<![\d.\-~])(\d)\s*s\b(?:\s*lipo|\s*battery|\b)", 1)]),
    "mount_mm": ("mm", [(r"(\d\d(?:\.\d)?)\s*(?:x|\*)\s*\1\s*mm", 1), (r"(\d\d(?:\.\d)?)\s*mm\s*(?:x|\*)\s*\1\b", 1),
                        (r"\b(\d\d(?:\.\d)?)\s*(?:x|\*)\s*\1\b", 1)]),
    "uarts": ("1", [(r"(\d+)\s*(?:x\s*)?uarts?\b", 1), (r"uarts?\s*(?:x|:)\s*(\d+)", 1)]),
    "diameter_in": ("in", [(r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*(?:x|\*)\s*\d(?:\.\d+)?(?=[^\n]{0,60}(?:prop|propeller|"
                            r"blade))", 1),
                           (r"(?<![\d.])(\d{2})\d{2}\b(?=[^\n]{0,40}(?:prop|propeller))", 1, "title"),
                           (r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*(?:inch|in\b|\")\s*(?:prop|propeller)", 1)]),
    "pitch_in": ("in", [(r"(?<![\d.])\d{1,2}(?:\.\d)?\s*(?:x|\*)\s*(\d(?:\.\d+)?)(?=[^\n]{0,60}(?:prop|propeller|"
                         r"blade))", 1),
                        (r"(?<![\d.])\d{2}(\d)(\d)\b(?=[^\n]{0,40}(?:prop|propeller))", "ddpp", "title")]),
    "blades": ("1", [(r"(?<![\d.])\d{1,2}(?:\.\d)?\s*(?:x|\*)\s*\d(?:\.\d+)?\s*(?:x|\*)\s*(\d)\b", 1),
                     (r"(\d)[- ]?blades?\b", 1)]),
    "shaft_mm": ("mm", [(N + r"\s*mm\s*(?:titanium\s*(?:alloy\s*)?|steel\s*)?shaft", 1), (r"shaft\s*[:=\s]\s*" + N
                                                                                         + r"\s*mm", 1)]),
    "wheelbase_mm": ("mm", [(r"wheelbase\s*[:=\s]?\s*" + N + r"\s*mm", 1), (N + r"\s*mm\s*wheelbase", 1)]),
    "max_prop_in": ("in", [(r"(?:up to|max(?:imum)?\.?|supports?)\s*(\d{1,2}(?:\.\d)?)\s*(?:inch|in\b|\")\s*(?:props?|"
                            r"propellers?)", 1), (r"(\d{1,2}(?:\.\d)?)\s*(?:inch|in\b|\")\s*(?:frame|fpv frame|drone "
                                                  r"frame)", 1),
                           # "10-inch long-range Frame", "Type: 10-inch Frame", "10'' 420mm Wheelbase ... Frame"
                           (r"(?<![\d.])(\d{1,2}(?:\.\d)?)\s*-?\s*(?:inch|in\b|\"|'')\s*(?:[a-z0-9-]+\s+){0,3}?"
                            r"(?:carbon fiber\s+)?(?:fpv\s+|drone\s+|racing\s+|quadcopter\s+)?frame", 1)]),
    "weight_class_g": ("g", [(r"\bsub[- ]?(\d{3})\s*g?\b", 1, "title")]),
    "max_payload_g": ("g", [(r"(?:max(?:imum)?\.?\s*)?(?:payload|load)(?:\s*capacity)?" + P + r"\s*[:=\s]\s*(?:up to\s*)?"
                             + N + r"\s*g\b", 1),
                            (r"(?:max(?:imum)?\.?\s*)?(?:payload|load)(?:\s*capacity)?" + P + r"\s*[:=\s]\s*(?:up to\s*)?"
                             + N + r"\s*kg\b", 1000),
                            (r"(?:payload|load)\s*(?:capacity\s*)?(?:of\s*|can achieve\s*|can reach\s*|up to\s*)+"
                             + N + r"\s*kg\b", 1000),
                            (r"(?:payload|load)\s*(?:capacity\s*)?(?:of\s*|can achieve\s*|can reach\s*|up to\s*)+"
                             + N + r"\s*g\b", 1)]),
    "max_takeoff_g": ("g", [(r"(?:max(?:imum)?\.?\s*)?(?:take-?off|auw|all[- ]up)\s*weight" + r"(?:\s*\([^)\n]{0,30}\))?"
                             + r"\s*[:=\s]\s*" + N + r"\s*g\b", 1),
                            (r"(?:max(?:imum)?\.?\s*)?(?:take-?off|auw|all[- ]up)\s*weight\s*[:=\s]\s*" + N + r"\s*kg\b",
                             1000),
                            (r"handle\s*(?:up to\s*)?~?\s*" + N + r"\s*g\s*(?:auw|all[- ]up)", 1),
                            # "Recommended takeoff weight: 1500-3000g", "Takeoff weight: 1200-2400 grams": the top end
                            (r"take-?off\s*weight\s*[:=]?\s*\d{3,5}\s*(?:g|grams)?\s*(?:-|–|~|to)\s*\d{3,5}\s*"
                             r"(?:g\b|grams?)", "max")]),
    # the largest battery a frame is made for: the largest capacity in the phrase that names its battery (a range
    # such as "4S 1500mAh - 6S 1150mAh" or "6S 2000-5100mAh" counts by its largest number)
    "battery_max_mah": ("mAh", [(r"battery\s*(?:size|capacity|recommendation|type)?(?:\s*\([^)\n]{0,30}\))?\s*[:=]"
                                 r"[^.\n|]{0,60}?\d{3,5}\s*mah(?:\s*(?:-|–|~|to)\s*(?:\d\s*s\s*)?\d{3,5}\s*(?:mah)?)?",
                                 "max"),
                                (r"(?:recommended|suggested|compatible|supports?|for)\s*(?:lipo\s*)?battery"
                                 r"[^.\n|]{0,40}?\d{3,5}\s*mah(?:\s*(?:-|–|~|to)\s*\d{3,5}\s*(?:mah)?)?", "max"),
                                (r"(?:accommodates?|fits?|holds?|takes?)\s*(?:an?\s*|up to\s*)?(?:\d\s*s\s*)?"
                                 r"\d{3,5}\s*(?:mah)?(?:\s*(?:-|–|~|to)\s*\d{3,5})?\s*mah", "max")]),
    "torque_kgcm": ("kgf*cm", [(N + r"\s*kg[\s.-]*cm\b", 1), (r"torque\s*[:=\s]\s*" + N + r"\s*kg\b", 1),
                               (N + r"\s*kg\b(?=[^.]{0,40}(?:servo|torque))", 1)]),
    # "1/4PCS" and "2/4 pcs" are a choice of pack sizes, not a pack: the option the listing sells states it
    "pack_qty": ("1", [(r"(?<![\d./])(\d{1,3})(?:\s*|-)(?:pcs|pc|pieces|pack|count|ct)\b(?!\s*/)", 1, "title"),
                       (r"\bpack of\s*(\d{1,3})\b", 1, "title"), (r"\bset of\s*(\d{1,3})\b", 1, "title"),
                       # propellers sold as a set of both rotations: "2CW+2CCW" is four, "4 pairs" is eight
                       (r"(?<![\d.])(\d{1,2})\s*cw\s*\+\s*\1\s*ccw\b", 2, "title"),
                       (r"(?<![\d.])(\d{1,2})\s*pairs?\b", 2, "title"),
                       (r"(?<![\d.])(\d{1,2})\s*x\s*(?=[a-z])", 1, "title")]),
    # an FPV camera's body width (the standard sizes: nano 14 mm, micro 19 mm, mini 21 mm, full 28 mm) and the
    # widest camera a frame's camera mount takes ("Camera Mounting Hole Spacing: 19mm-20mm", "Camera mounting up to
    # 20x20mm", "FPV Camera width: 14mm")
    "camera_width_mm": ("mm", [(r"\b(?:nano|micro|mini|full)[\s-]*(?:size[d]?)?\s*\(?\s*(1[2-9]|2\d)(?:\.\d)?\s*mm", 1),
                               (r"(?<![\d.])(1[2-9]|2\d)(?:\.\d)?\s*mm\s*\(?\s*(?:nano|micro|mini|full)\b", 1),
                               (r"camera\s*(?:width|size)\s*[:=\s]\s*(1[2-9]|2\d)(?:\.\d)?\s*mm", 1),
                               (r"(?:size|dimensions?)\s*[:=\s]\s*(1[2-9]|2\d)(?:\.\d)?\s*(?:mm)?\s*[x*×]\s*"
                                r"(?:1[2-9]|2\d)", 1)]),
    "camera_mount_mm": ("mm", [(r"camera\s*mount(?:ing)?(?:\s*hole)?(?:\s*spacing|\s*width|\s*size)?\s*[:=]?\s*"
                                r"(?:up to\s*)?(?:\d\d(?:\.\d)?\s*(?:mm)?\s*[-~–]\s*)?(\d\d(?:\.\d)?)\s*(?:mm|x|\*)", 1),
                               (r"fpv\s*camera\s*width\s*[:=\s]\s*(\d\d(?:\.\d)?)\s*mm", 1)]),
    "range_m": ("m", [(r"range\s*[:=\s]\s*(?:up to\s*)?" + N + r"\s*(?:m\b|meters?|metres?)", 1),
                      (r"range\s*[:=\s]\s*(?:up to\s*)?" + N + r"\s*km\b", 1000)]),
    "frequency_mhz": ("MHz", [(N + r"\s*ghz\b", 1000), (N + r"\s*mhz\b", 1)]),
    "tx_power_mw": ("mW", [(N + r"\s*mw\b", 1), (N + r"\s*w\b(?=[^.]{0,30}(?:vtx|transmitter|output))", 1000)]),
    "ip_rating": ("1", [(r"\bip\s*[56x]?(\d)(\d)\b", 1)]),
    # motors and actuators (torque kept in N*cm, the catalog's unit)
    "holding_torque_ncm": ("N*cm", [(r"holding\s*torque" + r"(?:\s*\([^)\n]{0,30}\))?" + r"\s*[:=\s]\s*" + N
                                     + r"\s*n[.\s·*-]*cm\b", 1),
                                    (r"holding\s*torque\s*[:=\s]\s*" + N + r"\s*n[.\s·*-]*m\b", 100),
                                    (r"holding\s*torque\s*[:=\s]\s*" + N + r"\s*kg[.\s·*-]*cm\b", 9.80665),
                                    (r"(?:holding|detent)\s*torque\s*[:=\s]\s*(?:>|≥)?\s*" + N + r"\s*g(?:f)?[.\s·*-]*cm\b",
                                     0.00980665),
                                    (r"holding\s*torque\s*[:=\s]\s*" + N + r"\s*mn[.\s·*-]*m\b", 0.1),
                                    (r"holding\s*torque\s*[:=\s]\s*" + N + r"\s*oz[.\s·*-]*in\b", 0.70616)]),
    "stall_torque_ncm": ("N*cm", [(r"stall\s*torque" + r"(?:\s*\([^)\n]{0,30}\))?" + r"\s*[:=\s]\s*" + N
                                   + r"\s*kg[.\s·*-]*cm\b", 9.80665),
                                  (r"stall\s*torque\s*[:=\s]\s*" + N + r"\s*n[.\s·*-]*cm\b", 1),
                                  (r"stall\s*torque\s*[:=\s]\s*" + N + r"\s*n[.\s·*-]*m\b", 100),
                                  (r"stall\s*torque\s*[:=\s]\s*" + N + r"\s*mn[.\s·*-]*m\b", 0.1),
                                  (r"stall\s*torque\s*[:=\s]\s*" + N + r"\s*oz[.\s·*-]*in\b", 0.70616)]),
    "no_load_rpm": ("rpm", [(r"no[- ]?load\s*speed\s*[:=\s]\s*" + N + r"\s*(?:rpm|r/min)\b", 1),
                            (N + r"\s*(?:rpm|r/min)\b", 1)]),
    "step_deg": ("deg", [(r"(?:step|stride)\s*angle\s*[:=\s]\s*" + N + r"\s*(?:°|deg|degrees?)", 1),
                         (N + r"\s*(?:°|deg)\s*step", 1)]),
    "pull_in_torque_ncm": ("N*cm", [(r"pull[- ]?in\s*torque\s*[:=\s]\s*(?:>|≥|over)?\s*" + N + r"\s*mn[.\s·*-]*m\b", 0.1),
                                    (r"pull[- ]?in\s*torque\s*[:=\s]\s*(?:>|≥|over)?\s*" + N + r"\s*g(?:f)?[.\s·*-]*cm\b",
                                     0.00980665),
                                    (r"pull[- ]?in\s*torque\s*[:=\s]\s*(?:>|≥|over)?\s*" + N + r"\s*n[.\s·*-]*cm\b", 1),
                                    (r"pull[- ]?in\s*torque\s*[:=\s]\s*(?:>|≥|over)?\s*" + N + r"\s*kg(?:f)?[.\s·*-]*cm\b",
                                     9.80665)]),
    "rated_current_a": ("A", [(r"rated\s*current" + r"(?:\s*\([^)\n]{0,30}\))?" + r"\s*[:=\s]\s*" + N + r"\s*a\b", 1),
                              (r"current\s*(?:per\s*phase|/phase)\s*[:=\s]\s*" + N + r"\s*a\b", 1)]),
    "stall_current_a": ("A", [(r"stall\s*current\s*[:=\s]\s*" + N + r"\s*a\b", 1),
                              (r"stall\s*current\s*[:=\s]\s*" + N + r"\s*ma\b", 0.001)]),
    # supplies, converters, drivers
    "output_v": ("V", [(r"output\s*(?:voltage)?\s*[:=\s]\s*" + N + r"\s*v\b", 1), (N + r"\s*v\s*output", 1)]),
    # an adjustable converter states the range it can be set to: "Output voltage: 1.25-37V adjustable"
    "output_v_min": ("V", [(r"output\s*(?:voltage)?(?:\s*range)?\s*[:=\s]\s*(?:dc\s*)?" + N + r"\s*v?\s*(?:-|~|–|to)\s*"
                            r"\d+(?:\.\d+)?\s*v", 1),
                           (r"(?<![\d.])" + N + r"\s*v?\s*(?:-|~|–|to)\s*\d+(?:\.\d+)?\s*v\s*(?:adjustable\s*)?output", 1)]),
    "output_v_max": ("V", [(r"output\s*(?:voltage)?(?:\s*range)?\s*[:=\s]\s*(?:dc\s*)?\d+(?:\.\d+)?\s*v?\s*(?:-|~|–|to)\s*"
                            + N + r"\s*v", 1),
                           (r"(?<![\d.])\d+(?:\.\d+)?\s*v?\s*(?:-|~|–|to)\s*" + N + r"\s*v\s*(?:adjustable\s*)?output", 1)]),
    "output_a": ("A", [(r"output\s*(?:current)?\s*[:=\s]\s*(?:max\.?\s*)?" + N + r"\s*a\b", 1),
                       (N + r"\s*a\s*output", 1)]),
    "input_v": ("V", [(r"input\s*(?:voltage)?\s*[:=\s]\s*" + N + r"\s*(?:-|~|to)\s*\d+(?:\.\d+)?\s*v\b", 1),
                      (r"input\s*(?:voltage)?\s*[:=\s]\s*" + N + r"\s*v\b", 1)]),
    "input_v_max": ("V", [(r"input\s*(?:voltage)?\s*[:=\s]\s*\d+(?:\.\d+)?\s*v?\s*(?:-|~|to)\s*" + N + r"\s*v\b", 1)]),
    # sensing, weighing, fluids
    "capacity_kg": ("kg", [(r"(?:capacity|rated load|range|max(?:imum)? load)\s*[:=\s]\s*" + N + r"\s*kg\b", 1),
                           (N + r"\s*kg\s*(?:load\s*cell|weighing)", 1)]),
    "flow_l_min": ("L/min", [(r"(?:flow(?:\s*rate)?|max\.?\s*flow)\s*[:=\s]\s*" + N + r"\s*l\s*/\s*min", 1),
                             (r"(?:flow(?:\s*rate)?)\s*[:=\s]\s*" + N + r"\s*l\s*/\s*h", 1 / 60),
                             (N + r"\s*l\s*/\s*min\b", 1), (N + r"\s*l\s*/\s*h\b", 1 / 60)]),
    "head_m": ("m", [(r"(?:max(?:imum)?\.?\s*)?(?:head|lift(?:ing)?\s*height)\s*[:=\s]\s*" + N + r"\s*m\b", 1),
                     (r"(?:max(?:imum)?\.?\s*)?(?:head|lift(?:ing)?\s*height)\s*[:=\s]\s*" + N + r"\s*cm\b", 0.01)]),
    # ---- electronics: the supply a part accepts, what it draws, its logic level, its pins
    "supply_v_min": ("V", [(r"(?:operating|working|supply|power|input|vcc|vin|vdd)\s*(?:supply\s*)?(?:voltage)?"
                            r"(?:\s*range)?" + P + r"(?:\s*(?:of|from|is))?\s*[:=]?\s*(?:dc\s*)?" + N + r"\s*v?\s*(?:-|~|–|to)\s*\d+(?:\.\d+)?\s*v", 1),
                           (r"(?:operating|working|supply|power|input)\s*voltage" + P + r"\s*[:=]?\s*(?:dc\s*)?" + N
                            + r"\s*v\s*/\s*\d+(?:\.\d+)?\s*v", 1),
                           (r"(?:operating|working|supply|input)\s*voltage" + P + r"\s*[:=]\s*(?:dc\s*)?" + N + r"\s*v\b", 1)]),
    "supply_v_max": ("V", [(r"(?:operating|working|supply|power|input|vcc|vin|vdd)\s*(?:supply\s*)?(?:voltage)?"
                            r"(?:\s*range)?" + P + r"(?:\s*(?:of|from|is))?\s*[:=]?\s*(?:dc\s*)?\d+(?:\.\d+)?\s*v?\s*(?:-|~|–|to)\s*" + N + r"\s*v", 1),
                           (r"(?:operating|working|supply|power|input)\s*voltage" + P + r"\s*[:=]?\s*(?:dc\s*)?"
                            r"\d+(?:\.\d+)?\s*v\s*/\s*" + N + r"\s*v", 1),
                           (r"(?:operating|working|supply|input)\s*voltage" + P + r"\s*[:=]\s*(?:dc\s*)?" + N + r"\s*v\b", 1)]),
    "logic_v": ("V", [(r"(?<![\d.])" + N + r"\s*v\s*logic", 1), (r"logic\s*(?:level|voltage)\s*[:=\s]\s*" + N + r"\s*v", 1),
                      (r"(?:i/o|io|gpio)\s*voltage\s*[:=\s]\s*" + N + r"\s*v", 1)]),
    "active_ma": ("mA", [(r"(?:operating|working|active|supply|measurement|average)\s*current(?:\s*consumption)?"
                          + P + r"\s*[:=\s]\s*(?:<|≤|about|approx\.?|~)?\s*" + N + r"\s*ma\b", 1),
                         (r"(?:operating|working|active|supply)\s*current" + P + r"\s*[:=\s]\s*(?:<|≤|about|~)?\s*" + N
                          + r"\s*(?:µa|ua|μa)\b", 0.001),
                         (r"current\s*consumption\s*[:=\s]\s*(?:<|≤|about|~)?\s*" + N + r"\s*ma\b", 1)]),
    "sleep_ua": ("uA", [(r"(?:deep[- ]?sleep|sleep|standby|power[- ]?down|shutdown|idle)\s*(?:mode\s*)?(?:current)?"
                         + P + r"\s*[:=\s]\s*(?:<|≤|about|~|as low as)?\s*" + N + r"\s*(?:µa|ua|μa)\b", 1),
                        (r"(?:deep[- ]?sleep|sleep|standby|power[- ]?down|shutdown)\s*(?:mode\s*)?(?:current)?" + P
                         + r"\s*[:=\s]\s*(?:<|≤|about|~|as low as)?\s*" + N + r"\s*na\b", 0.001),
                        (r"(?:deep[- ]?sleep|sleep|standby)\s*(?:mode\s*)?(?:current)?" + P + r"\s*[:=\s]\s*(?:<|≤|~)?\s*"
                         + N + r"\s*ma\b", 1000)]),
    "gpio": ("1", [(r"(?<![\d.])(\d{1,2})\s*(?:x\s*)?(?:multi[- ]?function\s*)?(?:gpio|digital\s*i/?o|i/o\s*pins|"
                    r"programmable\s*gpio)s?\b", 1),
                   (r"gpio\s*(?:pins?)?\s*[:=]\s*(\d{1,2})\b", 1), (r"digital\s*i/?o\s*pins?\s*[:=]\s*(\d{1,2})\b", 1)]),
    "adc": ("1", [(r"(?<![\d.\-])(\d{1,2})\s*(?:x\s*)?(?:adc|analog\s*inputs?|analog\s*input\s*pins|analog\s*pins)\b", 1),
                  (r"(?:adc|analog\s*input)\s*(?:pins|channels)?\s*[:=]\s*(\d{1,2})\b", 1)]),
    "i2c_addr": ("1", [(r"(?:i2c|iic)?\s*address(?:es)?\s*[:=\s]\s*(?:is\s*)?0x([0-9a-f]{2})\b", "hex")]),
    "charge_ma": ("mA", [(r"charg(?:e|ing)\s*current\s*[:=\s]\s*(?:up to\s*|max\.?\s*)?" + N + r"\s*ma\b", 1),
                         (r"charg(?:e|ing)\s*current\s*[:=\s]\s*(?:up to\s*|max\.?\s*)?" + N + r"\s*a\b", 1000)]),
    "max_discharge_a": ("A", [(r"(?:max(?:imum)?\.?\s*)?(?:continuous\s*)?discharg(?:e|ing)\s*(?:current|rate)?\s*[:=\s]\s*"
                               + N + r"\s*a\b", 1)]),
    "nominal_v": ("V", [(r"nominal\s*voltage\s*[:=\s]\s*" + N + r"\s*v\b", 1)]),
    "channels": ("1", [(r"(?<![\d.])(\d{1,2})\s*[- ]?(?:channels?|ch)\b", 1)]),
    "microstep_max": ("1", [(r"1\s*/\s*(\d{1,3})\s*(?:micro[- ]?)?step", 1),
                            (r"(\d{2,3})\s*micro[- ]?steps?", 1)]),
    "storage_gb": ("GB", [(r"(?<![\d.])(\d{1,4})\s*gb\b", 1)]),
    "wavelength_nm": ("nm", [(r"(?<![\d.])(\d{3,4})\s*nm\b", 1)]),
    "spl_db": ("dB", [(r"(?<![\d.])(\d{2,3})\s*db\b", 1)]),
    # ---- actuators: servos, gear motors, linear actuators, solenoids, steppers
    "rotation_deg": ("deg", [(r"(360)\s*(?:°|deg(?:ree)?s?)?\s*(?:continuous|rotation)", 1),
                             (r"continuous\s*rotation", "v360"),
                             (r"(?:rotation|rotating|operating|working)\s*(?:angle|range)\s*[:=\s]\s*(?:0\s*-\s*)?"
                              + N + r"\s*(?:°|deg)", 1),
                             (r"(?<![\d.])(90|120|180|270|300|360)\s*(?:°|deg(?:ree)?s?)\s*(?:servo|rotation|range)", 1),
                             (r"servo[^.\n]{0,30}?(?<![\d.])(90|120|180|270|300|360)\s*(?:°|deg(?:ree)?s?)\b", 1)]),
    "speed_s_per_60deg": ("s", [(N + r"\s*s(?:ec)?\s*/\s*60\s*(?:°|deg)", 1)]),
    "steps_per_rev_output": ("1", [(r"(\d{2,5})\s*steps?\s*(?:per|/)\s*(?:rev|revolution|turn)", 1),
                                   (r"steps\s*per\s*revolution\s*[:=\s]\s*(\d{2,5})", 1)]),
    "gear_ratio": ("1", [(r"(?:gear\s*ratio|reduction(?:\s*ratio)?|ratio)\s*[:=\s]\s*1\s*[:/]\s*" + N, 1),
                         (r"(?:gear\s*ratio|reduction(?:\s*ratio)?)\s*[:=\s]\s*" + N + r"\s*:\s*1\b", 1)]),
    "force_n": ("N", [(r"(?:force|thrust|push(?:ing)?\s*force|pull(?:ing)?\s*force|load\s*capacity|holding\s*force)"
                       + P + r"\s*[:=\s]\s*(?:up to\s*)?" + N + r"\s*n\b", 1),
                      (r"(?:force|thrust|push(?:ing)?\s*force|load\s*capacity)" + P + r"\s*[:=\s]\s*(?:up to\s*)?" + N
                       + r"\s*kg\b", 9.80665),
                      (r"(?:force|thrust|push(?:ing)?\s*force|load\s*capacity)" + P + r"\s*[:=\s]\s*(?:up to\s*)?" + N
                       + r"\s*(?:lbs?|pounds)\b", 4.4482216),
                      (r"(?<![\d.])" + N + r"\s*n\s*(?:force|thrust|push)", 1),
                      (r"(?<![\d.])" + N + r"\s*kg\s*(?:holding|lifting|suction|pull(?:ing)?)\b", 9.80665),
                      (r"(?<![\d.])(\d{2,5})\s*n\b(?![./-])", 1, "title")]),
    "stroke_mm": ("mm", [(r"stroke\s*(?:length)?\s*[:=\s]?\s*" + N + r"\s*mm\b", 1), (N + r"\s*mm\s*stroke", 1),
                         (r"stroke\s*(?:length)?\s*[:=\s]?\s*" + N + r"\s*(?:inch|in\b|\")", 25.4),
                         (N + r"\s*(?:inch|in\b|\")\s*stroke", 25.4)]),
    "speed_mm_s": ("mm/s", [(N + r"\s*mm\s*/\s*s(?:ec)?\b", 1), (N + r"\s*(?:inch|in)\s*/\s*s(?:ec)?\b", 25.4)]),
    # ---- mechanical building blocks: shafts, bearings, belts, pulleys, rails, screws, bands, balls
    "shaft_d_mm": ("mm", [(r"shaft\s*(?:diameter|dia\.?)?\s*[:=\s]\s*" + N + r"\s*mm", 1),
                          (N + r"\s*mm\s*(?:d[- ]?)?(?:shaft|output\s*shaft)", 1)]),
    "bore_mm": ("mm", [(r"(?:bore|inner\s*diameter|inside\s*diameter|\bid\b)\s*(?:diameter)?\s*[:=\s]\s*" + N + r"\s*mm", 1),
                       (N + r"\s*mm\s*bore", 1),
                       (r"(?<![\d.])" + N + r"(?=\s*[x×*]\s*\d+(?:\.\d+)?\s*[x×*]\s*\d+(?:\.\d+)?\s*mm[^.\n]{0,40}bearing)", 1),
                       (r"bearings?[^.\n]{0,40}?(?<![\d.])" + N + r"(?=\s*[x×*]\s*\d+(?:\.\d+)?\s*[x×*]\s*\d+(?:\.\d+)?\s*mm)", 1)]),
    "od_mm": ("mm", [(r"(?:outer\s*diameter|outside\s*diameter|\bod\b)\s*[:=\s]\s*" + N + r"\s*mm", 1),
                     (r"(?<![\d.])\d+(?:\.\d+)?\s*[x×*]\s*" + N + r"(?=\s*[x×*]\s*\d+(?:\.\d+)?\s*mm[^.\n]{0,40}bearing)", 1),
                     (r"bearings?[^.\n]{0,40}?(?<![\d.])\d+(?:\.\d+)?\s*[x×*]\s*" + N
                      + r"(?=\s*[x×*]\s*\d+(?:\.\d+)?\s*mm)", 1)]),
    "width_mm": ("mm", [(r"(?:width|wide)\s*[:=\s]\s*" + N + r"\s*mm", 1), (N + r"\s*mm\s*(?:wide|width)\b", 1),
                        (r"(?<![\d.])\d+(?:\.\d+)?\s*[x×*]\s*\d+(?:\.\d+)?\s*[x×*]\s*" + N + r"\s*mm[^.\n]{0,40}bearing", 1),
                        (r"bearings?[^.\n]{0,40}?(?<![\d.])\d+(?:\.\d+)?\s*[x×*]\s*\d+(?:\.\d+)?\s*[x×*]\s*" + N + r"\s*mm", 1)]),
    "thickness_mm": ("mm", [(r"thickness\s*[:=\s]\s*" + N + r"\s*mm", 1), (N + r"\s*mm\s*thick(?:ness)?\b", 1)]),
    "length_mm": ("mm", [(r"length\s*[:=\s]\s*" + N + r"\s*mm\b", 1), (N + r"\s*mm\s*(?:long|length)\b", 1),
                         (r"length\s*[:=\s]\s*" + N + r"\s*(?:m|meters?|metres?)\b", 1000),
                         (r"(?<![\d.])" + N + r"\s*(?:m|meters?|metres?)\s*(?:long|length|roll)\b", 1000),
                         (r"\bm\d(?:\.\d)?\s*[x×*]\s*" + N + r"\s*(?:mm)?\b", 1)]),
    "thread_m": ("mm", [(r"\bm(\d(?:\.\d)?)\s*(?:[x×*]|\s*(?:screws?|bolts?|nuts?|thread|socket|hex|button|flat|"
                         r"heat[- ]?set|inserts?|standoffs?))", 1), (r"\bm(\d(?:\.\d)?)\b", 1)]),
    "screw_gauge": ("1", [(r"#\s*(\d{1,2})\b", 1), (r"\bno\.?\s*(\d{1,2})\b(?=[^.\n]{0,30}screw)", 1)]),
    "teeth": ("1", [(r"(?<![\d.])(\d{2,3})\s*(?:t\b|teeth|tooth)", 1)]),
    "diameter_mm": ("mm", [(r"diameter\s*[:=\s]\s*" + N + r"\s*mm", 1),
                           # "1mm-10mm steel balls" is a choice of sizes: neither end is the size bought
                           (r"(?<![\d./~–-])(?<!mm-)(?<!mm -)(?<!mm - )(?<!mm- )(?<!\d - )(?<!\d- )" + N
                            + r"\s*mm\s*(?:steel|stainless|ammo|balls?|diameter|dia\b|ball\s*bearings?)", 1),
                           (r"(?<![\d./~–-])(?<!\d - )(?<!\d- )(?<!\d\" - )(?<!\d\"- )(\d{1,2})/(\d{1,2})\s*"
                            r"(?:\"|inch|in\b)"
                            r"(?!\s*(?:-|–|~|to)\s*\d)", "frac")]),
    "static_load_n": ("N", [(r"(?:basic\s*)?static\s*load\s*(?:rating)?(?:\s*\(?c0\)?)?\s*[:=\s]\s*" + N + r"\s*n\b", 1),
                            (r"(?:basic\s*)?static\s*load\s*(?:rating)?(?:\s*\(?c0\)?)?\s*[:=\s]\s*" + N + r"\s*kn\b", 1000),
                            (r"(?:basic\s*)?static\s*load\s*(?:rating)?\s*[:=\s]\s*" + N + r"\s*kgf?\b", 9.80665)]),
    "weight_rating_lb": ("lb", [(r"(?:load|weight|bearing)\s*capacity\s*[:=\s]\s*(?:up to\s*)?" + N + r"\s*(?:lbs?|pounds)", 1),
                                (r"(?:load|weight|bearing)\s*capacity\s*[:=\s]\s*(?:up to\s*)?" + N + r"\s*kg\b", 2.2046226),
                                (r"(?:holds?|supports?|bears?|carry|carries)\s*(?:up to\s*)?" + N + r"\s*(?:lbs?|pounds)", 1),
                                (r"(?<![\d.])" + N + r"\s*(?:lbs?|pounds)\s*(?:load|weight)?\s*capacity", 1)]),
    # ---- sensing and imaging
    "rated_output_mv_v": ("mV/V", [(N + r"\s*(?:±\s*\d+(?:\.\d+)?\s*)?mv\s*/\s*v", 1)]),
    "focal_mm": ("mm", [(r"focal\s*length\s*[:=\s]\s*(?:f\s*=\s*)?" + N + r"\s*mm", 1), (r"\bf\s*=\s*" + N + r"\s*mm", 1)]),
    "pixel_um": ("um", [(r"pixel\s*(?:size|pitch)\s*[:=\s]\s*" + N + r"\s*(?:µm|um|μm|micron)", 1)]),
    "width_px": ("px", [(r"(?<![\d.])(\d{3,4})\s*[x×*]\s*\d{3,4}\s*(?:pixels?|px|resolution|active)\b", 1),
                        (r"(?:resolution|array(?:\s*size)?|image\s*size)\s*[:=\s]\s*(\d{3,4})\s*[x×*]\s*\d{3,4}", 1)]),
    "height_px": ("px", [(r"(?<![\d.])\d{3,4}\s*[x×*]\s*(\d{3,4})\s*(?:pixels?|px|resolution|active)\b", 1),
                         (r"(?:resolution|array(?:\s*size)?|image\s*size)\s*[:=\s]\s*\d{3,4}\s*[x×*]\s*(\d{3,4})", 1)]),
    "resolution_mp": ("MP", [(r"(?<![\d.])" + N + r"\s*(?:mp\b|megapixels?|mega\s*pixels?)", 1)]),
    "min_focus_mm": ("mm", [(r"(?:min(?:imum)?\.?\s*)?(?:focus(?:ing)?|focal)\s*distance\s*[:=\s]\s*(?:>|≥)?\s*" + N
                             + r"\s*mm", 1),
                            (r"(?:min(?:imum)?\.?\s*)?(?:focus(?:ing)?|focal)\s*distance\s*[:=\s]\s*(?:>|≥)?\s*" + N
                             + r"\s*cm", 10)]),
    "fov_deg": ("deg", [(r"(?:fov|field\s*of\s*view|viewing\s*angle)\s*[:=\s]\s*" + N + r"\s*(?:°|deg)", 1),
                        (N + r"\s*(?:°|deg(?:ree)?s?)\s*(?:fov|field\s*of\s*view|wide[- ]angle)", 1)]),
    "range_mm": ("mm", [(r"(?:measur(?:ing|ement)|detection|ranging|sensing)\s*(?:range|distance)\s*[:=\s]\s*"
                         r"(?:\d+(?:\.\d+)?\s*(?:mm|cm|m)?\s*(?:-|~|to)\s*)?" + N + r"\s*mm\b", 1),
                        (r"(?:measur(?:ing|ement)|detection|ranging|sensing)\s*(?:range|distance)\s*[:=\s]\s*"
                         r"(?:\d+(?:\.\d+)?\s*(?:mm|cm|m)?\s*(?:-|~|to)\s*)?" + N + r"\s*cm\b", 10),
                        (r"(?:measur(?:ing|ement)|detection|ranging|sensing)\s*(?:range|distance)\s*[:=\s]\s*"
                         r"(?:\d+(?:\.\d+)?\s*(?:mm|cm|m)?\s*(?:-|~|to)\s*)?" + N + r"\s*m\b", 1000),
                        (r"(?:up to|max(?:imum)?)\s*" + N + r"\s*(?:cm)\s*(?:range|distance|away)", 10),
                        (r"(?:up to|max(?:imum)?)\s*" + N + r"\s*(?:m|meters?)\s*(?:range|distance|away)", 1000)]),
    "accuracy_pct": ("%", [(r"accuracy\s*[:=\s]\s*(?:±|\+/-|\+-)?\s*" + N + r"\s*%", 1)]),
    # ---- light, sound, air, water, heat
    "count": ("1", [(r"(?<![\d.])(\d{1,4})\s*(?:leds|pixels|led\b|bits?\b(?=[^.]{0,20}ws2812))", 1)]),
    "ma_per_led_max": ("mA", [(N + r"\s*ma\s*(?:per|/|each)\s*(?:led|pixel)", 1)]),
    "size_mm": ("mm", [(r"(?<![\d.])(\d{2,3})\s*(?:mm)?\s*[x×*]\s*\1\s*(?:[x×*]\s*\d{1,2}\s*)?mm", 1),
                       (r"(?<![\d.])(\d{2,3})\s*mm\s*(?:dc\s*|brushless\s*)?(?:cooling\s*)?fan", 1)]),
    "airflow_cfm": ("CFM", [(N + r"\s*cfm\b", 1)]),
    "storage_l": ("L", [(r"(?:capacity|volume)\s*[:=\s]\s*" + N + r"\s*(?:l\b|liters?|litres?)", 1)]),
}

# word specs: key -> {canonical word: regex}
WORDS: dict[str, dict[str, str]] = {
    "firmware": {"ardupilot": r"ardu(?:pilot|copter|plane|rover)", "inav": r"\binav\b", "betaflight": r"betaflight",
                 "px4": r"\bpx4\b", "emuflight": r"emuflight", "kiss": r"\bkiss\b"},
    "protocol": {"dshot": r"dshot\s*\d*", "elrs": r"\belrs\b|expresslrs", "crsf": r"\bcrsf\b|crossfire",
                 "sbus": r"\bs\.?bus\b", "ibus": r"\bi\.?bus\b", "mavlink": r"mavlink", "msp": r"\bmsp\b",
                 "ghst": r"\bghst\b|\bghost\b", "pwm": r"\bpwm\b", "i2c": r"\bi2c\b|\biic\b", "uart": r"\buart\b"},
    "connector": {"xt60": r"\bxt-?60", "xt30": r"\bxt-?30", "xt90": r"\bxt-?90", "ec5": r"\bec-?5\b",
                  "deans": r"deans|t-?plug", "usb-c": r"usb[- ]?c\b|type[- ]?c\b", "jst-ph": r"jst[- ]?ph",
                  "jst-gh": r"jst[- ]?gh", "jst-xh": r"jst[- ]?xh", "micro-usb": r"micro[- ]?usb", "mini-usb": r"mini[- ]?usb",
                  "barrel-5.5x2.1": r"5\.5\s*(?:mm)?\s*[x×*]\s*2\.1", "qwiic": r"qwiic|stemma\s*qt",
                  "dupont": r"dupont|2\.54\s*mm\s*(?:pin|header)", "jst-sh": r"jst[- ]?sh"},
    "gnss": {"m10": r"\bm10\b|max-?m10", "m8": r"\bm8n?\b", "gps": r"\bgps\b|gnss", "compass": r"compass|magnetometer|"
             r"qmc5883|ist8310|hmc5883|bmm150"},
    "chemistry": {"lipo": r"\blipo\b|li-?po(?:lymer)?\b", "lihv": r"\blihv\b", "liion": r"li-?ion\b",
                  "nimh": r"\bnimh\b"},
    "material": {"carbon fiber": r"carbon fib(?:er|re)|\bcf\b|3k carbon", "aluminum": r"alumin(?:ium|um)",
                 "nylon": r"\bnylon\b", "polycarbonate": r"polycarbonate|\bpc\b", "glass fiber": r"glass fib"},
    "rotation": {"cw": r"(?<![a-z])cw\b|\bclockwise",
                 "ccw": r"(?<![a-z])ccw\b|counter[- ]?clockwise|\b\d{4}r\b|\breverse\b|\bpusher\b"},
    "environment": {"outdoor": r"outdoors?|sunlight|weather ?proof|waterproof", "indoor": r"indoor"},
    "radio": {"wifi": r"wi-?fi|802\.11", "ble": r"bluetooth|\bble\b", "lora": r"\blora\b", "zigbee": r"zigbee"},
    # first-person video: the system a camera, transmitter or pair of goggles works on, and its band
    "video_system": {"analog": r"\banalog(?:ue)?\b|\bcvbs\b|\b\d{3,4}\s*tvl\b|\bpal\s*/\s*ntsc\b",
                     "dji": r"\bdji\b(?!\s*(?:mini|mavic|avata|neo|air\s*[23s]))|\bo[34]\s*(?:air|lite|pro)?\s*unit|"
                            r"\bdji\s*o[34]\b|\bvista\b",
                     "walksnail": r"walksnail|\bavatar\s*(?:hd|pro|mini|v2)?\b", "hdzero": r"hdzero"},
    "video_band": {"5.8ghz": r"5\.8\s*g(?:hz)?\b|5800\s*mhz", "1.2ghz": r"1\.2\s*g(?:hz)?\b", "2.4ghz": r"2\.4\s*g(?:hz)?\b"},
    "bus": {"i2c": r"\bi2c\b|\biic\b|qwiic|stemma qt", "spi": r"\bspi\b", "uart": r"\buart\b|\bserial\b",
            "onewire": r"1-wire|one-?wire", "analog": r"\banalog\b", "csi": r"\bcsi\b", "usb": r"\busb\b"},
    "measures": {"temperature": r"temperature", "humidity": r"humidity", "pressure": r"pressure|barometric",
                 "distance": r"distance|ranging|rangefinder|time[- ]of[- ]flight|\btof\b|ultrasonic",
                 "motion": r"\bpir\b|motion", "light": r"\blight\b|lux|ambient", "soil_moisture": r"soil|moisture",
                 "gas": r"\bgas\b|\bco2\b|air quality", "current": r"current sensor",
                 # true CO2 needs an NDIR or photoacoustic cell; an MQ-135 "air quality" sensor only estimates it
                 "co2": r"\bscd[34]\d\b|\bmh-?z1[49]\w*|\bsenseair\b|\bndir\b|\bs8\s*lp\b|\bstcc4\b|carbon dioxide sensor",
                 "speed": r"\bhall[- ]?(?:effect)?\s*(?:sensor|switch|module)|\ba3144\b|\bah3144\b|\bus5881\b|"
                          r"\breed\s*switch|\btachometer\b|\bspeed\s*sensor",
                 "alcohol": r"\bmq-?3\b|alcohol\s*(?:sensor|gas|detect\w*)|breath\s*alcohol",
                 "heart_rate": r"\bmax3010[0-2]\b|pulse\s*oximeter|heart[- ]?rate\s*(?:sensor|module)|\bspo2\b",
                 "contact": r"\breed\s*(?:switch|sensor|contact)|magnetic\s*(?:door|window|contact|reed)\w*|"
                            r"\bdoor\s*(?:window\s*)?(?:sensor|contact|switch)|\bmc-?38\b",
                 "sound": r"\bsound\s*(?:sensor|detect\w*|module)|microphone|\bmic\b|max4466|max9814|ky-?0?38|"
                          r"inmp441",
                 "color": r"colou?r\s*(?:sensor|recogni\w*|detect\w*)|tcs34725|tcs3200|tcs230|\brgb\s*sensor",
                 "acceleration": r"accelerometer|gyro|\bimu\b|mpu-?\d{4}|adxl\d+|bno0\d\d|lsm6",
                 "line": r"\bline[- ]?(?:track\w*|follow\w*|find\w*|sens\w*)|\btcrt\s*5000|"
                         r"\breflective\s*(?:ir|infrared|optical|photoelectric)"},
    "motor_kind": {"stepper": r"stepper|stepping motor|nema\s*\d{2}", "servo": r"\bservo\b",
                   "dc_gear": r"gear\s*motor|geared\s*(?:dc\s*)?motor|gearmotor", "bldc": r"brushless"},
    "form": {"4in1": r"4\s*in\s*1|4-in-1|four[- ]in[- ]one", "stack": r"\bstack\b", "aio": r"\baio\b|all[- ]in[- ]one",
             "frame kit": r"frame kit|\bframe\b"},
    # what a motor driver drives, what a regulator does, what a display is
    "drives": {"stepper": r"stepper|stepping motor|\ba4988\b|\bdrv8825\b|\btmc22\d\d\b|\btmc21\d\d\b|\buln2003\b",
               "dc": r"\bdc motor|\bh-?bridge|\bl298n?\b|\btb6612|\bdrv8833|\bdrv8871|\bl9110|\bmx1508|\bbts7960",
               "brushless": r"\besc\b|brushless"},
    "regulates": {"buck": r"\bbuck\b|step[- ]?down", "boost": r"\bboost\b|step[- ]?up", "ldo": r"\bldo\b|linear regulator"},
    "display_type": {"oled": r"\boled\b", "lcd": r"\blcd\b|\bdisplay\s*1602|\b1602\b|\b2004\b", "epaper": r"e-?paper|e-?ink",
                     "7segment": r"7[- ]?segment|\btm1637\b", "tft": r"\btft\b"},
    "power_plug": {"usb-c": r"usb[- ]?c\b|type[- ]?c\b", "micro-usb": r"micro[- ]?usb", "usb-a": r"usb[- ]?a\b",
                   "barrel-5.5x2.1": r"5\.5\s*(?:mm)?\s*[x×*]\s*2\.1", "barrel-5.5x2.5": r"5\.5\s*(?:mm)?\s*[x×*]\s*2\.5"},
    # what a listing says a part has or is: protection on a cell, an eye-protection standard, a camera port ...
    "has": {"protection": r"\bprotect(?:ion|ed)\b|\bpcm\b|\bbms\b|\bdw01\b", "z87": r"z87", "csi": r"\bcsi\b|mipi|camera "
            r"(?:port|connector|interface)", "logic level": r"logic[- ]level", "level shifter": r"level[- ]?(?:shift|"
            r"convert)", "bidirectional": r"bi-?directional", "i2c safe": r"i2c[- ]safe|\bbss138\b",
            "flyback": r"flyback|freewheel|\bdiode\b", "mosfet": r"\bmosfet\b|\bmos\s*(?:tube|switch|module)",
            "relay": r"\brelay\b", "opto": r"opto-?(?:isolat|coupl)", "waterproof": r"waterproof|\bip6[5-8]\b",
            "probe": r"\bprobe\b", "header": r"\bheaders?\b", "soldered": r"pre-?soldered|soldered header",
            "continuous": r"continuous\s*rotation", "metal gear": r"metal\s*gears?", "encoder": r"\bencoder\b",
            "limit switch": r"limit\s*switch", "active": r"\bactive\s*buzzer", "passive": r"\bpassive\s*buzzer",
            "tactile": r"tactile|push\s*button|momentary", "eccentric": r"eccentric", "v-slot": r"v-?slot",
            "gt2": r"\bgt2\b|2gt", "idler": r"\bidler\b", "lead screw": r"lead\s*screw|\bt8\b", "wood": r"\bwood\b",
            "lag": r"\blag\b", "self-tapping": r"self[- ]?tapping", "socket head": r"socket\s*(?:head|cap)",
            "heat-set": r"heat[- ]?set|threaded\s*insert", "rubber feet": r"rubber\s*(?:feet|foot|bumpers?)",
            "lazy susan": r"lazy\s*susan|turntable\s*bearing", "pouch": r"\bpouch\b", "latex": r"\blatex\b",
            "steel": r"\bsteel\b", "rtc": r"\bds3231\b|\bds1307\b|\bpcf8523\b|real[- ]?time\s*clock",
            "microsd": r"micro\s*sd|\btf\s*card", "sdhc": r"\bsdhc\b|\bsdxc\b", "camera cable": r"camera\s*cable|"
            r"ribbon\s*cable|\bffc\b", "pla": r"\bpla\b", "petg": r"\bpetg\b", "1.75mm": r"1\.75\s*mm",
            "tubing": r"\btub(?:e|es|ing)\b|\bhoses?\b",
            "grow light": r"\bgrow(?:ing)?\s*(?:lights?|lamps?|leds?)\b|full[- ]spectrum|\bplant\s*(?:grow\s*)?lights?\b",
            # an adapter whose output is AC (a transformer), not the DC a board or motor runs on
            "ac output": r"\bac[- /]?(?:to[- ])?ac\b|\b\d+(?:\.\d+)?\s*v(?:olts?)?\s*ac\s*(?:out|output)\b|"
                         r"\boutput\s*:?\s*\d+(?:\.\d+)?\s*v(?:olts?)?\s*ac\b|\bvac\s*out"},
    "method": {"laser": r"\blaser|\blidar|time[- ]of[- ]flight|\btof\b|\bvl53", "ultrasonic": r"\bultrason|\bsonar\b|"
               r"\bhc-?sr04|\bjsn-?sr", "pir": r"\bpir\b|passive infra-?red", "infrared": r"(?<!passive )\binfra-?red|"
               r"\bir\s*(?:distance|proximity|sensor|range)|\bgp2y", "capacitive": r"\bcapacitive",
               "resistive": r"\bresistive", "hall": r"\bhall[- ]effect|\bhall sensor", "thermocouple": r"thermocouple",
               "thermistor": r"thermistor|\bntc\b"},
}

# what the product is, read from the title only: a requirement set can ask that the title names its kind (a charger,
# not a charger adapter board)
PRODUCT = {"charger": r"\bcharger\b", "adapter": r"\badapter|expansion|breakout\b", "cable": r"\bcables?|leads?\b",
           "board": r"\bboards?\b", "motor": r"\bmotors?\b(?!\s*(?:drivers?|controllers?|shields?|hats?|mounts?|brackets?))",
           "propeller": r"\bprops?\b|propellers?",
           "esc": r"\besc\b|speed controller", "battery": r"\bbatter(?:y|ies)\b(?!\s*(?:charg\w*|holders?|box(?:es)?|cases?|protect\w*|level|indicators?|"
                      r"management|clips?|connectors?|testers?|monitors?|bms\b))|\blipo pack\b",
           "frame": r"\bframe\b", "receiver": r"\breceiver|\brx\b", "transmitter": r"\btransmitter|\bradio\b|\btx\b",
           "servo": r"\bservos?\b", "gps": r"\bgps|gnss\b", "flight controller": r"flight controller|\bfc\b",
           "kit": r"\bkit\b",
           # general building blocks
           "driver": r"\bdrivers?\b|\bh-?bridge\b|\bl298n\b|\btb6612|\bdrv88\d\d|\btmc2\d{3}\b|\ba4988\b|\buln2003\b",
           "stepper": r"\bstepper\b|\bstepping\s*motor|\bnema\s*\d{2}\b", "gear motor": r"gear\s*motor|gearmotor|"
           r"geared\s*(?:dc\s*)?motor|gear\s*box\s*motor|\btt\s*motor", "actuator": r"\bactuators?\b",
           "solenoid": r"\bsolenoids?\b", "electromagnet": r"electro-?magnets?|lifting\s*magnet", "valve": r"\bvalves?\b", "speaker": r"\b(?:loud)?speakers?\b",
           "mp3 player": r"\bmp3\b|dfplayer|\baudio\s*(?:player|module)\b|\bsound\s*module\b",
           "vibration motor": r"vibrat\w*\s*motor|coin\s*motor|haptic", "pump": r"\bpumps?\b", "fan": r"\bfans?\b", "heater": r"\bheat(?:er|ing)\b",
           "sensor": r"\bsensors?\b|\bprobe\b|\bthermistor\b|\bthermocouple\b|\brangefinder\b|\bthermometer\b",
           "load cell": r"load\s*cells?|weighing\s*sensor|\bstrain\s*gauge", "amplifier": r"\bhx711\b|amplifier|\badc\b",
           "camera": r"\bcameras?\b|\bcam\b|\bov\d{4}\b|\bimx\d{3}\b", "display": r"\bdisplays?\b|\boled\b|\blcd\b|e-?paper|"
           r"\btft\b|7[- ]?segment|\btm1637\b", "led": r"\bleds?\b|neopixel|ws2812|\bstrip\b", "button": r"\bbuttons?\b|"
           r"\bswitch(?:es)?\b|\bencoder\b",
           "magnet": r"\bneodymium\b|\b(?:disc|disk|round|rare[- ]earth|ndfeb|n35|n42|n52)\s+magnets?\b",
           "joystick": r"\bjoy-?sticks?\b|\bthumb-?sticks?\b|\bky-?023\b",
           "rfid": r"\brfid\b|\bnfc\b|\bm?fr?c-?522\b|\bpn532\b|\brdm6300\b",
           "laser": r"\blaser (?:diode |dot |head |transmitter |emitter |sensor )?(?:module|diode|emitter|transmitter|"
                    r"head)s?\b|\bky-?008\b|\b650 ?nm\b.*\blaser\b|\blaser\b.*\b650 ?nm\b",
           "buzzer": r"\bbuzzers?\b|\bpiezo\b|\bspeaker\b",
           "controller": r"\besp32|\besp8266|\barduino\b|\bnano\b|\buno\b|\bpico\b|\brp2040\b|\bdevkit|\bmicrocontroller|"
           r"\bxiao\b|\bdevelopment\s*board|\bstm32|\bpro\s*micro\b|\batmega32u4\b|\bleonardo\b|\bteensy\b|"
           r"\bqt\s*py\b", "sbc": r"raspberry\s*pi|\bsingle[- ]board\s*computer",
           "supply": r"power\s*supply|power\s*adapter|wall\s*(?:charger|adapter|plug)|\bac\s*adapter|\bpsu\b|"
           r"usb\s*(?:power\s*)?(?:charger|adapter)", "regulator": r"\bregulators?\b|\bbuck\b|\bboost\b|step[- ]?(?:down|up)|"
           r"\bdc-?dc\b|converter", "bearing": r"\bbearings?\b|lazy\s*susan", "pulley": r"\bpulleys?\b",
           "belt": r"\bbelts?\b", "rail": r"\bextrusion\b|\brail\b|v-?slot", "wheel": r"\bwheels?\b",
           "screw": r"\bscrews?\b|\bbolts?\b", "level shifter": r"level\s*(?:shift|convert)", "mosfet": r"\bmosfet\b|"
           r"\bmos\s*(?:tube|module|switch)", "rtc": r"\bds3231\b|\bds1307\b|real[- ]?time\s*clock|\brtc\b",
           "memory card": r"micro\s*sd(?:hc|xc)?\s*(?:memory\s*)?card(?!\s*(?:module|reader|breakout|adapter|slot|socket|"
                          r"board))|\bmemory\s*card(?!\s*(?:module|reader))", "sd module": r"micro\s*sd\s*"
           r"(?:card\s*)?(?:module|breakout|adapter|reader)", "filament": r"\bfilament\b", "glasses": r"\bglasses\b|goggles",
           "pouch": r"\bpouch(?:es)?\b", "band": r"\bbands?\b|\btubes?\b|latex\s*sheet", "ammo": r"\bammo\b|steel\s*balls?",
           "header": r"\bheaders?\b", "jack": r"\bjacks?\b|\bsockets?\b", "holder": r"\bholders?\b|battery\s*box",
           "cap": r"\b(?:button|switch|key)\s*caps?\b|\bkeycaps?\b|\bcaps?\s*(?:set|for)\b",
           "relay": r"\brelays?\b", "terminal": r"\bterminal\s*(?:blocks?|strips?)\b|\bbarrier\s*(?:blocks?|strips?)\b",
           "vtx": r"\bvtx\b|video\s*transmitter|\bair\s*unit\b", "goggles": r"\bgoggles?\b|\bfpv\s*(?:headset|glasses)",
           "antenna": r"\bantennas?\b|\baerials?\b",
           # accessories sold for a part, not the part
           "case": r"\bcases?\b|\benclosures?\b|\bhousings?\b", "heatsink": r"heat\s*sinks?",
           "shield": r"\bshields?\b|\bhats?\b", "lens": r"\blens(?:es)?\b", "mount": r"\bmounts?\b|\bbrackets?\b",
           # an integrated circuit on its own, not the board a design wires up
           "bare chip": r"\bic\b|\bics\b|\bsop-?\d+|\bsoic-?\d*|\b[st]?ssop-?\d*|\bmsop|\bdip-?\d+\b|\bqfn-?\d*|\blqfp|"
                        r"\bsot-?23|integrated\s*circuits?|\(adc\)|"
                        # a part number ending in its package code ("74LVCC3245ASOG"), or a distributor's
                        # category in the title ("Translators, Level Shifters-")
                        r"\b\w*\d\w*(?:sog|soic|ssop|tssop|msop|qfn|dfn|lqfp)\b|translators,|\binterface\s*ics?\b|"
                        r"\blogic\s*ics?\b",
           "spare": r"\bspares?\b|\breplacement (?:arms?|parts?|plates?|bells?|shafts?)\b|\bmount(?:ing)? (?:plate|kit)\b"}

# kinds that are sold for a product, not the product: they count only when the name leads with them
ACCESSORY_KINDS = {"antenna", "case", "heatsink", "shield", "lens", "mount", "spare", "cable", "holder", "header",
                   "adapter", "cap"}

# structured field names that state one spec, lower-case substring -> key (Amazon "Technical Details", JSON-LD, ...)
FIELD_KEYS = [("item weight", "mass_g"), ("weight", "mass_g"), ("amperage", "current_a"), ("wattage", "power_w"),
              ("voltage", "voltage_v"), ("battery capacity", "capacity_mah"), ("capacity", "capacity_mah"),
              ("kv", "kv"), ("internal resistance", "resistance_ohm"), ("resistance", "resistance_ohm"),
              ("idle current", "no_load_current_a"), ("no-load current", "no_load_current_a"),
              ("propeller size", "diameter_in"), ("number of blades", "blades"), ("connector", "connector")]

MOUNT_ALIAS = {30.0: 30.5, 25.0: 25.5}

_UNIT_HINT = {"mass_g": r"(?:g\b|grams?|oz|ounces?|kg|lb|pounds?)", "voltage_v": r"(?:v\b|volts?)",
              "power_w": r"(?:w\b|watts?)", "capacity_mah": r"(?:mah|ah)"}


def _nums(text: str, rules: list, where: str = "any") -> list[tuple[float, str]]:
    out = []
    for rule in rules:
        rx, scale = rule[0], rule[1]
        if len(rule) > 2 and rule[2] == "title" and where != "title":
            continue
        for m in re.finditer(rx, text, re.I):
            try:
                if scale == "ddpp":                              # "1045" -> pitch 4.5
                    out.append((float(m.group(1)) + float(m.group(2)) / 10.0, m.group(0)))
                elif scale == "frac":                            # "3/8 inch" -> 9.525 mm
                    out.append((round(float(m.group(1)) / float(m.group(2)) * 25.4, 3), m.group(0)))
                elif scale == "hex":                             # "address 0x76" -> 118
                    out.append((float(int(m.group(1), 16)), m.group(0)))
                elif isinstance(scale, str) and scale.startswith("v"):     # a phrase that states one value
                    out.append((float(scale[1:]), m.group(0)))
                elif scale == "max":                             # the largest number in the phrase
                    ns = [float(x) for x in re.findall(r"(?<![\d.])\d{3,5}(?![\d.])", m.group(0))
                          if x not in CELL_SIZES]
                    if ns:
                        out.append((max(ns), m.group(0)))
                else:
                    out.append((round(float(m.group(1)) * scale, 6), m.group(0)))
            except (ValueError, IndexError, ZeroDivisionError):
                continue                                     # "3/0 inch" in a listing states nothing
        if out:
            return out
    return out


def _field_value(key: str, name: str, text: str) -> Value | None:
    """A structured field named for the spec: its value with the unit that field states, or a bare number when the
    field's name carries the unit (Amazon's 'Amperage: 36.03')."""
    unit, rules = SPECS[key]
    got = _nums(f"{name}: {text}", rules) or _nums(text, rules)
    if not got and key in ("current_a", "power_w", "voltage_v", "kv", "c_rating", "blades"):
        m = re.match(r"\s*" + N + r"\b", text)
        if m:
            got = [(float(m.group(1)), text.strip()[:60])]
    if not got:
        return None
    vals = sorted({g[0] for g in got})
    return Value(vals[0] if len(vals) == 1 else vals, name, got[0][1][:80])


_READ: dict = {}                     # a listing's words do not change within a process: read each one once


def read(listing: Listing) -> dict[str, Value]:
    """Every spec the listing states, each with the field it came from (a new dict each call; the Values are
    shared, so callers add keys rather than change a Value)."""
    import copy
    import json
    key = json.dumps([listing.url, listing.title, listing.brand, listing.fields], sort_keys=True, default=str)
    hit = _READ.get(key)
    if hit is None:
        hit = _read(listing)
        if len(_READ) > 20000:
            _READ.clear()
        _READ[key] = hit
    return {k: copy.copy(v) for k, v in hit.items()}


WOOD_SIZE = re.compile(r"#\s*(\d{1,2})\s*[x×*]\s*(\d+[- ]\d/[1-9]\d*|\d/[1-9]\d*|\d+(?:\.\d+)?)\s*"
                       r"(?:\"|''|in(?:ch(?:es)?)?\b)", re.I)


def _inches(s: str) -> float | None:
    """'2-1/2' -> 2.5, '3/4' -> 0.75, '1.25' -> 1.25; None for anything else (a zero denominator included)."""
    m = re.fullmatch(r"(\d+)[- ](\d)/([1-9]\d*)", s.strip())
    if m:
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    m = re.fullmatch(r"(\d)/([1-9]\d*)", s.strip())
    if m:
        return int(m.group(1)) / int(m.group(2))
    try:
        return float(s)
    except ValueError:
        return None


def _read(listing: Listing) -> dict[str, Value]:
    out: dict[str, Value] = {}
    fields = listing.fields or {}
    # 1. structured fields named for a spec
    for fname, ftext in fields.items():
        low = fname.lower()
        for sub, key in FIELD_KEYS:
            if sub in low.split(":")[-1] and key not in out:
                if key in WORDS:
                    w = _words(key, str(ftext))
                    if w:
                        out[key] = Value(w, fname, str(ftext)[:80])
                elif key in SPECS:
                    v = _field_value(key, fname, str(ftext))
                    if v:
                        out[key] = v
                break
    # 2. the title, then 3. every other field, in order
    order = [("title", listing.title or "")] + [(k, str(v)) for k, v in fields.items()]
    for fname, text in order:
        t = text.replace("″", '"').replace("”", '"')
        for key, (unit, rules) in SPECS.items():
            if key in out:
                continue
            got = _nums(t, rules, "title" if fname == "title" else "any")
            if got:
                vals = sorted({g[0] for g in got})
                out[key] = Value(vals[0] if len(vals) == 1 else vals, fname, got[0][1][:80])
        for key in WORDS:
            if key in out:
                continue
            w = _words(key, t)
            if w:
                out[key] = Value(w, fname, t[:80])
    # an inch wood screw size, "#8 x 2-1/2"": its gauge and its length
    for fname, text in order:
        m = WOOD_SIZE.search(text.replace("″", '"').replace("”", '"'))
        if m:
            out.setdefault("wood_gauge", Value(float(m.group(1)), fname, m.group(0)[:80]))
            inch = _inches(m.group(2))
            if inch and "length_mm" not in out:
                out["length_mm"] = Value(round(inch * 25.4, 1), fname, m.group(0)[:80])
            break
    # the option the listing sells ("4PCS", "Pack of 2", "6s 8000mah 85c") decides the variant: a spec the option
    # states is the one sold, and a spec the page lists once per variant ("Weight: 250g ... 514g ... 1174g") follows
    # it by position
    for fname, text in fields.items():
        if fname == "Option" or fname.startswith("Option:"):
            got = _nums(str(text), SPECS["pack_qty"][1], "title")
            if got:
                out["pack_qty"] = Value(max(g[0] for g in got), fname, str(text)[:80])
            for key, (unit, rules) in SPECS.items():
                if key in ("pack_qty",) or key not in out or not isinstance(out[key].v, list):
                    continue
                chosen = _nums(str(text), rules, "title")
                vals = out[key].v
                if not chosen:
                    continue
                c = chosen[0][0]
                idx = next((i for i, x in enumerate(vals) if isinstance(x, (int, float)) and abs(x - c) <= 1e-6 * max(1, c)),
                           None)
                out[key] = Value(c, fname, str(text)[:80])
                if idx is None:
                    continue
                for k2, v2 in list(out.items()):
                    if k2 != key and isinstance(v2.v, list) and len(v2.v) == len(vals) and \
                            all(isinstance(x, (int, float)) for x in v2.v):
                        out[k2] = Value(v2.v[idx], v2.field + f" (the {fname.split(':')[-1].strip()} sold)", v2.text,
                                        v2.listing)
    if "dims_mm" not in out:
        pack = max([x for x in number(out.get("pack_qty")) if isinstance(x, (int, float))] or [1])
        for fname, text in order:
            d = dims(text if fname == "title" else f"{fname.split(':')[-1]}: {text}")
            if not d:
                continue
            # the size of the box it ships in is not the part's: a 'Package Dimensions' field, or on a pack of
            # several an item size that does not say it is one board's or module's
            said = (fname + " " + d[1]).lower()
            if "package" in said or (pack > 1 and not re.search(r"\b(?:board|module|pcb|single|each|per (?:piece|"
                                                                r"unit)|unit)\b", said)):
                continue
            out["dims_mm"] = Value(d[0], fname, d[1][:80])
            break
    # what the product is, from its name: "... Antenna ... for FPV Goggles" is an antenna, not goggles
    # and an accessory named after "with" comes in the box ("Goggles with Dual Antennas" are goggles)
    name = product_name(listing.title or "")
    core = re.split(r"\s(?:with|w/|\+|&|incl\w*|plus)\s", name, maxsplit=1, flags=re.I)[0]
    kinds = [k for k, rx in PRODUCT.items() if re.search(rx, core if k in ACCESSORY_KINDS else name, re.I)]
    if kinds:
        out["product"] = Value(kinds, "title", (listing.title or "")[:80])
    # first-person video. Analog is the 5.8 GHz channel system and digital ones always name their system, so a
    # video transmitter or goggles on 5.8 GHz, or an FPV camera, that names no digital system is analog; and a bare
    # voltage range on one ("7-26V") is its input
    if set(kinds) & {"vtx", "goggles"} or ("camera" in kinds and re.search(r"\bfpv\b", listing.title or "", re.I)):
        if "video_system" not in out and ("video_band" in out and "5.8ghz" in out["video_band"].v
                                          or "camera" in kinds):
            out["video_system"] = Value(["analog"], "title", (listing.title or "")[:80] + " (5.8 GHz video that "
                                        "names no digital system is analog)")
        if "supply_v_min" not in out:
            for fname, text in order:
                m = re.search(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*v?\s*(?:-|~|–|to)\s*(\d{1,2}(?:\.\d+)?)\s*v\b",
                              str(text), re.I)
                if m and float(m.group(1)) < float(m.group(2)):
                    out["supply_v_min"] = Value(float(m.group(1)), fname, m.group(0))
                    out["supply_v_max"] = Value(float(m.group(2)), fname, m.group(0))
                    break
    # the option sold is what arrives: a "Raspberry Pi Zero 2 W" listing whose option is "Case with Header" sells the
    # case. An option that names other kinds than the title, and none of the title's, is an accessory sold on the
    # product's page; one that also names the title's kind ("Pi Zero 2 W + Case") is a bundle with the product in it.
    for fname, text in fields.items():
        if fname == "Option" or fname.startswith("Option:"):
            ok = [k for k, rx in PRODUCT.items() if re.search(rx, str(text), re.I)]
            if ok and not set(ok) & set(kinds):
                out["product"] = Value(ok, fname, f"{str(text)[:40]} (the option sold, on a page for "
                                                  f"{(listing.title or '')[:40]})")
    _clean(out)
    for key, srcs in DERIVED.items():                 # the names the design's checks read, from what was stated
        if key not in out:
            v = next((out[s] for s in srcs if s in out), None)
            if v is not None:
                out[key] = v
    # a latex tube named by its size code: "1745" is 1.7 mm inside, 4.5 mm outside (slingshot tube convention)
    m = re.search(r"\b([1-4])([0-9])([3-9])([0-9])\b", listing.title or "")
    if m and re.search(r"\btub(?:e|es|ing)\b", listing.title or "", re.I) and "id_mm" not in out:
        out["id_mm"] = Value(float(f"{m.group(1)}.{m.group(2)}"), "title", m.group(0) + " (tube size code)")
        out["od_mm"] = Value(float(f"{m.group(3)}.{m.group(4)}"), "title", m.group(0) + " (tube size code)")
    return out


# names a design's checks read -> the stated specs that give them (first stated wins)
DERIVED = {"current_a_cont": ["current_cont_a", "current_a"], "current_a_peak": ["current_burst_a"],
           "phase_resistance_ohm": ["resistance_ohm"], "vin_min": ["input_v", "supply_v_min"],
           "vin_max": ["input_v_max", "supply_v_max"], "iout_a": ["output_a", "current_a"], "vout": ["output_v"],
           # a supply's one stated current ("5V 4A") is what it gives out
           "output_a": ["output_a", "current_a"],
           "supply_v": ["voltage_v", "supply_v_max"], "capacity_gb": ["storage_gb"], "max_rpm": ["no_load_rpm"],
           }


_DIMS = re.compile(r"(?:product\s*)?(?:dimensions?|size|board\s*size|module\s*size|item\s*dimensions(?:\s*l\s*x\s*w\s*x\s*h)?)"
                   r"\s*(?:\([^)\n]{0,20}\))?\s*[:=]?\s*\**\s*" + N + r"\s*(?:mm|cm|in(?:ch(?:es)?)?|\")?\s*[x×*]\s*" + N
                   + r"\s*(?:mm|cm|in(?:ch(?:es)?)?|\")?(?:\s*[x×*]\s*" + N + r")?\s*(mm|cm|in(?:ch(?:es)?)?\b|\")", re.I)


def dims(text: str) -> tuple[list, str] | None:
    """A part's outside size as stated, [length, width, height] in mm (height None when only two are stated):
    'Dimensions: 25.6mm x 17.8mm x 4.6mm', 'Product Dimensions: 2.36 x 1.18 x 0.39 inches', 'Size: 4 x 2.5 cm'."""
    m = _DIMS.search(text or "")
    if not m:
        return None
    unit = m.group(4).lower()
    k = 10.0 if unit == "cm" else 25.4 if unit.startswith("in") or unit == '"' else 1.0
    a, b = float(m.group(1)) * k, float(m.group(2)) * k
    c = float(m.group(3)) * k if m.group(3) else None
    if not (1 <= a <= 2000 and 1 <= b <= 2000):
        return None
    return [round(a, 2), round(b, 2), round(c, 2) if c else None], m.group(0)


def _words(key: str, text: str) -> list[str]:
    return [w for w, rx in WORDS[key].items() if re.search(rx, text, re.I)]


def _clean(out: dict[str, Value]) -> None:
    """Drop readings that are another spec's number seen through a loose pattern."""
    for key in ("cells_min", "cells_max"):
        v = out.get(key)
        if v is not None:
            vals = v.v if isinstance(v.v, list) else [v.v]
            vals = [x for x in vals if 1 <= x <= 14]
            if not vals:
                out.pop(key)
            else:
                v.v = (min(vals) if key == "cells_min" else max(vals))
    c = out.get("c_rating")
    if c is not None:
        vals = c.v if isinstance(c.v, list) else [c.v]
        vals = [x for x in vals if 5 <= x <= 250]
        if not vals:
            out.pop("c_rating")
        else:
            c.v = min(vals)                                      # the continuous rating, not the burst
    m = out.get("mount_mm")
    if m is not None:
        vals = m.v if isinstance(m.v, list) else [m.v]
        vals = [x for x in vals if 9 <= x <= 45]
        # the stack standards are 20 x 20, 25.5 x 25.5 and 30.5 x 30.5 mm; shops write the last two as 25x25, 30x30
        vals = sorted({MOUNT_ALIAS.get(x, x) for x in vals})
        if not vals:
            out.pop("mount_mm")
        else:
            m.v = vals[0] if len(vals) == 1 else vals
    p = out.get("pack_qty")
    if p is not None:
        vals = p.v if isinstance(p.v, list) else [p.v]
        vals = [x for x in vals if 1 <= x <= 1000]
        if not vals:
            out.pop("pack_qty")
        else:
            p.v = max(vals)


def number(v: Value | None) -> list[float]:
    if v is None:
        return []
    return [float(x) for x in (v.v if isinstance(v.v, list) else [v.v]) if isinstance(x, (int, float))]
