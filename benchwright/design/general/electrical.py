"""Pins, wiring and a firmware starting point for whatever the selection chose.

The pin plan assigns real pin numbers from each board's published pinout (sources below): the I2C pins the board's
core library uses, then the free GPIO in order, ADC-capable pins for analog inputs, skipping pins the board uses at
boot. The wiring sheet lists every connection; the firmware is an Arduino sketch (or a Python script on a Raspberry
Pi) assembled from one tested pattern per device and the libraries named in its header. It is a starting point to
flash and calibrate, not a finished product: the report says which values to set (Wi-Fi name, the scale's
calibration factor).
"""
from __future__ import annotations

import re

# board -> (match regex on id/name, i2c (sda, scl), spi (mosi, miso, sck, cs), free gpio in order, adc pins, source)
PINOUTS = [
    ("esp32-devkit", r"esp32-devkit|devkitc|wroom", ("21", "22"), ("23", "19", "18", "5"),
     ["25", "26", "27", "14", "13", "16", "17", "4", "32", "33"], ["34", "35", "32", "33"],
     "Espressif ESP32-DevKitC V4 user guide, pin layout (GPIO 6-11 are flash; 0, 2, 12, 15 are boot straps)"),
    ("xiao-esp32c3", r"xiao.*c3|esp32-?c3", ("D4", "D5"), ("D10", "D9", "D8", "D7"),
     ["D0", "D1", "D2", "D3", "D6", "D7", "D8", "D9", "D10"], ["D0", "D1", "D2"],
     "Seeed Studio XIAO ESP32C3 wiki, pinout"),
    ("esp32-cam", r"esp32-?cam", (None, None), (None, None, None, None), ["12", "13", "14", "15"], [],
     "AI-Thinker ESP32-CAM pinout: with the microSD slot unused, GPIO 12, 13, 14 and 15 are free"),
    ("nano", r"\bnano\b", ("A4", "A5"), ("11", "12", "13", "10"),
     ["2", "3", "4", "5", "6", "7", "8", "9", "10", "A0", "A1", "A2", "A3"], ["A0", "A1", "A2", "A3", "A6", "A7"],
     "Arduino Nano pinout (docs.arduino.cc)"),
    ("pro-micro", r"pro ?micro|32u4|leonardo", ("2", "3"), ("16", "14", "15", "10"),
     ["4", "5", "6", "7", "8", "9", "10", "A0", "A1", "A2", "A3"], ["A0", "A1", "A2", "A3"],
     "SparkFun Pro Micro hookup guide, pinout (ATmega32U4: I2C on 2/3, SPI on 14-16, interrupts on 0, 1, 2, 3, 7)"),
    ("uno", r"\buno\b", ("A4", "A5"), ("11", "12", "13", "10"),
     ["2", "3", "4", "5", "6", "7", "8", "9", "A0", "A1", "A2", "A3"], ["A0", "A1", "A2", "A3"],
     "Arduino Uno R3/R4 pinout (docs.arduino.cc)"),
    ("pico", r"pico", ("4", "5"), ("19", "16", "18", "17"),
     ["2", "3", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "20", "21", "22"], ["26", "27", "28"],
     "Raspberry Pi Pico W datasheet, pinout (I2C0 on GP4/GP5)"),
    ("raspberry-pi", r"raspberry pi|rpi|pi-zero|pi-4|pi-5|zero-2", ("2", "3"), ("10", "9", "11", "8"),
     ["17", "27", "22", "23", "24", "25", "5", "6", "12", "13", "16", "26"], [],
     "Raspberry Pi GPIO pinout (BCM numbering), raspberrypi.com documentation"),
]


# arduino-cli board ids, for compile checks (demo/compile_firmware.py)
FQBN = {"esp32-devkit": "esp32:esp32:esp32", "xiao-esp32c3": "esp32:esp32:XIAO_ESP32C3",
        "esp32-cam": "esp32:esp32:esp32cam", "nano": "arduino:megaavr:nona4809", "uno": "arduino:avr:uno",
        "pro-micro": "arduino:avr:leonardo"}   # a Pro Micro is a Leonardo with fewer pins broken out

LOGIC_V = {"esp32-devkit": 3.3, "xiao-esp32c3": 3.3, "esp32-cam": 3.3, "nano": 5.0, "uno": 5.0, "pico": 3.3,
           "pro-micro": 5.0,
           "raspberry-pi": 3.3}           # the boards' I/O voltage, from the same pinout pages


def logic_v(rec: dict) -> float:
    v = (rec.get("specs") or {}).get("logic_v")
    if isinstance(v, (int, float)):
        return float(v)
    name = (rec.get("id", "") + " " + rec.get("name", "")).lower()
    if re.search(r"\bnano\s*(?:esp32|33)\b|rp2040|esp32-?s3", name):
        return 3.3                     # Nano-sized boards on 3.3 V chips (Arduino's Nano ESP32 and Nano 33 pages)
    return LOGIC_V.get(board_pinout(rec)[0], 3.3)


def board_pinout(rec: dict) -> tuple:
    hay = (rec.get("id", "") + " " + rec.get("name", "")).lower()
    for b in PINOUTS:
        if re.search(b[1], hay):
            return b
    return ("generic", "", ("SDA", "SCL"), ("MOSI", "MISO", "SCK", "CS"), [f"IO{i}" for i in range(2, 20)], ["A0", "A1"],
            "board pinout not in Benchwright's list: assign pins from the board's own pinout")


def plan(subs: list[dict]) -> dict:
    ctrl = next((s for s in subs if s["block"] == "controller"), None)
    rec = (ctrl or {}).get("record")
    if not rec:
        return {"board": None, "pins": [], "source": None}
    bid, _, i2c, spi, free, adc, src = board_pinout(rec)
    free, adc = list(free), list(adc)
    rows = []
    used_i2c = used_spi = False
    for s in subs:
        for p in s["pins"]:
            t = p["type"]
            if t == "i2c":
                rows.append({"block": s["block"], "device": p["device"], "signal": "SDA", "pin": i2c[0], "bus": "I2C (shared)"})
                rows.append({"block": s["block"], "device": p["device"], "signal": "SCL", "pin": i2c[1], "bus": "I2C (shared)"})
                used_i2c = True
            elif t == "spi":
                for sig, pin in zip(("MOSI", "MISO", "SCK", "CS"), spi):
                    rows.append({"block": s["block"], "device": p["device"], "signal": sig, "pin": pin, "bus": "SPI"})
                used_spi = True
            elif t == "uart":                              # two pins: the device's TX and RX
                for sig in ("TX", "RX"):
                    while free and free[0] in (set(i2c) | (set(spi) if used_spi else set())):
                        free.pop(0)
                    pin = free.pop(0) if free else None
                    rows.append({"block": s["block"], "device": p["device"], "signal": sig, "pin": pin or "NO PIN LEFT",
                                 "bus": "UART", "logic_v": p.get("logic_v")})
            elif t in ("adc", "analog"):
                pin = adc.pop(0) if adc else None
                if pin in free:
                    free.remove(pin)
                rows.append({"block": s["block"], "device": p["device"], "signal": "analog out", "pin": pin or "NO ADC PIN LEFT",
                             "bus": "ADC"})
            else:
                n = p.get("n", 1)
                sigs = p.get("signals") or []
                names = list(sigs) if len(sigs) == n and n > 1 else _signals(p["device"], n)
                for sig in names:
                    reserved = set(i2c) if used_i2c or any(q["type"] == "i2c" for x in subs for q in x["pins"]) else set()
                    while free and free[0] in reserved | (set(spi) if used_spi else set()):
                        free.pop(0)
                    if bid == "raspberry-pi" and re.search(r"ws28\d\d|sk68\d\d|neopixel", p["device"], re.I) and \
                            not any(r["pin"] == "18" for r in rows):
                        pin = "18"                    # addressable LEDs need the Pi's PWM pin (rpi_ws281x: GPIO 18)
                    else:
                        pin = free.pop(0) if free else None
                    rows.append({"block": s["block"], "device": p["device"], "signal": sig, "pin": pin or "NO PIN LEFT",
                                 "bus": "PWM" if t == "pwm" else "GPIO", "logic_v": p.get("logic_v")})
    fq = board_fqbn(bid, rec)
    return {"board": rec["name"], "board_id": bid, "pins": rows, "source": src, "logic_v": logic_v(rec), "fqbn": fq}


# boards of one family that are different chips, told apart by the words in the listing: the same Nano or Uno
# pinout, a different compiler (arduino-cli board ids; each core is the maker's own)
FQBN_BY_CHIP = {
    "nano": [(r"\bnano\s*r4\b|ra4m1|renesas", "arduino:renesas_uno:nanor4"),
             (r"\bnano\s*esp32\b|esp32-?s3", "arduino:esp32:nano_nora"),
             (r"\bevery\b|4809", "arduino:megaavr:nona4809"),
             (r"", "arduino:avr:nano")],                       # the classic Nano: ATmega328P
    "uno": [(r"\br4\b.*\bwi-?fi\b|\buno\s*r4\s*wifi\b", "arduino:renesas_uno:unor4wifi"),
            (r"\br4\b|minima|ra4m1|renesas", "arduino:renesas_uno:minima"),
            (r"", "arduino:avr:uno")],
    "pico": [(r"pico\s*2\s*w", "rp2040:rp2040:rpipico2w"), (r"pico\s*2", "rp2040:rp2040:rpipico2"),
             (r"pico\s*w|picow", "rp2040:rp2040:rpipicow"), (r"", "rp2040:rp2040:rpipico")],
}


def board_fqbn(bid: str, rec: dict) -> str | None:
    """The arduino-cli board id for the board bought: the family's, refined by the chip its listing names."""
    name = (rec.get("id", "") + " " + rec.get("name", "")).lower()
    for rx, fq in FQBN_BY_CHIP.get(bid, []):
        if re.search(rx, name):
            return fq
    return FQBN.get(bid)


def _signals(device: str, n: int) -> list[str]:
    d = device.lower()
    if "uln2003" in d or ("28byj" in d and n == 4):
        return ["IN1", "IN2", "IN3", "IN4"][:n]
    if "step/dir" in d or "a4988" in d or "tmc" in d or "drv8825" in d:
        return ["STEP", "DIR", "EN"][:n]
    if "in1-in4" in d:
        return ["IN1", "IN2", "IN3", "IN4"][:n]
    if "dout/sck" in d or "hx711" in d:
        return ["DOUT", "SCK"][:n]
    if "button" in d:
        return [f"button {i + 1}" for i in range(n)]
    if n == 1 and d.endswith(" rst"):
        return ["RST"]
    if n == 1:
        return ["signal"]
    return [f"signal {i + 1}" for i in range(n)]


def wiring_md(design, subs: list[dict], pp: dict, power: dict | None) -> str:
    L = ["# Wiring", "", f"Controller: **{pp.get('board') or 'none'}** (logic at {pp.get('logic_v', 3.3)} V). Pin "
         f"numbers from: {pp.get('source') or '-'}.", "", "| Device | Signal | Controller pin | Bus |", "|---|---|---|---|"]
    for r in pp.get("pins", []):
        L.append(f"| {r['device']} | {r['signal']} | {r['pin']} | {r['bus']} |")
    L += ["", "Every device also takes power and ground: the I2C boards and sensors from the controller's 3V3 pin, "
          "5 V parts (motor driver logic, HX711, LEDs) from 5V or VBUS, and every ground to GND. Keep the motor supply's "
          "ground joined to the controller's ground.", ""]
    if pp.get("logic_v", 3.3) < 4.5:
        for s in subs:
            for p in s["pins"]:
                if (p.get("logic_v") or 3.3) >= 4.5 and p["type"] not in ("i2c",):
                    L.append(f"- {p['device']} runs on 5 V and the controller's pins are 3.3 V. Check its input-high "
                             "threshold in its datasheet: TTL-style inputs take 2.0 V and read 3.3 V as high, but "
                             "WS2812 LEDs need 0.7 x VDD (3.5 V at 5 V), so put a 74AHCT125 level shifter on their data "
                             "line. Any 5 V signal back to the controller goes through a 10 k / 20 k divider.")
    if any("IN1-IN4" in r["device"] for r in pp.get("pins", [])):
        L.append("- Motor driver: the firmware drives each motor by PWM on its two inputs (IN1/IN2, IN3/IN4). Tie the "
                 "driver's enable pins high: ENA and ENB on an L298N, PWMA, PWMB and STBY on a TB6612, nSLEEP on a "
                 "DRV8833 (high or left to its pull-up, per the carrier's page).")
    for s in subs:                                     # a relay in an appliance's live wire: the mains side
        n = s["numbers"]
        if s["block"] != "relay" or n.get("dry_contact") or not n.get("load_a"):
            continue
        amps = n["load_a"]
        fuse = next((f for f in (1, 2, 3, 5, 7.5, 10, 13, 15, 20, 25, 30) if f >= amps * 1.25), None)
        L += ["", "## Mains side", "",
              f"The relay switches the {n.get('switched', 'appliance')}'s live wire: {amps:.1f} A at mains voltage. "
              "Wire this side with the power unplugged, and test it with the lid closed:", ""]
        L += [f"- {x}" for x in s.get("notes", []) if "AWG" in x]
        L += [f"- A {fuse:g} A fuse (or a fused plug) in the live wire ahead of the relay: 1.25 x the load current."
              if fuse else f"- The load is {amps:.1f} A, above the relay boards Benchwright buys: use a contactor.",
              "- Only the live wire goes through the relay's COM and NO terminals; neutral and earth run straight "
              "through, and the earth stays connected end to end.",
              "- Every mains joint sits inside a closed box with a cable gland or strain relief on each cable, and the "
              "low-voltage side stays on the far side of the relay board's isolation slot.",
              "- A ready-made smart plug rated for the load does the same job with a certified enclosure."]
    from .io import io_of                              # every part's I/O as its own data states it
    L += ["", "## I/O of every part", "", "Read from each part's own data; 'family' or 'not stated' means check that "
          "field against the part's page before wiring.", "",
          "| Part | Bus | Signals | Supply | 3.3 V logic OK | Source |", "|---|---|---|---|---|---|"]
    seen = set()
    for s_ in subs:
        for p in s_["parts"]:
            rec = p.get("record") or {}
            if p.get("family") in ("fastener", "hardware", "stock", "spec", "bearing", "motion", "elastic", "ammo",
                                   "power_supply", "battery", "battery_holder") or rec.get("id") in seen:
                continue
            seen.add(rec.get("id"))
            io = io_of(rec)
            sv = io["supply_v"]
            L.append(f"| {p['name']} | {io['bus'] or '-'} | {', '.join(io['signals']) or '-'} | "
                     f"{(f'{sv[0]:g}-{sv[1]:g} V' if sv[0] != sv[1] else f'{sv[0]:g} V') if sv else 'not stated'} | "
                     f"{'yes' if io['runs_at_3v3'] else 'no' if io['logic_v'] else '?'} | "
                     + ", ".join(f"{k}: {v}" for k, v in io["source"].items()) + " |")
    pw = (power or {}).get("numbers", {})
    if pw:
        L += ["", "## Power", "", f"Rails: {', '.join(f'{v:g} V' for v in pw.get('rails_v', []))}. Peak draw "
              f"{pw.get('peak_w', 0):.2f} W" + (f"; average {pw.get('avg_ma'):.3g} mA" if pw.get('avg_ma') else "") + "."]
        for p in (power or {}).get("parts", []):
            L.append(f"- {p['role']}: {p['name']} ({p['why']})")
    return "\n".join(L) + "\n"



# ------------------------------------------------------------------------------------------------ firmware
# outputs the firmware drives the same way whatever they are: a switched output, a motor both ways, a servo
SWITCH_OUT = {"relay": "RELAY", "valve": "VALVE", "solenoid": "SOLENOID", "haptic": "VIBE", "electromagnet": "MAGNET",
              "alert": "BUZZER"}
MOTOR_OUT = {"linear_actuator": "ACTUATOR", "conveyor": "BELT", "blinds": "BLIND"}
SERVO_OUT = {"positioner": "SERVO", "arm": "JOINT", "grip": "GRIP"}


