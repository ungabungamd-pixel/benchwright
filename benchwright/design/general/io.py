"""Read a part's I/O from its own data, the same way for every part: which bus or signal it uses, how many controller
pins it takes, the supply range it accepts, and whether a 3.3 V controller can talk to it directly.

Every field says where it came from: "part" (the part's own specs: interface, supply_v_min/max, supply_v, logic_v,
the text of its catalog or shop entry), "family" (the family's usual I/O, used only when the part's data is silent) or
"not stated". A field no data gives is never guessed silently: the wiring sheet lists each part's I/O with its source,
and a "family" or "not stated" field shows as a warning to check against the part's own page, without stopping the
design.
"""
from __future__ import annotations

import re

# the family's usual I/O when a part's own data is silent: (interface, signal names)
FAMILY_IO = {
    "sensor": ("i2c", ["SDA", "SCL"]),
    "display": ("i2c", ["SDA", "SCL"]),
    "adc_amp": ("gpio", ["DOUT", "SCK"]),
    "led": ("gpio", ["DATA"]),
    "audio": ("gpio", ["signal"]),
    "input": ("gpio", ["signal"]),
    "camera": ("csi", []),
}
_BUS_WORDS = [("i2c", r"\bi2c|stemma ?qt|qwiic|\bsda\b"), ("spi", r"\bspi\b|\bmosi\b|\bsck\b.*\bmiso\b"),
              ("uart", r"\buart|\bserial\b|\btx\b.*\brx\b"), ("onewire", r"one-?wire|1-wire"),
              ("analog", r"\banalog(?:ue)? (?:out|voltage)|\banalog\b"), ("pwm", r"\bpwm\b"),
              ("csi", r"\bcsi\b|mipi"),
              ("gpio", r"\bdigital (?:out|in)|\bgpio\b|\bgrove\b|\btrig\b|\becho\b|neopixel|ws2812|\bbutton|\bswitch\b")]
_SIGNALS = {"i2c": ["SDA", "SCL"], "spi": ["MOSI", "MISO", "SCK", "CS"], "uart": ["TX", "RX"], "onewire": ["DATA"],
            "analog": ["analog out"], "pwm": ["PWM"], "gpio": ["signal"], "csi": []}


