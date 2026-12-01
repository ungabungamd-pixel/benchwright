"""Read stated specs from a listing's fields, by rule, keeping the field and the words each value came from.

Nothing is inferred: a value is read only when the listing states it with its unit or its word. A listing that names
several values for one spec (variants, "1750KV 1950KV 2100KV") gives a list; the picker then passes it when one
variant passes and tells the buyer which option to choose.

Field precedence: a structured field named for the spec ("Item Weight", "Amperage") first, then the title, then the
rest of the page (bullets, description). The first field that states a spec is the one used.
"""
from __future__ import annotations

import re

from .model import Listing, Value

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
    "pack_qty": ("1", [(r"(?<![\d./])(\d{1,3})\s*(?:pcs|pc|pieces|pack|count|ct)\b(?!\s*/)", 1, "title"),
                       (r"\bpack of\s*(\d{1,3})\b", 1, "title"), (r"\bset of\s*(\d{1,3})\b", 1, "title"),
                       (r"(?<![\d.])(\d{1,2})\s*x\s*(?=[a-z])", 1, "title")]),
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
    "step_deg": ("deg", [(r"step\s*angle\s*[:=\s]\s*" + N + r"\s*(?:°|deg|degrees?)", 1), (N + r"\s*(?:°|deg)\s*step", 1)]),
    "rated_current_a": ("A", [(r"rated\s*current" + r"(?:\s*\([^)\n]{0,30}\))?" + r"\s*[:=\s]\s*" + N + r"\s*a\b", 1),
                              (r"current\s*(?:per\s*phase|/phase)\s*[:=\s]\s*" + N + r"\s*a\b", 1)]),
    "stall_current_a": ("A", [(r"stall\s*current\s*[:=\s]\s*" + N + r"\s*a\b", 1),
                              (r"stall\s*current\s*[:=\s]\s*" + N + r"\s*ma\b", 0.001)]),
    # supplies, converters, drivers
    "output_v": ("V", [(r"output\s*(?:voltage)?\s*[:=\s]\s*" + N + r"\s*v\b", 1), (N + r"\s*v\s*output", 1)]),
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
    "dims_mm": ("mm", [(r"(?:dimensions?|size)\s*[:=\s]\s*" + N + r"\s*(?:mm)?\s*[x×*]\s*\d", 1)]),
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
                  "jst-gh": r"jst[- ]?gh", "jst-xh": r"jst[- ]?xh"},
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
    "bus": {"i2c": r"\bi2c\b|\biic\b|qwiic|stemma qt", "spi": r"\bspi\b", "uart": r"\buart\b|\bserial\b",
            "onewire": r"1-wire|one-?wire", "analog": r"\banalog\b", "csi": r"\bcsi\b", "usb": r"\busb\b"},
    "measures": {"temperature": r"temperature", "humidity": r"humidity", "pressure": r"pressure|barometric",
                 "distance": r"distance|ranging|rangefinder|time[- ]of[- ]flight|\btof\b|ultrasonic",
                 "motion": r"\bpir\b|motion", "light": r"\blight\b|lux|ambient", "soil_moisture": r"soil|moisture",
                 "gas": r"\bgas\b|\bco2\b|air quality", "current": r"current sensor"},
    "motor_kind": {"stepper": r"stepper|stepping motor|nema\s*\d{2}", "servo": r"\bservo\b",
                   "dc_gear": r"gear\s*motor|geared\s*(?:dc\s*)?motor|gearmotor", "bldc": r"brushless"},
    "form": {"4in1": r"4\s*in\s*1|4-in-1|four[- ]in[- ]one", "stack": r"\bstack\b", "aio": r"\baio\b|all[- ]in[- ]one",
             "frame kit": r"frame kit|\bframe\b"},
}

# what the product is, read from the title only: a requirement set can ask that the title names its kind (a charger,
# not a charger adapter board)
PRODUCT = {"charger": r"\bcharger\b", "adapter": r"\badapter|expansion|breakout\b", "cable": r"\bcables?|leads?\b",
           "board": r"\bboards?\b", "motor": r"\bmotors?\b", "propeller": r"\bprops?\b|propellers?",
           "esc": r"\besc\b|speed controller", "battery": r"\bbattery|batteries|lipo pack\b",
           "frame": r"\bframe\b", "receiver": r"\breceiver|\brx\b", "transmitter": r"\btransmitter|\bradio\b|\btx\b",
           "servo": r"\bservos?\b", "gps": r"\bgps|gnss\b", "flight controller": r"flight controller|\bfc\b",
           "kit": r"\bkit\b",
           "spare": r"\bspares?\b|\breplacement (?:arms?|parts?|plates?|bells?|shafts?)\b|\bmount(?:ing)? (?:plate|kit)\b"}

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
                elif scale == "max":                             # the largest number in the phrase
                    ns = [float(x) for x in re.findall(r"(?<![\d.])\d{3,5}(?![\d.])", m.group(0))
                          if x not in CELL_SIZES]
                    if ns:
                        out.append((max(ns), m.group(0)))
                else:
                    out.append((round(float(m.group(1)) * scale, 6), m.group(0)))
            except (ValueError, IndexError):
                continue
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


def read(listing: Listing) -> dict[str, Value]:
    """Every spec the listing states, each with the field it came from."""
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
    # the option the listing sells ("4PCS", "Pack of 2") decides the pack size over the title
    for fname, text in fields.items():
        if fname == "Option" or fname.startswith("Option:"):
            got = _nums(str(text), SPECS["pack_qty"][1], "title")
            if got:
                out["pack_qty"] = Value(max(g[0] for g in got), fname, str(text)[:80])
    kinds = [k for k, rx in PRODUCT.items() if re.search(rx, listing.title or "", re.I)]
    if kinds:
        out["product"] = Value(kinds, "title", (listing.title or "")[:80])
    _clean(out)
    return out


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
        vals = [x for x in vals if 1 <= x <= 100]
        if not vals:
            out.pop("pack_qty")
        else:
            p.v = max(vals)


def number(v: Value | None) -> list[float]:
    if v is None:
        return []
    return [float(x) for x in (v.v if isinstance(v.v, list) else [v.v]) if isinstance(x, (int, float))]