# I2C sensor boards by name: (name regex, library, includes, globals, setup, loop, readings shown)
I2C_SENSORS = [
    (r"tcs34725", "Adafruit TCS34725", ["Adafruit_TCS34725.h"],
     ["Adafruit_TCS34725 color(TCS34725_INTEGRATIONTIME_50MS, TCS34725_GAIN_4X);"],
     ['if (!color.begin()) Serial.println("TCS34725 not found");'],
     ["uint16_t r16, g16, b16, c16;", "color.getRawData(&r16, &g16, &b16, &c16);",
      "float red = r16, green = g16, blue = b16;"], [("red", ""), ("green", ""), ("blue", "")]),
    (r"bh1750", "BH1750 (Christopher Laws)", ["BH1750.h"], ["BH1750 lightMeter;"],
     ['if (!lightMeter.begin()) Serial.println("BH1750 not found");'],
     ["float lux = lightMeter.readLightLevel();"], [("lux", "lx")]),
    (r"mpu-?6050|gy-?521", "Adafruit MPU6050", ["Adafruit_MPU6050.h", "Adafruit_Sensor.h"], ["Adafruit_MPU6050 mpu;"],
     ['if (!mpu.begin()) Serial.println("MPU6050 not found");'],
     ["sensors_event_t a, g, tmp;", "mpu.getEvent(&a, &g, &tmp);",
      "float pitch = atan2(a.acceleration.x, a.acceleration.z) * 57.2958;   // degrees from upright",
      "float rate = g.gyro.y * 57.2958;   // degrees per second"], [("pitch", "deg"), ("rate", "deg/s")]),
    (r"bmp280", "Adafruit BMP280 Library", ["Adafruit_BMP280.h"], ["Adafruit_BMP280 bmp;"],
     ['if (!bmp.begin(0x76) && !bmp.begin(0x77)) Serial.println("BMP280 not found");'],
     ["float tC = bmp.readTemperature();", "float hPa = bmp.readPressure() / 100.0F;"], [("tC", "C"), ("hPa", "hPa")]),
    (r"aht[12]\d", "Adafruit AHTX0", ["Adafruit_AHTX0.h"], ["Adafruit_AHTX0 aht;"],
     ['if (!aht.begin()) Serial.println("AHT sensor not found");'],
     ["sensors_event_t hum, temp;", "aht.getEvent(&hum, &temp);", "float tC = temp.temperature;",
      "float rh = hum.relative_humidity;"], [("tC", "C"), ("rh", "%RH")]),
    (r"scd-?4[01x]", "SparkFun SCD4x Arduino Library", ["SparkFun_SCD4x_Arduino_Library.h"], ["SCD4x scd;"],
     ['if (!scd.begin()) Serial.println("SCD4x not found");   // starts a reading every 5 s'],
     ["static float co2 = 0;", "if (scd.readMeasurement()) co2 = scd.getCO2();   // ppm: outdoor air is about 420"],
     [("co2", "ppm")]),
    # a MAX30102 pulse oximeter: 100 samples (4 s at 25 a second) give the heart rate and SpO2 by Maxim's algorithm
    (r"max3010[25]", "SparkFun MAX3010x Pulse and Proximity Sensor Library", ["MAX30105.h", "spo2_algorithm.h"],
     ["MAX30105 pox;",
      "#if defined(__AVR_ATmega328P__) || defined(__AVR_ATmega168__)\n"
      "uint16_t irBuf[100], redBuf[100];   // 16-bit samples: a 328P has 2 KB of RAM\n#else\n"
      "uint32_t irBuf[100], redBuf[100];\n#endif"],
     ['if (!pox.begin(Wire, I2C_SPEED_FAST)) Serial.println("MAX30102 not found");',
      "pox.setup(60, 4, 2, 100, 411, 4096);   // LED power, averaging, red+IR, 100 samples/s, pulse width, range"],
     ["for (int i = 0; i < 100; i++) { while (!pox.available()) pox.check(); redBuf[i] = pox.getRed(); "
      "irBuf[i] = pox.getIR(); pox.nextSample(); }   // 4 s of a finger on the sensor",
      "int32_t spo2i, bpmi; int8_t spo2ok, bpmok;",
      "maxim_heart_rate_and_oxygen_saturation(irBuf, 100, redBuf, &spo2i, &spo2ok, &bpmi, &bpmok);",
      "bool finger = irBuf[99] > 50000;   // set: the IR level with a finger on it",
      "float bpm = finger && bpmok ? bpmi : 0;",
      "float spo2 = finger && spo2ok ? spo2i : 0;   // a hobby reading, not a medical one"],
     [("bpm", "bpm"), ("spo2", "% SpO2")]),
    (r"ina219", "Adafruit INA219", ["Adafruit_INA219.h"], ["Adafruit_INA219 ina;"],
     ['if (!ina.begin()) Serial.println("INA219 not found");'],
     ["float mA = ina.getCurrent_mA();", "float volts = ina.getBusVoltage_V();"], [("mA", "mA"), ("volts", "V")]),
]


def _txt(s, n: int = 200) -> str:
    """Text from outside (a listing's title, the request) as it goes into generated code: one line of plain
    characters, with no quotes, backslashes or comment marks that could end a comment or a string."""
    t = re.sub(r"[^A-Za-z0-9 .,;:!?%()+&#'-]", " ", str(s or "").replace("*/", " "))
    return re.sub(r"\s+", " ", t).strip()[:n]


class Pins:
    """The wiring sheet's rows and which of them the firmware drives or reads. A row the firmware never touches, or a
    pin the firmware needs that the sheet does not wire, is a firmware check that fails (verify.py)."""

    def __init__(self, rows: list[dict]):
        self.rows, self.used, self.missing = rows, set(), []

    def one(self, sig: str, dev: str = "", block: str | None = None) -> str:
        for i, r in enumerate(self.rows):
            if (block is None or r.get("block") == block) and sig.lower() in str(r["signal"]).lower() \
                    and dev.lower() in str(r["device"]).lower():
                self.used.add(i)
                return str(r["pin"])
        self.missing.append(f"{sig} of {dev or block or 'a device'}")
        return "0 /* set */"

    def has(self, sig: str = "", dev: str = "", block: str | None = None) -> bool:
        return any((block is None or r.get("block") == block) and sig.lower() in str(r["signal"]).lower()
                   and dev.lower() in str(r["device"]).lower() for r in self.rows)

    def of(self, block: str, sig: str = "", dev: str = "", bus: str | None = None) -> list[str]:
        out = []
        for i, r in enumerate(self.rows):
            if r.get("block") == block and sig.lower() in str(r["signal"]).lower() and \
                    re.search(dev or "", str(r["device"]), re.I) and (bus is None or r.get("bus") == bus):
                self.used.add(i)
                out.append(str(r["pin"]))
        return out

    def dev(self, rx: str) -> bool:
        hit = False
        for i, r in enumerate(self.rows):
            if re.search(rx, str(r["device"]), re.I):
                self.used.add(i)
                hit = True
        return hit

    def unused(self, block: str | None = None) -> list[int]:
        return [i for i, r in enumerate(self.rows) if i not in self.used and (block is None or r.get("block") == block)]

    def report(self) -> dict:
        return {"rows": len(self.rows), "used": len(self.used),
                "unused": [f"{self.rows[i]['device'][:48]}: {self.rows[i]['signal']} on pin {self.rows[i]['pin']}"
                           for i in self.unused()],
                "missing": list(dict.fromkeys(self.missing))}


def firmware(design, subs: list[dict], pp: dict, spec) -> tuple[str, str]:
    name, text, _ = firmware_plan(design, subs, pp, spec)
    return name, text


def firmware_plan(design, subs: list[dict], pp: dict, spec) -> tuple[str, str, dict]:
    """(filename, text, pin use). An Arduino sketch for a microcontroller, a Python script for a Raspberry Pi. Built
    from one pattern per device and one per kind of output; every pin on the wiring sheet is driven or read, and the
    pin use says which were not."""
    P = Pins(pp.get("pins", []))
    if pp.get("board_id") == "raspberry-pi":
        name, text = _pi(subs, P, spec)
        return name, text, P.report()
    name, text = _arduino(subs, P, pp, spec)
    return name, text, P.report()


def _display_kind(devs: list[dict]) -> tuple[str | None, dict | None]:
    d = next((p for p in devs if p.get("family") == "display"), None)
    if d is None:
        return None, None
    n = (d.get("id", "") + " " + d.get("name", "")).lower()
    if re.search(r"sh1106", n):
        return "sh1106", d
    if re.search(r"oled|ssd1306|128 ?x ?(?:64|32)|0\.9[16]", n):
        return "ssd1306", d
    if re.search(r"lcd|1602|2004|16 ?x ?2|20 ?x ?4|character", n):
        return "lcd", d
    return None, d