def _range(v) -> tuple[float, float] | None:
    """'3-5 V', '2.7-5.5', 5, '3.3 V only' -> (lo, hi)."""
    if isinstance(v, (int, float)):
        return float(v), float(v)
    if not isinstance(v, str):
        return None
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", v.split("(")[0])]
    if not nums:
        return None
    return (min(nums[:2]), max(nums[:2])) if len(nums) >= 2 and re.search(r"\d\s*(?:-|to|~)\s*\d", v) else \
        (nums[0], nums[0])


def io_of(p: dict) -> dict:
    s = p.get("specs") or {}
    fam = p.get("family", "")
    # the part's own name and type only: free-text notes mention other parts and buses
    text = " ".join(str(x) for x in (p.get("name", ""), s.get("type", ""))).lower()
    src = {}
    # bus: the part's interface field first, then the words of its name and notes, then the family
    bus = None
    iface = str(s.get("interface") or "").lower()
    for b, rx in _BUS_WORDS:
        if iface and re.search(rx, iface):
            bus = b
            break
    if bus:
        src["interface"] = "part"
    else:
        for b, rx in _BUS_WORDS:
            if re.search(rx, text):
                bus = b
                break
        if bus:
            src["interface"] = "part (name)"
        elif fam in FAMILY_IO:
            bus = FAMILY_IO[fam][0]
            src["interface"] = "family"
        else:
            src["interface"] = "not stated"
    signals = list(_SIGNALS.get(bus, [])) if bus else []
    if fam in FAMILY_IO and bus == FAMILY_IO[fam][0] and FAMILY_IO[fam][1] and bus == "gpio":
        signals = list(FAMILY_IO[fam][1])
    # parts whose name fixes their I/O, whatever a listing's interface field says
    if re.search(r"hc-?sr04|ultrasonic", text):
        bus, signals, src["interface"] = "gpio", ["TRIG", "ECHO"], "part (name)"
    elif re.search(r"\bdht ?(?:11|22)\b|\bam2302\b", text):
        bus, signals, src["interface"] = "gpio", ["DATA"], "part (name)"     # a single-wire digital protocol
    elif re.search(r"\bpir\b|\bhc-?sr50\d|\bam312\b", text):
        bus, signals, src["interface"] = "gpio", ["signal"], "part (name)"   # a PIR module's one digital output
    elif re.search(r"\bhx711\b", text) or fam == "adc_amp":
        bus, signals, src["interface"] = "gpio", ["DOUT", "SCK"], "part (name)"
    elif re.search(r"\bdfplayer|\bmp3[- ](?:player|module|decoder)", text):
        bus, signals, src["interface"] = "uart", ["TX", "RX"], "part (name)"
    elif bus in (None, "i2c") and src["interface"] in ("family", "not stated") and re.search(
            r"\bmicrophone|\bsound (?:sensor|detect\w*|module)|\bky-?0?3[78]\b|\bmq-?\d{1,3}\b|\bgas sensor|"
            r"\bflame sensor|\brain(?:drop)? sensor|\bwater level sensor|\bphoto-?resistor|\bldr\b|"
            r"\blight dependent|\bpotentiometer|\bjoystick|\bsoil (?:moisture|hygrometer)|\bforce sensitive|\bfsr\b",
            text):
        # boards built on a comparator or a divider: an analog output (and often a threshold digital one), never a
        # bus; read the analog output (a joystick has one per axis)
        bus, src["interface"] = "analog", "part (name)"
        signals = ["X", "Y"] if re.search(r"\bjoystick", text) else ["analog out"]
    elif bus in (None, "i2c") and src["interface"] in ("family", "not stated") and re.search(
            r"\bhall(?:[- ]effect)? (?:sensor|switch|module)|\breed (?:switch|sensor)|\bir (?:obstacle|infrared) "
            r"(?:sensor|avoid\w*)|\bobstacle avoid\w* sensor|\btilt (?:switch|sensor)|\bvibration (?:switch|sensor)|"
            r"\bwater leak|\bleak (?:sensor|detector)|\btouch (?:sensor|switch)|\bttp223\b|\btcrt ?5000\b|"
            r"\bline (?:track\w*|follow\w*|sensor)|\breflective (?:infrared|ir)\b|\binfrared obstacle", text):
        bus, signals, src["interface"] = "gpio", ["signal"], "part (name)"   # one digital output
    # a bare reed contact (two wires, no board) is passive: the voltage its listing states is what its contacts are
    # rated to switch, not a supply, and it works at any logic level on a pulled-up input
    if re.search(r"\breed (?:switch|contact|sensor)|\bmc-?3[18]\b|\bmagnetic (?:door|window) (?:sensor|contact|switch)",
                 text) and not re.search(r"\bmodule\b|\bky-?0\d\d\b|\bboard\b", text):
        src["supply"] = "not needed (passive)"
        return {"bus": "gpio", "signals": ["signal"], "supply_v": None, "logic_v": None, "runs_at_3v3": True,
                "drives5": False, "source": {**src, "interface": "part (name)"}}
    # supply: explicit min/max, else a supply_v range, else logic_v
    lo, hi = s.get("supply_v_min"), s.get("supply_v_max")
    rng = (float(lo), float(hi)) if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) else None
    if rng:
        src["supply"] = "part"
    else:
        rng = _range(s.get("supply_v")) or _range(s.get("logic_v"))
        if rng and isinstance(lo, (int, float)) and not isinstance(hi, (int, float)):
            rng = (float(lo), max(float(lo), rng[1]))
        if not rng and isinstance(lo, (int, float)):
            rng = (float(lo), float(lo))
        src["supply"] = "part" if rng else ("not needed (passive)" if fam == "input" else "not stated")
    logic = _range(s.get("logic_v")) or rng
    runs_33 = bool(logic and logic[0] <= 3.4)
    talks_back = bus in ("i2c", "spi", "uart", "onewire", "analog") or "ECHO" in signals or fam == "adc_amp"
    return {"bus": bus, "signals": signals, "supply_v": rng, "logic_v": logic, "runs_at_3v3": runs_33,
            "drives5": bool(talks_back and logic and logic[0] >= 4.5), "source": src}


def pin_for(p: dict, device: str | None = None) -> tuple[dict, dict]:
    """The controller pins a part needs, from its I/O, for the pin plan."""
    io = io_of(p)
    bus = io["bus"] or "gpio"
    t = {"pwm": "pwm", "analog": "adc"}.get(bus, bus)
    n = 1 if bus in ("i2c", "spi", "uart", "onewire", "analog", "csi") else max(1, len(io["signals"]))
    pin = {"type": t if t != "csi" else "csi", "n": n, "device": device or p["name"],
           "logic_v": 3.3 if io["runs_at_3v3"] else (io["logic_v"][0] if io["logic_v"] else 3.3),
           "drives5": io["drives5"], "signals": io["signals"], "io_source": io["source"]}
    return pin, io