def _arduino(subs: list[dict], P: Pins, pp: dict, spec) -> tuple[str, str]:
    by = {s["block"]: s for s in subs}
    devs = [p for s in subs for p in s["parts"]]
    has = lambda w: any(w in (p["id"] + " " + p["name"]).lower() for p in devs)
    board = (pp.get("board") or "").lower()
    esp32 = "esp32" in board
    inc, libs, glob, setup, loop, show, funcs = ["Arduino.h", "Wire.h"], [], [], [], [], [], []
    cmds: list[str] = []                       # branches of command(): "NAME value" from the serial monitor or web
    interval = spec.value("interval_s")
    wifi = (spec.has("wifi") or spec.has("app")) and esp32
    serve = wifi and not interval              # a page on the network to drive it from a phone
    # buttons: each feature below takes the ones it needs, in order
    btn_pins = P.of("user_input", bus="GPIO")                 # push buttons, and a joystick's push switch
    for i, bp in enumerate(btn_pins):
        glob.append(f"const int BTN{i + 1} = {bp};")
        setup.append(f"pinMode(BTN{i + 1}, INPUT_PULLUP);")
    free_btn = list(range(1, len(btn_pins) + 1))
    # a joystick's two analog axes: read centred, with a dead zone, so a stick at rest moves nothing
    joy = P.of("user_input", bus="ADC")
    if len(joy) >= 2:
        mid = 2048 if esp32 else 512                          # half the ADC's range (12-bit ESP32, 10-bit Arduino)
        glob += [f"const int JOY_X = {joy[0]}, JOY_Y = {joy[1]};",
                 f"const int JOY_MID = {mid}, JOY_DEAD = {mid // 6};   // set: the dead zone round the centre"]
        loop += ["int jx = analogRead(JOY_X) - JOY_MID, jy = analogRead(JOY_Y) - JOY_MID;   // -mid to +mid",
                 "if (abs(jx) < JOY_DEAD) jx = 0;", "if (abs(jy) < JOY_DEAD) jy = 0;"]

    def take(k: int) -> list[int]:
        if len(free_btn) < k:
            return []
        got = free_btn[:k]
        del free_btn[:k]
        return got

    # a macro pad or keyboard on a board with native USB: every key types a shortcut on the computer it plugs into
    if free_btn and _hid(spec.request, board):
        keys = take(len(free_btn))
        if esp32:                                  # ESP32-S2/S3: the core's own USB keyboard
            inc += ["USB.h", "USBHIDKeyboard.h"]
            glob.append("USBHIDKeyboard Keyboard;")
            setup += ["Keyboard.begin();", "USB.begin();"]
        else:
            inc.append("Keyboard.h"); libs.append("Keyboard")
            setup.append("Keyboard.begin();")
        for k, b in enumerate(keys):
            combo, what = HID_KEYS[k] if k < len(HID_KEYS) else ((f"KEY_F{13 + k - len(HID_KEYS)}",),
                                                                  f"F{13 + k - len(HID_KEYS)}")
            press = " ".join(f"Keyboard.press({c});" for c in combo)
            loop.append(f"if (digitalRead(BTN{b}) == LOW) {{ {press} delay(30); Keyboard.releaseAll(); "
                        f"while (digitalRead(BTN{b}) == LOW) delay(5); delay(20); }}   // set: key {b} types {what}")

    stepper = None
    if P.has("IN1", "28byj") or P.has("IN1", "uln2003") or has("28byj") or has("uln2003"):
        stepper = "half4"
        inc.append("AccelStepper.h"); libs.append("AccelStepper")
        glob.append(f"AccelStepper motor(AccelStepper::HALF4WIRE, {P.one('IN1')}, {P.one('IN3')}, {P.one('IN2')}, "
                    f"{P.one('IN4')});")
        setup += ["motor.setMaxSpeed(500);", "motor.setAcceleration(200);"]
    elif len([r for r in P.rows if r["signal"] == "STEP"]) > 1:
        stepper = "multi"                       # one driver per axis: a plotter, a CNC
        idx = {s: [i for i, r in enumerate(P.rows) if r["signal"] == s] for s in ("STEP", "DIR", "EN")}
        P.used.update(idx["STEP"] + idx["DIR"] + idx["EN"])
        pin_ = lambda s, k: str(P.rows[idx[s][k]]["pin"]) if k < len(idx[s]) else "0 /* set */"
        n_ax = len(idx["STEP"])
        inc.append("AccelStepper.h"); libs.append("AccelStepper")
        glob += [f"const int AXES = {n_ax};",
                 "AccelStepper axis[AXES] = {" + ", ".join(f"AccelStepper(AccelStepper::DRIVER, {pin_('STEP', k)}, "
                                                          f"{pin_('DIR', k)})" for k in range(n_ax)) + "};",
                 "const int EN_PIN[AXES] = {" + ", ".join(pin_("EN", k) for k in range(n_ax)) + "};"]
        setup.append("for (int i = 0; i < AXES; i++) { pinMode(EN_PIN[i], OUTPUT); digitalWrite(EN_PIN[i], LOW); "
                     "axis[i].setMaxSpeed(800); axis[i].setAcceleration(400); }   // drivers on")
    elif has("a4988") or has("tmc2209") or has("tmc2208") or has("drv8825") or P.has("STEP"):
        stepper = "driver"
        inc.append("AccelStepper.h"); libs.append("AccelStepper")
        glob += [f"AccelStepper motor(AccelStepper::DRIVER, {P.one('STEP')}, {P.one('DIR')});",
                 f"const int EN_PIN = {P.one('EN')};"]
        setup += ["pinMode(EN_PIN, OUTPUT);", "digitalWrite(EN_PIN, LOW);  // driver on",
                  "motor.setMaxSpeed(800);      // steps per second: set from the travel speed in the report",
                  "motor.setAcceleration(400);"]
    # ---- sensors
    if has("bme280"):
        P.dev("bme280")
        inc.append("Adafruit_BME280.h"); libs.append("Adafruit BME280 Library")
        glob.append("Adafruit_BME280 bme;")
        setup.append('if (!bme.begin(0x76) && !bme.begin(0x77)) Serial.println("BME280 not found");')
        loop += ["float tC = bme.readTemperature();", "float rh = bme.readHumidity();",
                 "float hPa = bme.readPressure() / 100.0F;"]
        show += [("tC", "C"), ("rh", "%RH"), ("hPa", "hPa")]
    elif has("sht4"):
        P.dev("sht4")
        inc.append("Adafruit_SHT4x.h"); libs.append("Adafruit SHT4x Library")
        glob.append("Adafruit_SHT4x sht4;")
        setup.append('if (!sht4.begin()) Serial.println("SHT4x not found");')
        loop += ["sensors_event_t hum, temp;", "sht4.getEvent(&hum, &temp);", "float tC = temp.temperature;",
                 "float rh = hum.relative_humidity;"]
        show += [("tC", "C"), ("rh", "%RH")]
    elif has("dht22") or has("dht11") or has("am2302"):
        kind = "DHT11" if has("dht11") else "DHT22"
        dpin = P.of("sensing", dev=r"dht|am2302")
        dpin = dpin[0] if dpin else P.one("", "dht")
        inc.append("DHT.h"); libs.append("DHT sensor library")
        glob.append(f"DHT dht({dpin}, {kind});")
        setup.append("dht.begin();")
        loop += ["float tC = dht.readTemperature();", "float rh = dht.readHumidity();"]
        show += [("tC", "C"), ("rh", "%RH")]
    if "weighing" in by or has("hx711"):
        inc.append("HX711.h"); libs.append("HX711 (Bogdan Necula)")
        glob += ["HX711 scale;", "float CAL = 420.0;   // set: put a known weight on, CAL = reading / grams"]
        setup += [f"scale.begin({P.one('DOUT', block='weighing' if 'weighing' in by else None)}, "
                  f"{P.one('SCK', block='weighing' if 'weighing' in by else None)});", "scale.set_scale(CAL);",
                  "scale.tare();"]
        loop.append("float grams = scale.get_units(5);")
        show.append(("grams", "g"))
        tare = take(1)
        if tare:
            loop.insert(0, f"if (digitalRead(BTN{tare[0]}) == LOW) {{ scale.tare(); delay(300); }}   // tare")
    if has("vl53l0x"):
        P.dev("vl53l0x")
        inc.append("Adafruit_VL53L0X.h"); libs.append("Adafruit_VL53L0X")
        glob.append("Adafruit_VL53L0X lox;")
        setup.append('if (!lox.begin()) Serial.println("VL53L0X not found");')
        loop += ["VL53L0X_RangingMeasurementData_t m;", "lox.rangingTest(&m, false);", "float mm = m.RangeMilliMeter;"]
        show.append(("mm", "mm"))
    elif P.has("TRIG") or has("hc-sr04"):
        trig = P.one("TRIG") if P.has("TRIG") else P.one("signal 1", "hc-sr04")
        echo = P.one("ECHO") if P.has("ECHO") else P.one("signal 2", "hc-sr04")
        glob += [f"const int TRIG = {trig};", f"const int ECHO = {echo};"]
        setup += ["pinMode(TRIG, OUTPUT);", "pinMode(ECHO, INPUT);"]
        loop += ["digitalWrite(TRIG, LOW); delayMicroseconds(2); digitalWrite(TRIG, HIGH); delayMicroseconds(10);",
                 "digitalWrite(TRIG, LOW);", "float mm = pulseIn(ECHO, HIGH, 30000) * 0.343 / 2.0;"]
        show.append(("mm", "mm"))
    pir = [r for r in P.rows if r.get("block") == "sensing" and re.search(r"\bpir\b|motion", r["device"], re.I)]
    if pir:
        glob.append(f"const int PIR = {P.of('sensing', dev=r'pir|motion')[0]};")
        setup.append("pinMode(PIR, INPUT);")
        loop.append("float motion = digitalRead(PIR);")
        show.append(("motion", "(1 = motion)"))
    soil = P.of("sensing", dev=r"soil|moisture", bus="ADC")
    if soil:
        glob.append(f"const int NSOIL = {len(soil)};")
        glob.append("const int SOIL[NSOIL] = {" + ", ".join(soil) + "};")
        loop.append("float soil = analogRead(SOIL[0]);   // dry reads high on a capacitive probe: calibrate in water")
        show.append(("soil", "raw"))
        if len(soil) > 1 and "fluid_pump" not in by:          # no pump reads them one by one: show each
            for i in range(1, len(soil)):
                loop.append(f"float soil{i + 1} = analogRead(SOIL[{i}]);")
                show.append((f"soil{i + 1}", "raw"))
    clock = has("ds3231") or "timekeeping" in by           # its pins count as used where the firmware reads it
    if clock:
        inc.append("RTClib.h"); libs.append("RTClib")
        glob.append("RTC_DS3231 rtc;")
        setup.append('if (!rtc.begin()) Serial.println("DS3231 not found");')
    has_temp = any(v == "tC" for v, _ in show)
    if has("ds18b20") and not has_temp:
        inc += ["OneWire.h", "DallasTemperature.h"]; libs += ["OneWire", "DallasTemperature"]
        glob += [f"OneWire oneWire({P.one('', 'ds18b20')});", "DallasTemperature probe(&oneWire);"]
        setup.append("probe.begin();")
        loop += ["probe.requestTemperatures();", "float tC = probe.getTempCByIndex(0);"]
        show.append(("tC", "C"))
        has_temp = True
    for rx, lib, inc_, glob_, setup_, loop_, show_ in I2C_SENSORS:
        if not any(re.search(rx, str(r["device"]), re.I) for r in P.rows):
            continue
        if any(v == s for v, _ in show for s, _ in show_):
            continue                                       # a reading another sensor already gives: left unread
        P.dev(rx)
        inc += inc_; libs.append(lib); glob += glob_; setup += setup_; loop += loop_; show += show_
    # a door contact: a magnetic reed switch to ground on a pulled-up input, closed (LOW) while the magnet is near
    reed = [i for i in P.unused("sensing") if P.rows[i].get("bus") == "GPIO" and re.search(
        r"\breed\b|door (?:contact|sensor)|magnetic (?:door|window|contact|switch)|\bmc-?3[18]\b",
        str(P.rows[i]["device"]), re.I)]
    doors = []
    for k, i in enumerate(reed):
        P.used.add(i)
        nm, v = ("DOOR", "doorOpen") if len(reed) == 1 else (f"DOOR{k + 1}", f"door{k + 1}Open")
        doors.append(v)
        glob.append(f"const int {nm} = {P.rows[i]['pin']};   // {_txt(P.rows[i]['device'], 50)}: reed to GND")
        setup.append(f"pinMode({nm}, INPUT_PULLUP);")
        loop += [f"float {v} = digitalRead({nm}) == HIGH;   // the magnet is away: open",
                 f"{{ static float was = -1; if ({v} != was) {{ Serial.println({v} ? \"{nm.lower()} open\" : "
                 f"\"{nm.lower()} closed\"); was = {v}; }} }}"]
        show.append((v, "(1 = open)"))
    # a hall sensor counting a wheel's magnet: speed from the time between passes, distance from their count
    hall = next((i for i in P.unused("sensing") if P.rows[i].get("bus") == "GPIO" and re.search(
        r"\bhall\b|a3144|ky-?003|us5881|\b44e\b", str(P.rows[i]["device"]), re.I)), None)
    if hall is not None:
        P.used.add(hall)
        turns = bool(re.search(r"\brpm\b|tachometer|cadence|\bfan speed|motor speed", spec.request.lower()))
        glob += [f"const int HALL = {P.rows[hall]['pin']};   // {_txt(P.rows[hall]['device'], 50)}: one magnet "
                 "passes it each turn",
                 ("const float WHEEL_MM = 377;   // set: the circle the cup centres travel in mm (60 mm arms: 377)"
                  if re.search(r"\bwind\b|\banemometer\b", spec.request.lower()) else
                  "const float WHEEL_MM = 2105;   // set: the wheel's rolling circumference in mm (700x25c: 2105, "
                  "26 x 2.1 in: 2070)"),
                 "volatile unsigned long pulses = 0, lastUs = 0, periodUs = 0;"]
        funcs.append("void onPulse() {   // each pass of the magnet; passes closer than 20 ms apart are a bounce\n"
                     "  unsigned long t = micros();\n"
                     "  if (t - lastUs > 20000UL) { periodUs = t - lastUs; lastUs = t; pulses++; }\n}")
        setup += ["pinMode(HALL, INPUT_PULLUP);",
                  "#ifdef NOT_AN_INTERRUPT\n  if (digitalPinToInterrupt(HALL) == NOT_AN_INTERRUPT) "
                  "Serial.println(\"the hall sensor needs an interrupt pin (2 or 3 on an Uno or Nano)\");\n  #endif",
                  "attachInterrupt(digitalPinToInterrupt(HALL), onPulse, FALLING);"]
        loop += ["noInterrupts(); unsigned long per = periodUs, last = lastUs, n = pulses; interrupts();",
                 "bool moving = per && micros() - last < 3000000UL;   // no pass for 3 s: stopped",
                 "float rpm = moving ? 60e6 / per : 0;"]
        wind = bool(re.search(r"\bwind\b|\banemometer\b", spec.request.lower()))
        if turns:
            show.append(("rpm", "rpm"))
        elif wind:
            # a cup anemometer: the cups' circle turns at about a third of the wind's speed
            glob.append("const float WIND_FACTOR = 3.0;   // set: wind speed over cup speed (calibrate against a "
                        "known wind, e.g. a car at a steady speed on a still day)")
            loop.append("float windKmh = moving ? WHEEL_MM / per * 3600.0 * WIND_FACTOR : 0;   // WHEEL_MM: the "
                        "circle the cup centres travel")
            show.append(("windKmh", "km/h wind"))
        else:
            loop += ["float kmh = moving ? WHEEL_MM / per * 3600.0 : 0;   // 1 mm per microsecond is 3600 km/h",
                     "float km = n * WHEEL_MM / 1e6;   // distance since power-on"]
            show += [("kmh", "km/h"), ("km", "km")]
    # a GPS receiver on a serial port (NEO-6M class, NMEA at 9600 baud): position, speed and satellites in view
    if P.has("TX", block="navigation"):
        tx, rx = P.one("TX", block="navigation"), P.one("RX", block="navigation")
        inc.append("TinyGPSPlus.h"); libs.append("TinyGPSPlus")
        if esp32:
            glob.append("HardwareSerial gpsSerial(2);")
            setup.append(f"gpsSerial.begin(9600, SERIAL_8N1, {tx}, {rx});   // the receiver's TX to our RX and back")
        else:
            inc.append("SoftwareSerial.h")
            glob.append(f"SoftwareSerial gpsSerial({tx}, {rx});   // the receiver's TX to our RX and back")
            setup.append("gpsSerial.begin(9600);")
        glob.append("TinyGPSPlus gps;")
        loop += ["{ unsigned long t0 = millis(); while (millis() - t0 < 1000) while (gpsSerial.available()) "
                 "gps.encode(gpsSerial.read()); }   // a second of NMEA sentences (it sends once a second)",
                 "float lat = gps.location.isValid() ? gps.location.lat() : 0;   // 0 until it has a fix (a minute "
                 "or more outdoors, first time)",
                 "float lon = gps.location.isValid() ? gps.location.lng() : 0;",
                 "float gpsKmh = gps.speed.isValid() ? gps.speed.kmph() : 0;",
                 "float sats = gps.satellites.value();"]
        show += [("lat", "deg"), ("lon", "deg"), ("gpsKmh", "km/h"), ("sats", "satellites")]
    # an MH-Z19 CO2 sensor on a serial port: its TX to our RX and back, 9600 baud
    if P.has("TX", "z19", block="sensing") and not any(v == "co2" for v, _ in show):
        tx, rx = P.one("TX", "z19", block="sensing"), P.one("RX", "z19", block="sensing")
        inc.append("MHZ19.h"); libs.append("MH-Z19")
        if esp32:
            glob.append("HardwareSerial co2Serial(1);")
            setup.append(f"co2Serial.begin(9600, SERIAL_8N1, {tx}, {rx});   // the sensor's TX to our RX and back")
        else:
            inc.append("SoftwareSerial.h")
            glob.append(f"SoftwareSerial co2Serial({tx}, {rx});   // the sensor's TX to our RX and back")
            setup.append("co2Serial.begin(9600);")
        glob.append("MHZ19 mhz;")
        setup += ["mhz.begin(co2Serial);", "mhz.autoCalibration(true);   // set: false indoors where it never sees "
                                           "fresh air"]
        loop.append("float co2 = mhz.getCO2();   // ppm: outdoor air is about 420; it warms up for 3 minutes")
        show.append(("co2", "ppm"))
    # an I2C sensor board no pattern above knows (a BMI160, an ENS160): find it on the bus and read its raw bytes, so
    # the wired part reports something; the part's own library replaces this ('set')
    other_i2c = [i for i in P.unused("sensing") if str(P.rows[i].get("bus", "")).upper().startswith("I2C")]
    if other_i2c:
        names = list(dict.fromkeys(_txt(P.rows[i]["device"], 40) for i in other_i2c))
        for i in other_i2c:
            P.used.add(i)
        known = (["0x3C"] if _display_kind(devs)[0] in ("ssd1306", "sh1106") else []) + \
            (["0x27"] if _display_kind(devs)[0] == "lcd" else []) + (["0x68"] if has("ds3231") else [])
        skip = "".join(f" && a != {k}" for k in known)
        glob += [f"uint8_t SENSOR_ADDR = 0;   // {', '.join(names)}: found on the I2C bus at start-up",
                 "float raw = -1;   // set: read the sensor with its own library (the part's page names it)"]
        setup += [f"for (uint8_t a = 8; a < 120 && !SENSOR_ADDR; a++) {{ Wire.beginTransmission(a); "
                  f"if (Wire.endTransmission() == 0{skip}) SENSOR_ADDR = a; }}",
                  'Serial.print("sensor at I2C address 0x"); Serial.println(SENSOR_ADDR, HEX);']
        loop.append("if (SENSOR_ADDR) { Wire.requestFrom((int)SENSOR_ADDR, 2); if (Wire.available() >= 2) "
                    "{ int hi = Wire.read(); raw = (hi << 8) | Wire.read(); } }   // two raw bytes")
        show.append(("raw", "raw"))
    # a microphone board's analog output: the loudness is how far the signal swings over a short window (its
    # peak-to-peak), not one sample
    mic = next((i for i in P.unused("sensing") if P.rows[i].get("bus") == "ADC" and re.search(
        r"microphone|sound|ky-?0?3[78]|max4466|max9814", str(P.rows[i]["device"]), re.I)), None)
    if mic is not None:
        P.used.add(mic)
        glob.append(f"const int MIC = {P.rows[mic]['pin']};   // {_txt(P.rows[mic]['device'], 50)}: analog out")
        funcs.append("float loudness() {   // the signal's peak-to-peak over 30 ms: louder sound, bigger swing\n"
                     "  int lo = 4095, hi = 0;\n  unsigned long t0 = millis();\n"
                     "  while (millis() - t0 < 30) { int v = analogRead(MIC); lo = min(lo, v); hi = max(hi, v); }\n"
                     "  return hi - lo;\n}")
        loop.append("float loud = loudness();")
        show.append(("loud", "p-p"))
    has_temp = any(v == "tC" for v, _ in show)
    digital_in: list[str] = []
    # any other sensor pin: read it and print it, so every wired sensor reports
    for k, i in enumerate(P.unused("sensing")):
        r = P.rows[i]
        if r.get("bus") not in ("ADC", "GPIO", "PWM"):
            continue
        if "wheel_drive" in by and re.search(r"reflectance|\bline\b|tcrt", str(r["device"]), re.I):
            continue                       # the line follower below steers by it
        P.used.add(i)
        v = f"in{k + 1}"
        dev = str(r["device"])
        if re.search(r"\bldr\b|photo-?resistor|photocell|light (?:sensor|dependent)|ky-?018", dev, re.I) and \
                not any(x == "light" for x, _ in show):
            v = "light"                    # a light reading the behaviours below look for (a beam on a sensor)
        elif re.search(r"vibration|\btilt\b|sw-?4\d\d|shake|ball switch", dev, re.I) and \
                not any(x == "shake" for x, _ in show):
            v = "shake"                    # a vibration or tilt switch: it changes state when shaken
        elif re.search(r"\bmq-?3\b|alcohol", dev, re.I) and r.get("bus") == "ADC" and \
                not any(x == "alcohol" for x, _ in show):
            v = "alcohol"                  # an MQ-3's heater needs a minute or two before its reading settles
            glob.append("// set: an MQ-3 reads higher with more alcohol; note its reading in clean air after a "
                        "2-minute warm-up and compare a breath against it")
        glob.append(f"const int IN{k + 1}_PIN = {r['pin']};   // {_txt(r['device'], 50)}: {_txt(r['signal'], 20)}")
        if r.get("bus") == "ADC":
            loop.append(f"float {v} = analogRead(IN{k + 1}_PIN);")
        else:
            setup.append(f"pinMode(IN{k + 1}_PIN, INPUT);")
            loop.append(f"float {v} = digitalRead(IN{k + 1}_PIN);")
            digital_in.append(v)           # an on-off input: an IR beam or obstacle board reads LOW when blocked
        show.append((v, "raw"))
    # ---- display
    dk, disp = _display_kind(devs)
    if dk:
        P.of("display")
        if dk == "sh1106":
            inc += ["Adafruit_GFX.h", "Adafruit_SH110X.h"]; libs.append("Adafruit SH110X")
            glob.append("Adafruit_SH1106G oled(128, 64, &Wire, -1);")
            setup += ["oled.begin(0x3C, true);", "oled.setTextColor(SH110X_WHITE);"]
        elif dk == "ssd1306":
            inc += ["Adafruit_GFX.h", "Adafruit_SSD1306.h"]; libs.append("Adafruit SSD1306")
            glob.append("Adafruit_SSD1306 oled(128, 64, &Wire, -1);")
            setup += ['if (!oled.begin(SSD1306_SWITCHCAPVCC, 0x3C)) Serial.println("display not found");',
                      "oled.setTextColor(SSD1306_WHITE);"]
        else:
            inc.append("LiquidCrystal_I2C.h"); libs.append("LiquidCrystal I2C (Frank de Brabander)")
            glob.append("LiquidCrystal_I2C lcd(0x27, 16, 2);   // set: 0x20 to 0x27 on the backpack's jumpers")
            setup += ["lcd.init();", "lcd.backlight();"]
    # ---- outputs with their own behaviour
    if "heater" in by and P.has(block="heater"):
        hold = by["heater"]["numbers"].get("hold_temp_c", 60)
        glob += [f"const int HEAT = {P.of('heater')[0]};", f"float SET_C = {hold:g};   // set: the temperature to hold"]
        setup += ["pinMode(HEAT, OUTPUT);", "digitalWrite(HEAT, LOW);"]
        loop.append("if (tC < SET_C - 1.0) digitalWrite(HEAT, HIGH); else if (tC > SET_C + 1.0) digitalWrite(HEAT, LOW);"
                    "   // on-off control with a 2 degC band" if has_temp else
                    "digitalWrite(HEAT, HIGH);   // no temperature sensor read: add one before leaving it on")
    pumps = P.of("fluid_pump") if "fluid_pump" in by else []
    if pumps:
        # the run time the pump sizer worked out (its dose at the pump's stated flow), else a starting value to set
        run_ms = (by["fluid_pump"].get("numbers") or {}).get("run_ms")
        water = (f"const unsigned long WATER_MS = {int(round(run_ms))};   // each pump's dose at its stated flow "
                 "(the report's pump sizing); adjust after a test run" if isinstance(run_ms, (int, float)) and
                 run_ms > 0 else "const unsigned long WATER_MS = 3000;   // set: how long each pump runs per watering")
        glob += [f"const int NPUMP = {len(pumps)};", "const int PUMP[NPUMP] = {" + ", ".join(pumps) + "};", water]
        if soil:
            glob.append(f"int DRY = {2400 if esp32 else 500};   // set: the soil reading when it needs water (read it "
                        f"in dry soil; 0-{4095 if esp32 else 1023} on this board)")
        setup.append("for (int i = 0; i < NPUMP; i++) { pinMode(PUMP[i], OUTPUT); digitalWrite(PUMP[i], LOW); }")
        funcs.append("void runPump(int i, unsigned long ms) { digitalWrite(PUMP[i], HIGH); delay(ms); "
                     "digitalWrite(PUMP[i], LOW); }")
        cmds.append('if (name.startsWith("PUMP")) { int i = name.length() > 4 ? name.substring(4).toInt() - 1 : 0; '
                    'if (i >= 0 && i < NPUMP) runPump(i, arg.toInt() > 0 ? arg.toInt() : WATER_MS); }   '
                    '// PUMP2 1500: pump 2 for 1.5 s')
        if soil:
            loop.append("for (int i = 0; i < NPUMP; i++) {   // each pump waters the pot its own probe sits in")
            loop.append("  int s = analogRead(SOIL[i < NSOIL ? i : NSOIL - 1]);")
            loop.append('  Serial.print("pot "); Serial.print(i + 1); Serial.print(": "); Serial.println(s);')
            loop.append("  if (s > DRY) runPump(i, WATER_MS);")
            loop.append("}")
            loop.append("delay(60000);   // let the water soak in for a minute before reading again")
        elif _event(show, digital_in, spec.request) and re.search(
                r"\bdispens\w*|\bsanitiz\w*|\bsoap\b|\bhands?\b|\btouch-?less\b|\bwav\w*", spec.request.lower()):
            # a touchless dispenser: one dose each time a hand comes under the nozzle
            cond, decl = _event(show, digital_in, spec.request)
            if decl:
                _declare(glob, decl.replace("NEAR_MM = 300", "NEAR_MM = 120"))
            glob.append("const unsigned long DOSE_MS = 400;   // set: how long the pump runs for one dose")
            loop.append(f"{{ static bool was = false; bool now = {cond}; if (now && !was) runPump(0, DOSE_MS); "
                        "was = now; }   // a hand under the nozzle: one dose")
        else:
            pb = take(len(pumps)) or take(1)
            if len(pb) == len(pumps):
                loop += [f"if (digitalRead(BTN{b}) == LOW) runPump({i}, WATER_MS);   // button {b}: pump {i + 1}"
                         for i, b in enumerate(pb)]
            elif pb:
                loop.append(f"if (digitalRead(BTN{pb[0]}) == LOW) for (int i = 0; i < NPUMP; i++) runPump(i, WATER_MS);"
                            "   // every pump in turn")
            elif re.search(r"\bwater(?:s|ing)?\b|\bplants?\b|\bgarden|\birrigat", spec.request.lower()):
                loop += ["for (int i = 0; i < NPUMP; i++) runPump(i, WATER_MS);",
                         "delay(3600000UL);   // once an hour: set the schedule"]
    if "fan" in by and P.has(block="fan"):
        lv = take(2)
        glob += [f"const int FAN = {P.of('fan')[0]};", "int level = 128;   // 0 to 255"]
        setup.append("pinMode(FAN, OUTPUT);")
        if lv:
            loop.append(f"if (digitalRead(BTN{lv[0]}) == LOW) level = min(255, level + 32); "
                        f"if (digitalRead(BTN{lv[1]}) == LOW) level = max(0, level - 32);   // faster / slower")
        elif has_temp:
            loop.append("level = tC > 28 ? 255 : tC > 24 ? 128 : 0;   // set: the temperatures it speeds up at")
        loop += ["analogWrite(FAN, level);", "delay(150);   // button repeat rate"]
    laser = any(r.get("block") == "illumination" and re.search(r"laser|ky-?008", str(r["device"]), re.I)
                for r in P.rows)
    light = P.of("illumination")
    if light:
        n_led = int(next((s["numbers"]["led_count"] for s in subs if s["numbers"].get("led_count")), 8))  # lit LEDs
        pixel = has("neopixel") or has("ws2812") or has("sk6812") or has("addressable")
        if pixel:
            inc.append("Adafruit_NeoPixel.h"); libs.append("Adafruit NeoPixel")
            glob.append(f"Adafruit_NeoPixel leds({n_led}, {light[0]}, NEO_GRB + NEO_KHZ800);")
            setup += ["leds.begin();", "leds.fill(leds.Color(255, 255, 255));", "leds.show();"]
        else:
            glob.append("const int LIGHT[] = {" + ", ".join(light) + "};")
            setup.append(f"for (int i = 0; i < {len(light)}; i++) pinMode(LIGHT[i], OUTPUT);")
        lv = [] if laser else take(2)
        grow = bool(re.search(r"\bgrow|plant|seedling|herb|succulent", spec.request.lower()))
        glob.append("int bright = 255;   // the laser module: on full (it has its own current limit)" if laser else
                    "int bright = 255;   // brightness 0 to 255: full, the level the light was sized for" if grow
                    else "int bright = 128;   // brightness 0 to 255")
        lit = "bright"
        if clock:                      # a clock: the light keeps a daily on/off window
            on_h, off_h = _light_hours(spec.request, grow)
            sized = next((s["numbers"] for s in subs if s.get("block") == "illumination"
                          and s.get("numbers", {}).get("light_hours")), None)
            if sized and not re.search(r"\d ?(?:am|pm|a\.m\.|p\.m\.)|\bhours? (?:a|per) day", spec.request.lower()):
                on_h = int(sized.get("light_on_h", on_h)) % 24   # the sizer's photoperiod, unless the request says
                off_h = int(on_h + sized["light_hours"]) % 24
            glob += [f"int LIGHT_ON_H = {on_h}, LIGHT_OFF_H = {off_h};   // set: the hours it switches on and off",
                     "bool lightOn = true;"]
            loop.append("{ int h = rtc.now().hour(); lightOn = LIGHT_ON_H <= LIGHT_OFF_H ? (h >= LIGHT_ON_H && "
                        "h < LIGHT_OFF_H) : (h >= LIGHT_ON_H || h < LIGHT_OFF_H); }   // on between the two hours")
            lit = "(lightOn ? bright : 0)"
        rq = spec.request.lower()
        crossing = "positioner" in by and bool(re.search(r"\b(?:railway|railroad|level|train) crossing\b|"
                                                         r"\bcrossing gate\b", rq))
        colour = "leds.Color(255, 255, 255)"
        if crossing:                   # the crossing's warning lights flash red while its barrier is down
            glob.append("bool crossing = false;   // the barrier is down")
            lit = f"(crossing && (millis() / 500) % 2 ? {lit} : 0)"
            colour = "leds.Color(255, 0, 0)"
        elif re.search(r"\bflash\w*|\bblink\w*|\bstrob\w*", rq):
            lit = f"((millis() / 500) % 2 ? {lit} : 0)"     # on and off each half second
        if lv:
            loop.append(f"if (digitalRead(BTN{lv[0]}) == LOW) bright = min(255, bright + 32); "
                        f"if (digitalRead(BTN{lv[1]}) == LOW) bright = max(0, bright - 32);   // brighter / dimmer")
        elif pir and not any(b in by for b in SWITCH_OUT if b != "alert"):
            loop.append("bright = motion > 0 ? 255 : 0;   // on while someone is there")
        sound = any(v == "loud" for v, _ in show)
        if sound:
            glob.append("float QUIET = 20, LOUD = 400;   // set: the loudness of the room when quiet and at its loudest")
            loop.append("float amt = constrain((loud - QUIET) / (LOUD - QUIET), 0.0, 1.0);   // 0 quiet to 1 loud")
        if pixel and sound:
            # a level meter: as many pixels lit as the sound is loud, green at the bottom to red at the top
            loop += ["int lit = round(amt * leds.numPixels());",
                     "for (int i = 0; i < (int)leds.numPixels(); i++) leds.setPixelColor(i, i < lit ? "
                     "leds.Color(255 * i / leds.numPixels(), 255 - 255 * i / leds.numPixels(), 0) : 0);",
                     f"leds.setBrightness({lit});", "leds.show();"]
        elif pixel:
            loop += [f"leds.setBrightness({lit});", f"leds.fill({colour});", "leds.show();"]
        elif sound:
            loop.append(f"for (int i = 0; i < {len(light)}; i++) analogWrite(LIGHT[i], (int)(amt * {lit}));"
                        "   // brighter as it gets louder")
        else:
            loop.append(f"for (int i = 0; i < {len(light)}; i++) analogWrite(LIGHT[i], {lit});")
        if not sound:                  # a sound meter redraws every loudness window; a lamp only needs a key repeat
            loop.append("delay(150);")
        cmds.append('if (name == "LIGHT") bright = constrain(arg.toInt(), 0, 255);')
    if "wheel_drive" in by and P.has("IN1", block="wheel_drive"):
        glob += [f"const int IN1 = {P.one('IN1', block='wheel_drive')}, IN2 = {P.one('IN2', block='wheel_drive')}, "
                 f"IN3 = {P.one('IN3', block='wheel_drive')}, IN4 = {P.one('IN4', block='wheel_drive')};"]
        funcs += ["void drive(int left, int right) {   // -255 to 255 per side",
                  "  analogWrite(IN1, left > 0 ? left : 0); analogWrite(IN2, left < 0 ? -left : 0);",
                  "  analogWrite(IN3, right > 0 ? right : 0); analogWrite(IN4, right < 0 ? -right : 0);", "}"]
        setup += ["pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);"]
        # driven from a phone, Bluetooth or the serial monitor: "DRIVE left right" (-255 to 255); it stops when the
        # commands stop, so a dropped link never leaves it running
        glob.append("unsigned long lastDrive = 0;")
        cmds.append('if (name == "DRIVE") { int sp = arg.indexOf(\' \'); int l = arg.toInt(); int r = sp < 0 ? l : '
                    'arg.substring(sp + 1).toInt(); drive(constrain(l, -255, 255), constrain(r, -255, 255)); '
                    'lastDrive = millis(); }')
        remote = spec.has("bluetooth") or spec.has("wifi") or spec.has("app") or \
            bool(re.search(r"\b(?:phone|bluetooth|app|remote(?:ly)?)\b", spec.request.lower()))
        line = [r for r in P.rows if r.get("block") == "sensing" and re.search(r"reflectance|line", r["device"], re.I)]
        if remote and len(joy) < 2 and not line:
            loop.append("if (lastDrive && millis() - lastDrive > 1000) { drive(0, 0); lastDrive = 0; }   // no command "
                        "for a second: stop")
        elif len(joy) >= 2:
            # the stick drives it: up-down is speed, left-right turns (each side gets the speed plus or minus the turn)
            loop += ["{ int sp = map(jy, -JOY_MID, JOY_MID, -255, 255), tu = map(jx, -JOY_MID, JOY_MID, -255, 255);",
                     "  drive(constrain(sp + tu, -255, 255), constrain(sp - tu, -255, 255)); }   // the stick drives it"]
            bb = take(1)
            if bb:
                loop.append(f"if (digitalRead(BTN{bb[0]}) == LOW) drive(0, 0);   // press the stick: stop")
            joy = []
        elif line:
            P.dev(r"reflectance|line")
            glob.append(f"const int LINE = {line[0]['pin']};")
            setup.append("pinMode(LINE, INPUT);")
            loop.append("if (digitalRead(LINE)) drive(160, 60); else drive(60, 160);   // edge-follow the line")
        elif any(v == "pitch" for v, _ in show):
            glob += ["float KP = 25, KD = 0.8;   // set: tune on the bench, KP first, then KD to stop the wobble",
                     "float UPRIGHT = 0;   // set: the pitch reading when it balances by hand"]
            loop.append("{ int u = constrain((int)(KP * (pitch - UPRIGHT) + KD * rate), -255, 255); drive(u, u); }"
                        "   // drive the wheels under the fall")
        elif any(v == "mm" for v, _ in show):
            loop.append("if (mm > 0 && mm < 200) drive(-150, 150); else drive(180, 180);   // turn away from obstacles")
        else:
            loop.append("drive(180, 180);")
    if stepper and "rotary_axis" in by:
        steps = by["rotary_axis"]["numbers"].get("steps_per_rev") or 2048
        deg = by["rotary_axis"]["numbers"].get("view_step_deg") or 10
        glob.append(f"const long STEPS_PER_REV = {int(float(steps) * (2 if stepper == 'half4' else 1))};"
                    "   // half steps on a 28BYJ-48")
        t = spec.request.lower()
        if re.search(r"\bfeed\w*|\bdispens\w*|\bpills?\b|\btreats?\b|\bkibble\b|\bvend\w*|\bcandy\b|\bgumballs?\b|"
                     r"\bsweets?\b", t):
            # a feeder's wheel of compartments: one compartment's turn drops one portion
            glob.append("const int PORTIONS = 8;   // set: the compartments round the wheel")
            funcs.append("void feed() { motor.move(STEPS_PER_REV / PORTIONS); motor.runToPosition(); "
                         "Serial.println(\"fed\"); }   // one portion")
            ev = _event(show, digital_in, t)
            if ev and re.search(r"\bwhen (?:you|someone|a hand|i|it sees)\b|\bwav\w*|\bhands?\b|\bcoins?\b|\bslot\b|"
                                r"\bvend\w*", t):
                # it gives one when something arrives: a coin through the slot, a hand waved in front of it
                cond, decl = ev
                if decl:
                    _declare(glob, decl)
                loop.append(f"{{ static bool was = false; bool now = {cond}; if (now && !was) feed(); was = now; }}"
                            "   // one portion each time")
            elif clock:
                hrs = _feed_hours(t)
                glob.append(f"const int FEED_H[] = {{{', '.join(str(h) for h in hrs)}}};   // set: the hours it feeds")
                loop.append("{ static int last = -1; DateTime now = rtc.now(); if (now.hour() != last) { for (int i = 0; "
                            "i < (int)(sizeof(FEED_H) / sizeof(FEED_H[0])); i++) if (now.hour() == FEED_H[i] && "
                            "now.minute() == 0) { feed(); last = now.hour(); } } }   // on the hour, once")
            else:
                glob.append("const unsigned long FEED_EVERY_MS = 12UL * 3600000UL;   // set: the time between feeds")
                loop.append("{ static unsigned long last = 0; if (millis() - last >= FEED_EVERY_MS) { feed(); "
                            "last = millis(); } }")
            fb = take(1)
            if fb:
                loop.append(f"if (digitalRead(BTN{fb[0]}) == LOW) {{ feed(); delay(500); }}   // feed now")
            cmds.append('if (name == "FEED") feed();')
        elif "imaging" not in by and re.search(r"\bdisplay|\bshowcase|\bproduct|\bphotos?\b|\bvideos?\b|\brotat\w* "
                                               r"(?:stand|platform)|\bspin", t):
            # a display or photo turntable: a slow, steady turn
            glob.append("const float DEG_PER_PASS = 2;   // set: how far each pass turns (speed)")
            loop += ["motor.move((long)(STEPS_PER_REV * DEG_PER_PASS / 360.0));", "motor.runToPosition();"]
        else:
            glob.append(f"const float VIEW_DEG = {deg};")
            funcs.append("void triggerCamera() { /* take the photo here: see the build book's camera step */ }")
            loop += ["motor.move((long)(STEPS_PER_REV * VIEW_DEG / 360.0));", "motor.runToPosition();",
                     "delay(800);   // let the object settle", "triggerCamera();"]
    elif stepper == "multi" and "linear_axis" in by:
        spm = by["linear_axis"]["numbers"].get("steps_per_mm") or 1 / by["linear_axis"]["numbers"]["resolution_mm"]
        glob.append(f"const float STEPS_PER_MM = {spm:g};")
        cmds.append('if (name == "GO") { int s = 0; for (int i = 0; i < AXES; i++) { int e = arg.indexOf(\' \', s); '
                    'float mm = (e < 0 ? arg.substring(s) : arg.substring(s, e)).toFloat(); '
                    'axis[i].moveTo((long)(mm * STEPS_PER_MM)); if (e < 0) break; s = e + 1; } }')
        loop.append("for (int i = 0; i < AXES; i++) axis[i].run();   // GO x y moves there, in mm from home")
    elif stepper and "linear_axis" in by:
        travel = by["linear_axis"]["numbers"].get("travel_mm", 500)
        spm = by["linear_axis"]["numbers"].get("steps_per_mm") or 1 / by["linear_axis"]["numbers"]["resolution_mm"]
        glob.append(f"const long TRAVEL_STEPS = {int(travel * spm)};   // {travel:g} mm at {spm:g} steps per mm")
        if re.search(r"\btime ?-?lapses?\b|\bhyperlapses?\b", spec.request.lower()):
            # a time lapse: the whole travel in one slow, steady move, so every frame steps the view the same
            glob.append("const float LAPSE_MIN = 30;   // set: how many minutes one pass along the rail takes")
            setup += ["motor.setMaxSpeed(TRAVEL_STEPS / (LAPSE_MIN * 60.0));   // steps a second",
                      "motor.setAcceleration(1000);"]
        go = take(1)
        if go:
            loop += [f"if (digitalRead(BTN{go[0]}) == LOW) {{ motor.moveTo(motor.currentPosition() == 0 ? TRAVEL_STEPS"
                     " : 0); delay(300); }   // start a move to the other end"]
        else:
            loop.append("if (motor.distanceToGo() == 0) motor.moveTo(motor.currentPosition() == 0 ? TRAVEL_STEPS : 0);")
        loop.append("motor.run();")
    # ---- audio: a DFPlayer on a serial port
    if "audio" in by and P.has("TX", block="audio"):
        tx, rx = P.one("TX", block="audio"), P.one("RX", block="audio")
        inc.append("DFRobotDFPlayerMini.h"); libs.append("DFRobotDFPlayerMini")
        if esp32:
            glob.append("HardwareSerial mp3Serial(2);")
            setup.append(f"mp3Serial.begin(9600, SERIAL_8N1, {tx}, {rx});   // the player's TX to our RX and back")
        else:
            inc.append("SoftwareSerial.h")
            glob.append(f"SoftwareSerial mp3Serial({tx}, {rx});   // the player's TX to our RX and back")
            setup.append("mp3Serial.begin(9600);")
        glob.append("DFRobotDFPlayerMini mp3;")
        setup += ['if (!mp3.begin(mp3Serial)) Serial.println("MP3 player not found: check the card and the wiring");',
                  "mp3.volume(20);   // 0 to 30"]
        nb = take(2) or take(1)
        if nb:
            loop.append(f"if (digitalRead(BTN{nb[0]}) == LOW) {{ mp3.next(); delay(300); }}   // next track")
        if len(nb) > 1:
            loop.append(f"if (digitalRead(BTN{nb[1]}) == LOW) {{ mp3.previous(); delay(300); }}   // previous track")
        if pir:
            loop.append("static float was = 0; if (motion > 0 && was == 0) mp3.play(1); was = motion;   // play on arrival")
        cmds += ['if (name == "PLAY") mp3.play(max(1, (int)arg.toInt()));',
                 'if (name == "VOL") mp3.volume(constrain(arg.toInt(), 0, 30));']
    # ---- every other output: switched outputs, motors both ways, servos
    switched = by.get("relay", {}).get("numbers", {}).get("switched", "") if "relay" in by else ""
    vars_ = {v for v, _ in show}
    beam = "lux" if "lux" in vars_ else "light" if "light" in vars_ else None     # a light reading a beam lands on
    dist = "mm" in vars_                                                        # a distance reading, in mm
    theremin = bool(re.search(r"\btheremin\b|\bplays? (?:a )?(?:tones?|notes?|pitch)", spec.request.lower()))
    passive = any(r.get("block") == "alert" and re.search(r"passive|speaker|piezo (?:disc|element)", str(r["device"]),
                                                          re.I) for r in P.rows)  # it can play a pitch
    for block, base in SWITCH_OUT.items():
        if block not in by or (block == "alert" and "audio" in by):
            continue
        outs = P.of(block)
        if not outs:
            continue
        pulse = block == "relay" and by[block]["numbers"].get("dry_contact")
        for k, op in enumerate(outs):
            nm = base if len(outs) == 1 else f"{base}{k + 1}"
            lvl = "RELAY_ON" if block == "relay" else "HIGH"
            glob.append(f"const int {nm} = {op};")
            setup += [f"pinMode({nm}, OUTPUT);", f"digitalWrite({nm}, !{lvl});"]
            glob.append(f"bool {nm}_on = false;")
            funcs.append(f"void set{nm}(bool on) {{ {nm}_on = on; digitalWrite({nm}, on ? {lvl} : !{lvl}); }}")
            if pulse:
                funcs.append(f"void press{nm}() {{ set{nm}(true); delay(500); set{nm}(false); }}   // a button press "
                             "on the opener's terminals")
            b = take(1)
            if b and block == "alert":
                # a button and a buzzer: a bell. It rings while pressed, at least RING_MS, and does not latch on
                glob.append("const unsigned long RING_MS = 800;   // set: how long one press rings")
                loop.append(f"if (digitalRead(BTN{b[0]}) == LOW) {{ Serial.println(\"ding\"); set{nm}(true); "
                            f"delay(RING_MS); while (digitalRead(BTN{b[0]}) == LOW) delay(10); set{nm}(false); }}"
                            "   // press to ring")
            elif b:
                loop.append(f"if (digitalRead(BTN{b[0]}) == LOW) {{ " + (f"press{nm}();" if pulse else
                            f"set{nm}(!{nm}_on);") + " delay(300); }   // press to " + ("operate it" if pulse else
                                                                                         "switch it on or off"))
            elif block == "relay" and has_temp and re.search(r"heat|warm", switched + spec.request.lower()):
                glob.append("float SET_C = 20;   // set: the room temperature to hold")
                loop.append(f"if (tC < SET_C - 0.5) set{nm}(true); else if (tC > SET_C + 0.5) set{nm}(false);   "
                            "// thermostat with a 1 degC band")
            elif block == "relay" and has_temp and re.search(r"fan|cool|air con|\bac\b", switched + spec.request.lower()):
                glob.append("float SET_C = 26;   // set: the room temperature to keep below")
                loop.append(f"if (tC > SET_C + 0.5) set{nm}(true); else if (tC < SET_C - 0.5) set{nm}(false);")
            elif block == "alert" and laser and beam:
                glob.append("const float BEAM_CHANGE = 0.3;   // set: how far the reading moves (a share of the lit "
                            "level) when something breaks the beam")
                loop.append(f"{{ static float lit = -1; if (lit < 0 && millis() > 2000) lit = {beam};   // the beam's "
                            f"level, read once it has settled: aim it at the sensor before power-up\n"
                            f"    bool broken = lit >= 0 && abs({beam} - lit) > lit * BEAM_CHANGE + 10;\n"
                            f"    static bool was = false; if (broken && !was) Serial.println(\"beam broken\"); was = "
                            f"broken;\n    set{nm}(broken); }}")
            elif block == "alert" and dist and theremin and passive:
                glob += ["const int NEAR_MM = 50, FAR_MM = 500;   // set: the hand's range",
                         "const int HIGH_HZ = 1500, LOW_HZ = 200;   // set: the pitch at near and far"]
                loop.append(f"if (mm > 0 && mm < FAR_MM) tone({nm}, map(constrain((int)mm, NEAR_MM, FAR_MM), NEAR_MM, "
                            f"FAR_MM, HIGH_HZ, LOW_HZ)); else noTone({nm});   // nearer the hand, higher the note")
            elif block == "alert" and dist:
                glob.append("const int WARN_MM = 1500, STOP_MM = 300;   // set: beeping starts here; a steady tone "
                            "below STOP_MM")
                loop.append(f"{{ static unsigned long last = 0; unsigned long gap = (unsigned long)constrain((int)mm, "
                            f"STOP_MM, WARN_MM) / 2;   // closer, faster beeps\n"
                            f"    if (mm > 0 && mm < STOP_MM) set{nm}(true);\n"
                            f"    else if (mm > 0 && mm < WARN_MM && millis() - last > gap) {{ set{nm}(true); delay(40); "
                            f"set{nm}(false); last = millis(); }}\n    else set{nm}(false); }}")
            elif doors and block in ("alert", "haptic") and re.search(r"\bmail ?box|\bpost ?box|\bletter ?box|"
                                                                      r"\bmail (?:arrives?|comes?)", spec.request.lower()):
                # a mailbox: its flap opening is the news, so one beep each time it opens
                loop.append(f"{{ static bool was = false; bool open = {' || '.join(doors)}; if (open && !was) {{ "
                            f'Serial.println("mail arrived"); set{nm}(true); delay(300); set{nm}(false); }} was = open; }}')
            elif doors and block in ("alert", "haptic"):
                glob.append(f"const unsigned long OPEN_ALARM_MS = {_open_alarm_s(spec.request) * 1000}UL;   "
                            "// set: how long the door may stay open before the alarm")
                loop.append(f"{{ static unsigned long since = 0; bool open = {' || '.join(doors)}; if (!open) since = 0; "
                            f"else if (!since) since = millis(); set{nm}(open && millis() - since > OPEN_ALARM_MS); }}"
                            "   // sounds while the door is left open")
            elif pir:
                loop.append(f"set{nm}(motion > 0);   // on while there is motion")
            elif soil and block == "valve":
                loop.append(f"set{nm}(soil > {2400 if esp32 else 500});   // set: open while the soil reads dry")
            elif "timekeeping" in by:
                glob += [f"int {nm}_HOUR = 7;   // set: the hour it runs", f"int {nm}_MINUTES = 10;   // set: for how long"]
                loop.append(f"{{ DateTime now = rtc.now(); set{nm}(now.hour() == {nm}_HOUR && now.minute() < "
                            f"{nm}_MINUTES); }}   // daily schedule from the clock")
            cmds.append(f'if (name == "{nm}") ' + (f'{{ if (arg == "press") press{nm}(); else set{nm}(on); }}'
                                                   if pulse else f"set{nm}(on);"))
        if block == "relay":
            glob.insert(0, "const int RELAY_ON = HIGH;   // set: LOW for a relay module that triggers on a low input")
    for block, base in MOTOR_OUT.items():
        if block not in by:
            continue
        outs = P.of(block)
        pairs = [outs[i:i + 2] for i in range(0, len(outs) - 1, 2)]
        for k, (a, b2) in enumerate(pairs):
            nm = base if len(pairs) == 1 else f"{base}{k + 1}"
            glob += [f"const int {nm}_A = {a}, {nm}_B = {b2};   // the driver's two inputs",
                     f"const unsigned long {nm}_MS = 15000;   // set: how long a full move takes"]
            setup.append(f"pinMode({nm}_A, OUTPUT); pinMode({nm}_B, OUTPUT);")
            funcs.append(f"void run{nm}(int dir) {{   // 1 one way, -1 the other, 0 stop\n"
                         f"  analogWrite({nm}_A, dir > 0 ? 220 : 0); analogWrite({nm}_B, dir < 0 ? 220 : 0);\n}}")
            bb = take(2)
            if bb:
                loop += [f"if (digitalRead(BTN{bb[0]}) == LOW) {{ run{nm}(1); delay({nm}_MS); run{nm}(0); }}   "
                         "// one way", f"if (digitalRead(BTN{bb[1]}) == LOW) {{ run{nm}(-1); delay({nm}_MS); "
                         f"run{nm}(0); }}   // back"]
            elif block == "conveyor":
                setup.append(f"run{nm}(1);   // the belt runs from power-up")
            elif any(v == "lux" for v, _ in show):
                glob += [f"float {nm}_LUX_OPEN = 200, {nm}_LUX_CLOSE = 20;   // set: daylight and dusk readings",
                         f"bool {nm}_open = false;"]
                loop.append(f"if (!{nm}_open && lux > {nm}_LUX_OPEN) {{ run{nm}(1); delay({nm}_MS); run{nm}(0); "
                            f"{nm}_open = true; }}   // opens at sunrise")
                loop.append(f"if ({nm}_open && lux < {nm}_LUX_CLOSE) {{ run{nm}(-1); delay({nm}_MS); run{nm}(0); "
                            f"{nm}_open = false; }}   // closes at dusk")
            elif "timekeeping" in by:
                glob.append(f"int {nm}_OPEN_H = 7, {nm}_CLOSE_H = 21;   // set: open and close hours")
                loop.append(f"{{ static int last = -1; int h = rtc.now().hour(); if (h != last) {{ if (h == {nm}_OPEN_H)"
                            f" {{ run{nm}(1); delay({nm}_MS); run{nm}(0); }} if (h == {nm}_CLOSE_H) {{ run{nm}(-1); "
                            f"delay({nm}_MS); run{nm}(0); }} last = h; }} }}")
            cmds.append(f'if (name == "{nm}") {{ int d = arg == "fwd" || arg == "open" ? 1 : arg == "back" || '
                        f'arg == "close" ? -1 : 0; run{nm}(d); if (d) {{ delay({nm}_MS); run{nm}(0); }} }}')
        if len(outs) % 2:                       # a single input: on and off only
            P.used.discard(next(i for i, r in enumerate(P.rows) if r.get("block") == block and
                                str(r["pin"]) == outs[-1]))
    servos = [(block, base, P.of(block)) for block, base in SERVO_OUT.items() if block in by]
    if any(s for _, _, s in servos):
        inc.append("ESP32Servo.h" if esp32 else "Servo.h"); libs.append("ESP32Servo" if esp32 else "Servo")
    for block, base, outs in servos:
        if not outs:
            continue
        n = len(outs)
        glob += [f"const int {base}_N = {n};", f"const int {base}_PIN[{base}_N] = {{" + ", ".join(outs) + "};",
                 f"Servo {base}[{base}_N];", f"int {base}_DEG[{base}_N] = {{" + ", ".join(["90"] * n) + "};   "
                 "// start in the middle of travel"]
        setup.append(f"for (int i = 0; i < {base}_N; i++) {{ {base}[i].attach({base}_PIN[i]); "
                     f"{base}[i].write({base}_DEG[i]); }}")
        funcs.append(f"void move{base}(int i, int deg) {{ {base}_DEG[i] = constrain(deg, 0, 180); "
                     f"{base}[i].write({base}_DEG[i]); }}")
        if block == "grip":
            bb = take(1)
            if bb:
                loop.append(f"if (digitalRead(BTN{bb[0]}) == LOW) {{ moveGRIP(0, GRIP_DEG[0] > 90 ? 30 : 150); "
                            "delay(300); }   // close or open the jaws")
        else:
            steered = 0
            if len(joy) >= 2:
                # the stick steers the first two: left-right turns the first, up-down the second, 2 degrees a pass
                for i, axis in enumerate(("jx", "jy")[:n]):
                    loop.append(f"if ({axis} != 0) move{base}({i}, {base}_DEG[{i}] + ({axis} > 0 ? 2 : -2));"
                                f"   // stick {'left-right' if axis == 'jx' else 'up-down'} steers {base.lower()} {i + 1}")
                loop.append("if (jx != 0 || jy != 0) delay(20);   // about 100 degrees a second while held")
                steered = min(2, n)
                bb = take(1)                                  # the stick's push switch: back to the middle
                if bb:
                    loop.append(f"if (digitalRead(BTN{bb[0]}) == LOW) {{ for (int i = 0; i < {steered}; i++) "
                                f"move{base}(i, 90); delay(200); }}   // press the stick: centre")
                joy = []                                      # one stick steers one set of servos
            t = spec.request.lower()
            if block == "positioner" and steered == 0 and re.search(r"\bshutter\b", t):
                # a servo arm that presses the user's camera's shutter button on an interval (a time lapse)
                every = re.search(r"\bevery (\d+) ?(seconds?|secs?|s|minutes?|mins?)\b", t)
                secs = int(every.group(1)) * (60 if every.group(2).startswith("m") else 1) if every else 10
                glob += [f"const unsigned long SHOT_S = {secs};   // set: seconds between photos",
                         "const int PRESS_DEG = 60, REST_DEG = 90;   // set: the arm's angle on the button and off it"]
                loop.append(f"{{ static unsigned long last = 0; if (millis() - last >= SHOT_S * 1000UL) {{ "
                            f"move{base}(0, PRESS_DEG); delay(250); move{base}(0, REST_DEG); last = millis(); }} }}   "
                            "// press the shutter")
                steered = 1
            elif block == "positioner" and steered == 0 and "mm" in {v for v, _ in show} and \
                    re.search(r"\b(?:railway|railroad|level|train) crossing\b|\bcrossing gate\b", t):
                # a crossing: the barrier drops while a train is near the sensor, and stays down a while after
                glob += ["const int TRAIN_MM = 150;   // set: a train closer than this to the sensor",
                         "const unsigned long HOLD_MS = 4000;   // set: how long the barrier stays down after",
                         "const int UP_DEG = 90, DOWN_DEG = 0;   // set: the barrier's angles"]
                loop.append(f"{{ static unsigned long seen = 0; if (mm > 0 && mm < TRAIN_MM) seen = millis();\n"
                            f"    bool down = seen && millis() - seen < HOLD_MS; move{base}(0, down ? DOWN_DEG : UP_DEG);"
                            + (" crossing = down;" if any(g.startswith("bool crossing") for g in glob) else "")
                            + " }")
                steered = 1
            elif block == "positioner" and steered == 0 and laser and not free_btn:
                # a laser dot for a cat: the pan-tilt jumps to a new random spot every so often, for a play session
                glob += ["const unsigned long PLAY_MS = 600000UL;   // set: how long a play session runs (10 min)",
                         "const int MOVE_MIN_MS = 300, MOVE_MAX_MS = 1500;   // set: how long the dot rests"]
                loop.append(f"{{ static unsigned long next = 0; bool playing = millis() < PLAY_MS; bright = playing ? "
                            f"255 : 0;\n    if (playing && millis() > next) {{ for (int i = 0; i < {base}_N; i++) "
                            f"move{base}(i, random(i == 0 ? 30 : 60, i == 0 ? 150 : 120)); next = millis() + "
                            f"random(MOVE_MIN_MS, MOVE_MAX_MS); }} }}   // keep the dot low: tilt stays 60-120 deg")
                setup.append("randomSeed(micros());")
                steered = n
            for i in range(steered, n):
                bb = take(1)
                if bb:
                    loop.append(f"if (digitalRead(BTN{bb[0]}) == LOW) {{ move{base}({i}, {base}_DEG[{i}] >= 180 ? 0 : "
                                f"{base}_DEG[{i}] + 15); delay(200); }}   // step {base.lower()} {i + 1} by 15 degrees")
        cmds.append(f'if (name.startsWith("{base}")) {{ int i = name.length() > {len(base)} ? '
                    f'name.substring({len(base)}).toInt() - 1 : 0; if (i >= 0 && i < {base}_N) move{base}(i, '
                    f'(int)arg.toInt()); }}')
    # ---- a card reader: a known card's ID opens the lock (the servo, solenoid or relay the build has) for a while
    if "card_reader" in by and P.has("CS", block="card_reader"):
        ss, rst = P.one("CS", block="card_reader"), P.one("RST", block="card_reader")
        P.of("card_reader")                                # MOSI, MISO and SCK: the board's hardware SPI pins
        inc += ["SPI.h", "MFRC522.h"]; libs.append("MFRC522")
        glob += [f"MFRC522 reader({ss}, {rst});   // SDA (chip select) and RST",
                 'String ALLOWED[] = {"SET-ME"};   // set: the IDs the serial monitor prints when a known card is shown',
                 "const unsigned long OPEN_MS = 5000;   // set: how long the lock stays open"]
        setup += ["SPI.begin();", "reader.PCD_Init();", 'Serial.println("show a card: its ID prints here");']
        funcs.append("String cardId() {   // the card's UID as hex, e.g. 04A1B2C3\n"
                     "  String id = \"\";\n"
                     "  for (byte i = 0; i < reader.uid.size; i++) { if (reader.uid.uidByte[i] < 0x10) id += \"0\"; "
                     "id += String(reader.uid.uidByte[i], HEX); }\n"
                     "  id.toUpperCase();\n  return id;\n}")
        if "positioner" in by and P.has(block="positioner"):
            opener = ("moveSERVO(0, 0); delay(OPEN_MS); moveSERVO(0, 90);", "the latch servo turns open, then back")
        elif "solenoid" in by:
            nm = next((g.split()[2] for g in glob if g.startswith("const int SOLENOID")), "SOLENOID")
            opener = (f"set{nm}(true); delay(OPEN_MS); set{nm}(false);", "the solenoid pulls the bolt, then lets go")
        elif "relay" in by:
            nm = next((g.split()[2] for g in glob if g.startswith("const int RELAY")), "RELAY")
            opener = (f"set{nm}(true); delay(OPEN_MS); set{nm}(false);", "the relay switches the strike, then off")
        else:
            opener = ('Serial.println("known card");', "no lock in this build: it reports the card")
        funcs.append(f"void unlock() {{ {opener[0]} }}   // {opener[1]}")
        loop.append("if (reader.PICC_IsNewCardPresent() && reader.PICC_ReadCardSerial()) {\n"
                    "    String id = cardId(); bool known = false;\n"
                    "    for (unsigned int i = 0; i < sizeof(ALLOWED) / sizeof(ALLOWED[0]); i++) if (id == ALLOWED[i]) "
                    "known = true;\n"
                    '    Serial.print("card "); Serial.print(id); Serial.println(known ? ": open" : ": not known");\n'
                    + ("    logCard(id, known);   // every card shown goes in the log\n"
                       if "storage" in by and P.has("CS", block="storage") else "")
                    + "    if (known) unlock();\n    reader.PICC_HaltA();\n  }")
    # ---- the clock: read where something keeps time by it (a schedule, a log's time stamp); else its time is shown
    if clock:
        logs = "storage" in by and P.has("CS", block="storage")
        if not logs and not any("rtc.now()" in x for x in loop + funcs):
            loop.append("DateTime clockNow = rtc.now(); float hhmm = clockNow.hour() * 100 + clockNow.minute();")
            show.append(("hhmm", "(the clock's time, e.g. 1430)"))
        P.of("timekeeping")
    # ---- an electronic die: a shake (an accelerometer's turn rate, or a vibration switch changing) rolls a new face
    if re.search(r"\bdice\b|\b(?:electronic|digital) die\b", spec.request.lower()):
        vs = {v for v, _ in show}
        shaken = ("abs(rate) > 250" if "rate" in vs else
                  "shake != wasShake" if "shake" in vs else None)
        if shaken:
            glob.append("int face = 1;   // the face shown")
            if "shake" in vs:
                glob.append("float wasShake = -1;")
            loop.append(f"if ({shaken}) {{ randomSeed(micros()); for (int i = 0; i < 8; i++) {{ face = random(1, 7); "
                        f"delay(40); }} }}   // a roll: tumble through a few faces"
                        + ("\n  wasShake = shake;" if "shake" in vs else ""))
            show[:] = [("face", "(the roll)")] + [s for s in show if s[0] not in ("rate", "pitch", "shake")]
    # ---- a magic 8 ball: a shake picks one of its answers, shown on the screen (and printed)
    if re.search(r"\bmagic ?8[- ]?ball\b|\bfortune (?:teller|ball)\b|\bmagic ball\b", spec.request.lower()):
        vs = {v for v, _ in show}
        shaken = ("abs(rate) > 250" if "rate" in vs else "shake != wasShake" if "shake" in vs else None)
        if shaken:
            glob += ['const char* ANSWERS[] = {"It is certain", "Ask again later", "Very doubtful", "Yes", "No",'
                     ' "Without a doubt", "Better not tell you now", "Signs point to yes"};   // set: your own answers',
                     "const int NANS = sizeof(ANSWERS) / sizeof(ANSWERS[0]);"]
            if "shake" in vs:
                glob.append("float wasShake = -1;")
            draw = {"ssd1306": "oled.clearDisplay(); oled.setTextSize(2); oled.setCursor(0, 0); "
                               "oled.println(ANSWERS[pick]); oled.display();",
                    "sh1106": "oled.clearDisplay(); oled.setTextSize(2); oled.setCursor(0, 0); "
                              "oled.println(ANSWERS[pick]); oled.display();",
                    "lcd": "lcd.clear(); lcd.print(ANSWERS[pick]);"}.get(dk, "")
            loop.append(f"if ({shaken}) {{ randomSeed(micros()); int pick = random(NANS); Serial.println(ANSWERS[pick]); "
                        f"{draw} delay(1500); }}   // a shake: a new answer"
                        + ("\n  wasShake = shake;" if "shake" in vs else ""))
            show[:] = []                       # the screen shows the answer, not the accelerometer
    # ---- a step counter: each jolt over STEP_G, at least 0.3 s after the last, is a step
    steps = bool(re.search(r"\bstep (?:counter|tracker)\b|\bpedometer\b|\bcounts? (?:my )?steps\b",
                           spec.request.lower())) and any(re.search(r"mpu-?6050|gy-?521", str(r["device"]), re.I)
                                                          for r in P.rows)
    if steps:
        glob += ["const float STEP_G = 1.25;   // set: the jolt (in g) a step gives where it is worn",
                 "long steps = 0;"]
        loop.append("{ float gs = sqrt(sq(a.acceleration.x) + sq(a.acceleration.y) + sq(a.acceleration.z)) / 9.81;\n"
                    "    static unsigned long lastStep = 0; static bool up = false;\n"
                    "    if (!up && gs > STEP_G && millis() - lastStep > 300) { steps++; lastStep = millis(); up = true; }\n"
                    "    if (gs < 1.05) up = false; }   // one count per jolt")
        show[:] = [("steps", "steps")] + [s for s in show if s[0] not in ("rate", "pitch")]
    # ---- a counter (visits, coins, people) or a seat that is taken: what arrives, counted or followed in and out
    rq = spec.request.lower()
    ev = _event(show, digital_in, spec.request)
    occupancy = bool(re.search(r"\boccupan\w*|\bsits? down\b|\bsitting\b|\bseated\b|\bat (?:my|the) desk\b", rq))
    counting = bool(re.search(r"\bcounts?\b|\bcounter\b|\bhow many\b|\btally\b|\bvisits?\b", rq)) and not steps
    event_log = None
    fast_count = False
    if ev and (occupancy or counting):
        cond, decl = ev
        if decl:
            _declare(glob, decl)
        logs = "storage" in by and P.has("CS", block="storage")
        if occupancy:
            glob += ["bool occupied = false;",
                     "const unsigned long SETTLE_MS = 3000;   // set: how long a change must last to count"]
            loop.append(f"{{ static unsigned long since = 0; bool there = {cond};\n"
                        f"    if (there != occupied) {{ if (!since) since = millis(); if (millis() - since > SETTLE_MS) "
                        f"{{ occupied = there; since = 0; Serial.println(occupied ? \"sat down\" : \"got up\");"
                        + (" logEvent(occupied ? \"sat down\" : \"got up\");" if logs else "")
                        + " } } else since = 0; }")
            show[:] = [("occupied", "(1 = someone there)")] + show
            event_log = "occupancy"
        else:
            gap = 5000 if re.search(r"\bvisits?\b|\bbirds?\b|\bpeople\b|\bvisitors?\b", rq) else \
                40 if re.search(r"\bcoins?\b", rq) else 300
            fast_count = gap < 200
            glob += ["long count = 0;", f"const unsigned long GAP_MS = {gap};   // set: two arrivals closer than this "
                                        "are one"]
            loop.append(f"{{ static bool was = false; static unsigned long last = 0; bool now = {cond};\n"
                        "    if (now && !was && millis() - last > GAP_MS) { count++; last = millis(); "
                        'Serial.print("count "); Serial.println(count);'
                        + (' logEvent("arrival");' if logs else "") + " }\n    was = now; }")
            show[:] = [("count", "")] + show
            event_log = "count"
    # ---- show every reading
    if show:
        loop.append("// print every reading, then show it")
        places = {"lat": 6, "lon": 6}                # a position needs 6 decimals (0.1 m); the rest read at 1-2
        for v, u in show:
            loop.append(f'Serial.print({v}{", " + str(places[v]) if v in places else ""}); Serial.print(" {u}  ");')
        loop.append("Serial.println();")
        if dk in ("ssd1306", "sh1106"):
            loop += ["oled.clearDisplay();", "oled.setTextSize(2);", "oled.setCursor(0, 0);"]
            loop += [f'oled.print({v}, {places.get(v, 1)}); oled.println(" {u}");' for v, u in show[:3]]
            loop.append("oled.display();")
        elif dk == "lcd":
            loop += ["lcd.clear();"] + [f'lcd.setCursor(0, {i}); lcd.print({v}, {places.get(v, 1)}); lcd.print(" {u}");'
                                         for i, (v, u) in enumerate(show[:2])]
    elif dk in ("ssd1306", "sh1106"):
        setup += ["oled.clearDisplay();", "oled.setTextSize(2);", "oled.setCursor(0, 0);", 'oled.println("ready");',
                  "oled.display();"]
    elif dk == "lcd":
        setup.append('lcd.print("ready");')
    # ---- a memory card: every reading appended to a CSV file, one line per pass (the SPI pins the sheet wires)
    if "storage" in by and P.has("CS", block="storage"):
        cs = P.one("CS", block="storage")
        P.of("storage")                                    # MOSI, MISO and SCK are the board's hardware SPI pins
        inc += ["SPI.h", "SD.h"]; libs.append("SD")
        clock = has("ds3231") and any("rtc" in g for g in glob)
        glob += [f"const int SD_CS = {cs};", 'const char* LOG_FILE = "/log.csv";']
        cards = "card_reader" in by and P.has("CS", block="card_reader")
        cols = "time,card,known" if cards else "time,event" if event_log else ",".join(["time"] + [v for v, _ in show])
        setup += ["if (!SD.begin(SD_CS)) Serial.println(\"SD card not found\");",
                  "else if (!SD.exists(LOG_FILE)) { File f = SD.open(LOG_FILE, FILE_WRITE); "
                  f"if (f) {{ f.println(\"{cols}\"); f.close(); }} }}   // a header row on a new card"]
        stamp = "DateTime now = rtc.now(); f.print(now.unixtime());" if clock else "f.print(millis() / 1000);"
        when = "the clock's (Unix seconds)" if clock else "seconds since power-on (add a clock for the date)"
        if cards:                                          # a door log: one line per card shown
            funcs.append("void logCard(String id, bool known) {   // time is " + when + "\n"
                         "  File f = SD.open(LOG_FILE, FILE_WRITE);\n"
                         "  if (f) { " + stamp + " f.print(','); f.print(id); f.print(','); f.println(known ? 1 : 0); "
                         "f.close(); }\n}")
        elif event_log:                                    # one line per event (a seat taken, an arrival counted)
            funcs.append("void logEvent(const char* what) {   // time is " + when + "\n"
                         "  File f = SD.open(LOG_FILE, FILE_WRITE);\n"
                         "  if (f) { " + stamp + " f.print(','); f.println(what); f.close(); }\n}")
        else:
            line = " ".join([f"f.print(','); f.print({v}{', 6' if v in ('lat', 'lon') else ''});" for v, _ in show])
            loop.append("{ File f = SD.open(LOG_FILE, FILE_WRITE); if (f) { " + stamp + " " + line +
                        " f.println(); f.close(); } }   // one line per reading; time is " + when)
    # ---- commands from the serial monitor (and the web page): every output answers to its name
    if cmds:
        funcs += ["void command(String c) {   // \"NAME value\", e.g. " + _example(cmds),
                  "  c.trim();", "  int sp = c.indexOf(' ');",
                  "  String name = sp < 0 ? c : c.substring(0, sp);", "  String arg = sp < 0 ? \"\" : c.substring(sp + 1);",
                  "  name.toUpperCase(); arg.toLowerCase();", '  bool on = arg == "on" || arg == "1" || arg == "open";']
        funcs += ["  " + c for c in cmds]
        funcs += ['  Serial.print("done: "); Serial.println(c);', "}"]
        loop.insert(0, "if (Serial.available()) command(Serial.readStringUntil('\\n'));   // type a command in the "
                       "serial monitor")
        # Bluetooth: the same commands from a phone's Bluetooth serial terminal app (classic Bluetooth: an ESP32's
        # WROOM/WROVER chip; the S3 and C3 have BLE only)
        if spec.has("bluetooth") and esp32 and not re.search(r"esp32-?[sc]\d", board):
            # anyone in range can pair, so, like the web page, every command carries a token only the owner knows:
            # "TOKEN NAME value" (e.g. "change-me DRIVE 150 150")
            inc.append("BluetoothSerial.h")
            glob += ["BluetoothSerial SerialBT;",
                     'const String BT_TOKEN = "change-me";   // set: a word only you know; every Bluetooth command '
                     'starts with it']
            funcs.append("void btCommand(String c) {   // only a command that starts with the token drives an output\n"
                         "  c.trim();\n"
                         '  if (!c.startsWith(BT_TOKEN + " ")) { SerialBT.println("wrong token"); return; }\n'
                         "  command(c.substring(BT_TOKEN.length() + 1));\n}")
            setup.append('SerialBT.begin("Benchwright");   // set: the name the phone sees when it pairs')
            loop.insert(1, "if (SerialBT.available()) btCommand(SerialBT.readStringUntil('\\n'));   // from a paired "
                           "phone's Bluetooth terminal, token first")
    # ---- a camera to look through, on an ESP32-CAM that runs the build: the picture streams to a phone's browser
    cam_stream = False
    if "esp32-cam" in board or "esp32cam" in board:
        if any(s["block"] == "imaging" and (s.get("numbers") or {}).get("viewing") for s in subs):
            serve = False                          # this page and stream replace the plain web page
            cam_stream = True                      # and its WiFi: no second SSID/PASS from the readings uploader
            inc += ["esp_camera.h", "WiFi.h", "esp_http_server.h"]
            glob += _CAM_GLOB + ['const char* SSID = "your-network";   // set',
                                 'const char* PASS = "your-password";  // set',
                                 'const char* TOKEN = "change-me";   // set: a word only you know; the page, the '
                                 'picture and every command need it (?t=...)']
            funcs += _CAM_FUNCS
            if cmds:
                funcs.append("static esp_err_t cmdHandler(httpd_req_t *req) {   // /cmd?t=TOKEN&c=NAME%20value\n"
                             "  if (!tokenOk(req)) return refuse(req);\n"
                             "  char q[160], c[96];\n"
                             "  if (httpd_req_get_url_query_str(req, q, sizeof q) != ESP_OK || "
                             'httpd_query_key_value(q, "c", c, sizeof c) != ESP_OK) return httpd_resp_send(req, "no c", '
                             "HTTPD_RESP_USE_STRLEN);\n"
                             "  String s(c); s.replace(\"%20\", \" \"); command(s);\n"
                             '  return httpd_resp_send(req, "done", HTTPD_RESP_USE_STRLEN);\n}')
            else:
                funcs.append("static esp_err_t cmdHandler(httpd_req_t *req) { return refuse(req); }   // nothing to "
                             "drive")
            setup += ["startCamera();", "WiFi.begin(SSID, PASS);", "while (WiFi.status() != WL_CONNECTED) delay(200);",
                      "startServers(" + ("true" if cmds else "false") + ");",
                      'Serial.print("watch at http://"); Serial.print(WiFi.localIP()); Serial.print("/?t="); '
                      "Serial.println(TOKEN);"]
            if not loop:
                loop.append("delay(1000);   // the camera streams from its own server tasks")
    if serve:
        inc += ["WiFi.h", "WebServer.h"]
        glob += ['const char* SSID = "your-network";   // set', 'const char* PASS = "your-password";  // set',
                 "WebServer server(80);"]
        page = ("String page = \"<h1>" + _txt(spec.title or "Benchwright", 40) + "</h1>\";")
        funcs += ["void handleRoot() {", "  " + page]
        for v, u in show:
            funcs.append(f'  page += "<p>{v}: " + String(last_{v}) + " {u}</p>";')
        funcs += ['  page += "<p>Send a command: /cmd?t=TOKEN&c=NAME%20value</p>";',
                  '  server.send(200, "text/html", page);', "}"]
        if cmds:
            glob.append('const char* TOKEN = "change-me";   // set: a word only you know; every command must carry '
                        'it')
            funcs += ["void handleCmd() {   // only a request that carries the token drives an output",
                      '  if (server.arg("t") != TOKEN) { server.send(403, "text/plain", "wrong token"); return; }',
                      '  command(server.arg("c"));', '  server.send(200, "text/plain", "done");', "}"]
        for v, _ in show:
            glob.append(f"float last_{v} = 0;")
            loop.append(f"last_{v} = {v};")
        setup += ["WiFi.begin(SSID, PASS);", "while (WiFi.status() != WL_CONNECTED) delay(200);",
                  'Serial.print("open http://"); Serial.println(WiFi.localIP());', 'server.on("/", handleRoot);']
        if cmds:
            setup.append('server.on("/cmd", handleCmd);')
        setup.append("server.begin();")
        loop.insert(0, "server.handleClient();")
    elif wifi and not cam_stream:
        inc += ["WiFi.h", "HTTPClient.h"]
        glob += ['const char* SSID = "your-network";   // set', 'const char* PASS = "your-password";  // set',
                 'const char* SERVER = "http://192.168.1.10:8000/readings";   // set: where the readings go']
        body = " + \",\" + ".join(f'"\\"{v}\\":" + String({v})' for v, _ in show) or '"\\"alive\\":1"'
        loop += ["WiFi.begin(SSID, PASS);", "for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) delay(100);",
                 "if (WiFi.status() == WL_CONNECTED) {   // send the readings as JSON",
                 "  HTTPClient http; http.begin(SERVER); http.addHeader(\"Content-Type\", \"application/json\");",
                 f"  int code = http.POST(String(\"{{\") + {body} + \"}}\");",
                 '  Serial.print("sent: "); Serial.println(code); http.end();', "}"]
    if interval and esp32 and not cam_stream:      # a streaming camera stays awake
        loop += [f"esp_sleep_enable_timer_wakeup({int(interval)}ULL * 1000000ULL);   // every {interval:g} s",
                 "esp_deep_sleep_start();"]
    elif interval:
        loop.append(f"delay({int(interval * 1000)}UL);")
    elif steps or fast_count:
        loop.append("delay(20);")      # 50 readings a second: a step's jolt, or a coin, lasts a tenth of a second
    elif show and not stepper and not any(v == "loud" for v, _ in show):
        loop.append("delay(200);")     # a sound reading paces itself (its 30 ms window)
    head = ["// Benchwright firmware starting point for: " + _txt(spec.request),
            "// Board: " + _txt(pp.get("board")),
            "// Libraries (Arduino Library Manager): " + (", ".join(dict.fromkeys(libs)) or "none"),
            "// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing."]
    if cmds:
        head.append("// Serial monitor at 115200 baud: type a part's name and a value to drive it, e.g. "
                    + _example(cmds))
    body = head + [f"#include <{i}>" for i in dict.fromkeys(inc)] + [""] + glob + [""] + funcs + \
        ["", "void setup() {", "  Serial.begin(115200);"] + \
        ([] if re.search(r"esp32-?cam", board) else ["  Wire.begin();"]) + ["  " + x for x in setup] + \
        ["}", "", "void loop() {"] + ["  " + x for x in loop if x] + ["}"]
    return "firmware.ino", "\n".join(body) + "\n"


# a macro pad's keys, in order: the shortcuts most people put on one first; keys past these send F13 and up, which no
# program uses, for the computer's own shortcut settings to bind ('set' each one to taste)
HID_KEYS = [(("KEY_LEFT_CTRL", "'c'"), "Ctrl+C (copy)"), (("KEY_LEFT_CTRL", "'v'"), "Ctrl+V (paste)"),
            (("KEY_LEFT_CTRL", "'z'"), "Ctrl+Z (undo)"), (("KEY_LEFT_CTRL", "'s'"), "Ctrl+S (save)"),
            (("KEY_LEFT_CTRL", "'x'"), "Ctrl+X (cut)"), (("KEY_LEFT_CTRL", "KEY_LEFT_SHIFT", "'z'"), "Ctrl+Shift+Z (redo)"),
            (("KEY_LEFT_CTRL", "'f'"), "Ctrl+F (find)"), (("KEY_LEFT_CTRL", "'a'"), "Ctrl+A (select all)")]


def _hid(request: str, board: str) -> bool:
    """A request for a keyboard-like device (a macro pad, a stream deck, hotkeys) on a board whose chip speaks USB
    itself, so the computer sees a keyboard."""
    if not re.search(r"\bmacro ?pads?\b|\bkeyboards?\b|\bshortcuts?\b|\bstream ?deck\b|\bhot ?keys?\b|\bhid\b|"
                     r"\bkey ?pads? for (?:my |the )?(?:computer|pc|laptop|mac)\b", request.lower()):
        return False
    try:
        from .select import NATIVE_USB
        rx = NATIVE_USB if isinstance(NATIVE_USB, str) else getattr(NATIVE_USB, "pattern", None)
    except ImportError:
        rx = None
    rx = rx or r"pro ?micro|atmega ?32u4|leonardo|teensy|qt ?py|rp2040|\bpico\b|esp32-?s[23]|uno r4|nano r4|minima"
    return bool(re.search(rx, board, re.I))


# an ESP32-CAM (AI-Thinker pinout) streaming MJPEG: the page on port 80, the picture on port 81 so a viewer watching
# never blocks the page or a command; every request carries the token
_CAM_GLOB = [
    "// AI-Thinker ESP32-CAM camera pins",
    "#define PWDN_GPIO_NUM 32\n#define RESET_GPIO_NUM -1\n#define XCLK_GPIO_NUM 0\n#define SIOD_GPIO_NUM 26\n"
    "#define SIOC_GPIO_NUM 27\n#define Y9_GPIO_NUM 35\n#define Y8_GPIO_NUM 34\n#define Y7_GPIO_NUM 39\n"
    "#define Y6_GPIO_NUM 36\n#define Y5_GPIO_NUM 21\n#define Y4_GPIO_NUM 19\n#define Y3_GPIO_NUM 18\n"
    "#define Y2_GPIO_NUM 5\n#define VSYNC_GPIO_NUM 25\n#define HREF_GPIO_NUM 23\n#define PCLK_GPIO_NUM 22",
    "#define BOUNDARY \"frame\"",
    "httpd_handle_t webHttpd = NULL, streamHttpd = NULL;",
]
_CAM_FUNCS = [
    "void startCamera() {\n"
    "  camera_config_t c = {};\n"
    "  c.ledc_channel = LEDC_CHANNEL_0; c.ledc_timer = LEDC_TIMER_0;\n"
    "  c.pin_d0 = Y2_GPIO_NUM; c.pin_d1 = Y3_GPIO_NUM; c.pin_d2 = Y4_GPIO_NUM; c.pin_d3 = Y5_GPIO_NUM;\n"
    "  c.pin_d4 = Y6_GPIO_NUM; c.pin_d5 = Y7_GPIO_NUM; c.pin_d6 = Y8_GPIO_NUM; c.pin_d7 = Y9_GPIO_NUM;\n"
    "  c.pin_xclk = XCLK_GPIO_NUM; c.pin_pclk = PCLK_GPIO_NUM; c.pin_vsync = VSYNC_GPIO_NUM; c.pin_href = HREF_GPIO_NUM;\n"
    "  c.pin_sccb_sda = SIOD_GPIO_NUM; c.pin_sccb_scl = SIOC_GPIO_NUM; c.pin_pwdn = PWDN_GPIO_NUM; "
    "c.pin_reset = RESET_GPIO_NUM;\n"
    "  c.xclk_freq_hz = 20000000; c.pixel_format = PIXFORMAT_JPEG;\n"
    "  c.frame_size = FRAMESIZE_VGA;   // set: FRAMESIZE_SVGA or larger for more detail, at fewer frames a second\n"
    "  c.jpeg_quality = 12; c.fb_count = psramFound() ? 2 : 1;\n"
    '  if (esp_camera_init(&c) != ESP_OK) Serial.println("camera not found: check the ribbon cable");\n}',
    "static bool tokenOk(httpd_req_t *req) {   // the request's ?t= matches TOKEN\n"
    "  char q[160], t[48];\n"
    "  return httpd_req_get_url_query_str(req, q, sizeof q) == ESP_OK && "
    'httpd_query_key_value(q, "t", t, sizeof t) == ESP_OK && strcmp(t, TOKEN) == 0;\n}',
    "static esp_err_t refuse(httpd_req_t *req) { httpd_resp_send_err(req, HTTPD_403_FORBIDDEN, \"wrong token\"); "
    "return ESP_FAIL; }",
    "static esp_err_t pageHandler(httpd_req_t *req) {   // the page: the live picture, full width\n"
    "  if (!tokenOk(req)) return refuse(req);\n"
    "  String ip = WiFi.localIP().toString();\n"
    "  String page = \"<html><body style='margin:0;background:#000'><img style='width:100%' src='http://\" + ip + "
    "\":81/stream?t=\" + String(TOKEN) + \"'></body></html>\";\n"
    '  httpd_resp_set_type(req, "text/html");\n'
    "  return httpd_resp_send(req, page.c_str(), page.length());\n}",
    "static esp_err_t streamHandler(httpd_req_t *req) {   // MJPEG: one JPEG after another, as fast as they come\n"
    "  if (!tokenOk(req)) return refuse(req);\n"
    '  httpd_resp_set_type(req, "multipart/x-mixed-replace;boundary=" BOUNDARY);\n'
    "  char part[80];\n"
    "  while (true) {\n"
    "    camera_fb_t *fb = esp_camera_fb_get();\n"
    "    if (!fb) return ESP_FAIL;\n"
    '    size_t n = snprintf(part, sizeof part, "\\r\\n--" BOUNDARY "\\r\\nContent-Type: image/jpeg\\r\\n'
    'Content-Length: %u\\r\\n\\r\\n", (unsigned)fb->len);\n'
    "    esp_err_t r = httpd_resp_send_chunk(req, part, n);\n"
    "    if (r == ESP_OK) r = httpd_resp_send_chunk(req, (const char *)fb->buf, fb->len);\n"
    "    esp_camera_fb_return(fb);\n"
    "    if (r != ESP_OK) return ESP_OK;   // the viewer left\n"
    "  }\n}",
    "static esp_err_t cmdHandler(httpd_req_t *req);",
    "void startServers(bool commands) {\n"
    "  httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();\n"
    "  httpd_uri_t page = {\"/\", HTTP_GET, pageHandler, NULL};\n"
    "  if (httpd_start(&webHttpd, &cfg) == ESP_OK) {\n"
    "    httpd_register_uri_handler(webHttpd, &page);\n"
    "    if (commands) { httpd_uri_t cmd = {\"/cmd\", HTTP_GET, cmdHandler, NULL}; "
    "httpd_register_uri_handler(webHttpd, &cmd); }\n"
    "  }\n"
    "  cfg.server_port = 81; cfg.ctrl_port += 1;\n"
    "  httpd_uri_t stream = {\"/stream\", HTTP_GET, streamHandler, NULL};\n"
    "  if (httpd_start(&streamHttpd, &cfg) == ESP_OK) httpd_register_uri_handler(streamHttpd, &stream);\n}",
]


def _declare(glob: list[str], decl: str) -> None:
    """Add a 'const ... NAME = ...' line unless NAME is declared already (two behaviours sharing one threshold)."""
    m = re.match(r"const \w+ (\w+) =", decl)
    if decl and not (m and any(re.match(rf"const \w+ {m.group(1)} =", g) for g in glob)):
        glob.append(decl)


def _event(show: list, digital_in: list[str], request: str) -> tuple[str, str] | None:
    """What 'something arrived' reads as in this build, as a C++ condition, and the set value it needs: a PIR's
    motion, a door contact opening, an IR beam or obstacle board blocked (LOW), or a distance under a threshold."""
    vs = {v for v, _ in show}
    t = request.lower()
    if "motion" in vs:
        return "motion > 0", ""
    if "doorOpen" in vs:
        return "doorOpen > 0", ""
    if digital_in:
        return f"{digital_in[0]} == LOW", ""
    if "mm" in vs:
        near = 700 if re.search(r"\bsit|\bseat|\bchair|\bdesk|\boccup", t) else \
            60 if re.search(r"\bcoins?\b|\bslot\b", t) else 300
        return "mm > 0 && mm < NEAR_MM", f"const int NEAR_MM = {near};   // set: closer than this is 'there'"
    return None


def _feed_hours(request: str) -> list[int]:
    """The hours a feeder feeds: the request's own times ("at 8 am and 6 pm"), else spread over the day by how many
    times it names ("twice a day": 8 and 18)."""
    t = request.lower()
    hrs = [int(h) % 12 + (12 if ap.startswith("p") else 0)
           for h, ap in re.findall(r"\b(\d{1,2})(?::\d\d)? ?(am|pm|a\.m\.|p\.m\.)", t)]
    if hrs:
        return sorted(set(hrs))
    n = 3 if re.search(r"\b(?:three|3) times\b", t) else 4 if re.search(r"\b(?:four|4) times\b", t) else \
        1 if re.search(r"\bonce (?:a|per) day\b|\bdaily\b", t) else 2
    return {1: [8], 2: [8, 18], 3: [7, 13, 19], 4: [7, 11, 15, 19]}[n]


def _open_alarm_s(request: str) -> int:
    """How long a door may stay open before its alarm sounds: the request's own time ("left open for 2 minutes"),
    else 5 minutes for a garage door, else 30 s (a fridge or a room door)."""
    t = request.lower()
    m = re.search(r"\b(\d+ ?|(?:a|an|one|two|five|ten) )(seconds?|secs?|minutes?|mins?)\b", t)
    if m:
        w = m.group(1).strip()
        n = {"a": 1, "an": 1, "one": 1, "two": 2, "five": 5, "ten": 10}.get(w) or int(w)
        return n * (60 if m.group(2).startswith("m") else 1)
    return 300 if "garage" in t else 30


def _light_hours(request: str, grow: bool) -> tuple[int, int]:
    """The hours a timed light is on, from the request's own times ("at 9 pm", "from 6 am to 10 pm", "16 hours a day")
    or a default: a grow light's 16-hour day from 7, any other light from dusk (19) to 23."""
    t = request.lower()
    hours = []
    for h, ap in re.findall(r"\b(\d{1,2})(?::\d\d)? ?(am|pm|a\.m\.|p\.m\.)", t):
        h = int(h) % 12 + (12 if ap.startswith("p") else 0)
        hours.append(h)
    span = re.search(r"\b(\d{1,2}) ?hours? (?:a|per) day\b", t)
    span = int(span.group(1)) if span and 0 < int(span.group(1)) < 24 else (16 if grow else 4)
    if len(hours) >= 2:
        return hours[0], hours[1]
    if hours:
        return hours[0], (hours[0] + span) % 24
    return (7, (7 + span) % 24) if grow else (19, 23)


def _example(cmds: list[str]) -> str:
    m = re.search(r'name ?(?:==|\.startsWith\()\s*"(\w+)"', " ".join(cmds))
    nm = m.group(1) if m else "PLAY"
    return {"SERVO": "SERVO1 120", "JOINT": "JOINT2 45", "GRIP": "GRIP 30", "PLAY": "PLAY 1", "VOL": "VOL 20",
            "LIGHT": "LIGHT 200", "GO": "GO 50 80", "PUMP": "PUMP1 2000", "DRIVE": "DRIVE 150 150"}.get(nm, f"{nm} on")


def _pi(subs: list[dict], P: Pins, spec) -> tuple[str, str]:
    """A Raspberry Pi runs a Python script: the photo-turntable scan when the build turns a table for a camera, else
    one that drives every output and reads every input the wiring sheet lists."""
    by = {s["block"]: s for s in subs}
    if "rotary_axis" in by and "imaging" in by:
        return "scan.py", _pi_scan(by, P, spec)
    L = [f'"""Benchwright script for: {_txt(spec.request)}',
         "Runs on the Raspberry Pi. Needs: sudo apt install python3-gpiozero python3-pigpio, then sudo systemctl "
         "enable --now pigpiod",
         "(steady servo pulses). Pins match 05_electronics/wiring.md (BCM numbers). Type a part's name and a value to",
         'drive it, e.g. "SERVO1 120" or "RELAY on"."""', "import time", "",
         "from gpiozero import AngularServo, Button, DigitalInputDevice, OutputDevice, Device",
         "try:", "    from gpiozero.pins.pigpio import PiGPIOFactory", "    Device.pin_factory = PiGPIOFactory()",
         "except Exception:", "    pass   # software pulses: servos may jitter", ""]
    outs, servos, ins, buttons = [], [], [], []
    for block, base in list(SERVO_OUT.items()):
        for k, p in enumerate(P.of(block)):
            servos.append((f"{base}{k + 1}", p))
    pixel = [r for r in P.rows if r.get("block") == "illumination" and
             re.search(r"ws28\d\d|sk68\d\d|neopixel|addressable", r["device"], re.I)]
    if pixel:                                          # addressable LEDs: rpi_ws281x on the PWM pin
        P.of("illumination")
        cnt = int(next((s["numbers"]["led_count"] for s in subs if s["numbers"].get("led_count")), 8))
        L += ["from rpi_ws281x import PixelStrip, Color   # pip install rpi_ws281x; run with sudo",
              f"LEDS = PixelStrip({cnt}, {pixel[0]['pin']}); LEDS.begin()", "",
              "def light(level):", "    for i in range(LEDS.numPixels()):",
              "        LEDS.setPixelColor(i, Color(level, level, level))", "    LEDS.show()", ""]
    for block, base in list(SWITCH_OUT.items()) + [("fluid_pump", "PUMP"), ("heater", "HEAT"), ("fan", "FAN")] + \
            ([] if pixel else [("illumination", "LIGHT")]):
        for k, p in enumerate(P.of(block)):
            outs.append((f"{base}{k + 1}", p))
    for block, base in MOTOR_OUT.items():
        for k, p in enumerate(P.of(block)):
            outs.append((f"{base}_{'AB'[k % 2]}{k // 2 + 1}", p))
    for k, p in enumerate(P.of("user_input")):
        buttons.append((f"BTN{k + 1}", p))
    for i in P.unused("sensing"):
        r = P.rows[i]
        if r.get("bus") in ("GPIO", "PWM"):
            P.used.add(i)
            ins.append((f"IN{len(ins) + 1}", r["pin"], _txt(r["device"], 40)))
    L += ["SERVOS = {" + ", ".join(f'"{n}": AngularServo({p}, min_angle=0, max_angle=180)' for n, p in servos) + "}",
          "OUTS = {" + ", ".join(f'"{n}": OutputDevice({p})' for n, p in outs) + "}",
          "INPUTS = {" + ", ".join(f'"{n}": DigitalInputDevice({p})' for n, p, _ in ins) + "}   # "
          + "; ".join(f"{n}: {d}" for n, _, d in ins),
          "BUTTONS = [" + ", ".join(f"Button({p})" for _, p in buttons) + "]", "",
          "for s in SERVOS.values():", "    s.angle = 90   # start in the middle of travel", "",
          "def step(name, by=15):", "    s = SERVOS[name]", "    s.angle = 0 if s.angle + by > 180 else s.angle + by", "",
          "def toggle(name):", "    OUTS[name].toggle()", ""]
    targets = [("step", n) for n, _ in servos] + [("toggle", n) for n, _ in outs if "_B" not in n]
    for (bn, _), (fn, tn) in zip(buttons, targets):
        L.append(f'BUTTONS[{int(bn[3:]) - 1}].when_pressed = lambda: {fn}("{tn}")   # {bn} steps or switches {tn}')
    L += ["", "def command(line):", "    name, _, arg = line.strip().partition(' ')", "    name = name.upper()",
          "    if name in SERVOS:", "        SERVOS[name].angle = max(0, min(180, float(arg or 90)))",
          "    elif name in OUTS:", "        OUTS[name].value = arg.lower() in ('on', '1', 'open')"]
    if pixel:
        L += ["    elif name == 'LIGHT':", "        light(max(0, min(255, int(arg or 255))))"]
    L += [
          "    print('done:', line.strip())", "", "", "while True:",
          "    for n, d in INPUTS.items():", "        print(n, d.value, end='  ')", "    if INPUTS:", "        print()",
          "    try:", "        command(input('> '))", "    except (EOFError, ValueError):", "        time.sleep(1)", ""]
    return "control.py", "\n".join(L)


def _pi_scan(by, P: Pins, spec) -> str:
    """The photo turntable on a Raspberry Pi: turn the table a step, light the object, take a photo, for a full turn.
    The motor is driven as the wiring sheet wires it (a ULN2003 on four coils, or a step/dir driver), the lights,
    the distance sensor and the buttons too."""
    n = (by.get("rotary_axis") or {}).get("numbers", {})
    steps, deg = n.get("steps_per_rev", 2048), n.get("view_step_deg", 10)
    needs, pip, L = ["python3-picamera2", "python3-gpiozero"], [], []
    head = ["import time", "from gpiozero import Button, OutputDevice", "from picamera2 import Picamera2", ""]
    if P.has("IN1"):
        coils = [P.one(f"IN{i}") for i in range(1, 5)]
        L += [f"COILS = [OutputDevice(p) for p in [{', '.join(coils)}]]   # ULN2003 IN1..IN4",
              "SEQ = [[1,0,0,0],[1,1,0,0],[0,1,0,0],[0,1,1,0],[0,0,1,0],[0,0,1,1],[0,0,0,1],[1,0,0,1]]   # half steps",
              f"STEPS_PER_REV = {int(steps) * 2}", "",
              "def turn(n):", "    for i in range(n):", "        for c, v in zip(COILS, SEQ[i % 8]):",
              "            c.value = v", "        time.sleep(0.002)", "    for c in COILS:", "        c.off()", ""]
    else:
        st, di, en = P.one("STEP"), P.one("DIR"), P.one("EN")
        L += [f"STEP, DIR, EN = OutputDevice({st}), OutputDevice({di}), OutputDevice({en})   # the driver's inputs",
              f"STEPS_PER_REV = {int(steps)}   # full steps x the microstepping set on the driver", "",
              "def turn(n):", "    EN.off()   # the driver is on while EN is low", "    DIR.on()",
              "    for _ in range(n):", "        STEP.on(); time.sleep(0.0005); STEP.off(); time.sleep(0.0005)", ""]
    light = P.of("illumination")
    if light:
        cnt = int(next((s["numbers"]["led_count"] for s in by.values() if s["numbers"].get("led_count")), 8))
        pip.append("rpi_ws281x")
        L += ["from rpi_ws281x import PixelStrip, Color   # run with sudo: the LEDs need the PWM hardware",
              f"LEDS = PixelStrip({cnt}, {light[0]}); LEDS.begin()", "",
              "def lights(on):", "    for i in range(LEDS.numPixels()):",
              "        LEDS.setPixelColor(i, Color(255, 255, 255) if on else Color(0, 0, 0))", "    LEDS.show()", ""]
    else:
        L += ["def lights(on):", "    pass", ""]
    tof = P.dev(r"vl53l0x")
    if tof:
        pip.append("adafruit-circuitpython-vl53l0x")
        L += ["import board, busio, adafruit_vl53l0x", "TOF = adafruit_vl53l0x.VL53L0X(busio.I2C(board.SCL, board.SDA))",
              "OBJECT_MM = 150   # set: an object on the platter reads closer than this", ""]
    btn = P.of("user_input")
    L += [f"BUTTONS = [{', '.join(f'Button({b})' for b in btn)}]   # the first starts a scan" if btn else "BUTTONS = []",
          "cam = Picamera2(); cam.configure(cam.create_still_configuration()); cam.start(); time.sleep(2)",
          f"VIEW_DEG = {deg}", ""]
    if len(btn) > 1:
        L.append("BUTTONS[1].when_pressed = lambda: turn(int(STEPS_PER_REV / 8))   # the second nudges the platter round")
    L += ["", "",
          "def scan(run):", "    views = int(360 / VIEW_DEG)", "    lights(True)", "    for k in range(views):",
          "        cam.capture_file(f\"{run}_view_{k:03d}.jpg\")", "        turn(int(STEPS_PER_REV * VIEW_DEG / 360))",
          "        time.sleep(0.8)   # let the object settle", "    lights(False)",
          "    print(f\"{views} photos taken: load them into Meshroom (AliceVision) or another photogrammetry tool\")",
          "", "", "run = 0", "while True:"]
    if btn:
        L.append("    BUTTONS[0].wait_for_press()")
    else:
        L.append("    input('put the object on the platter and press Enter to scan ')")
    if tof:
        L += ["    if TOF.range > OBJECT_MM:", "        print('nothing on the platter:', TOF.range, 'mm')",
              "        continue"]
    L += ["    run += 1", "    scan(f\"scan{run}\")", ""]
    doc = [f'"""Benchwright scan script for: {_txt(spec.request)}',
           f"Runs on the Raspberry Pi: turns the table {deg} degrees, takes a photo with the camera module, repeats for "
           "a full turn.", f"Needs: sudo apt install {' '.join(needs)}" + (f"; pip install {' '.join(pip)}" if pip
                                                                          else "") + ".",
           'Pins match 05_electronics/wiring.md (BCM numbers)."""']
    return "\n".join(doc + head + L)
