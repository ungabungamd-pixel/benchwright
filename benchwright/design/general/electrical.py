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
        "esp32-cam": "esp32:esp32:esp32cam", "nano": "arduino:megaavr:nona4809", "uno": "arduino:avr:uno"}

LOGIC_V = {"esp32-devkit": 3.3, "xiao-esp32c3": 3.3, "esp32-cam": 3.3, "nano": 5.0, "uno": 5.0, "pico": 3.3,
           "raspberry-pi": 3.3}           # the boards' I/O voltage, from the same pinout pages


def logic_v(rec: dict) -> float:
    v = (rec.get("specs") or {}).get("logic_v")
    if isinstance(v, (int, float)):
        return float(v)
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
            elif t in ("adc", "analog"):
                pin = adc.pop(0) if adc else None
                if pin in free:
                    free.remove(pin)
                rows.append({"block": s["block"], "device": p["device"], "signal": "analog out", "pin": pin or "NO ADC PIN LEFT",
                             "bus": "ADC"})
            else:
                n = p.get("n", 1)
                names = _signals(p["device"], n)
                for sig in names:
                    reserved = set(i2c) if used_i2c or any(q["type"] == "i2c" for x in subs for q in x["pins"]) else set()
                    while free and free[0] in reserved | (set(spi) if used_spi else set()):
                        free.pop(0)
                    pin = free.pop(0) if free else None
                    rows.append({"block": s["block"], "device": p["device"], "signal": sig, "pin": pin or "NO PIN LEFT",
                                 "bus": "PWM" if t == "pwm" else "GPIO", "logic_v": p.get("logic_v")})
    fq = FQBN.get(bid)
    if bid == "nano" and "every" not in rec["name"].lower():
        fq = "arduino:avr:nano"
    return {"board": rec["name"], "board_id": bid, "pins": rows, "source": src, "logic_v": logic_v(rec), "fqbn": fq}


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
def firmware(design, subs: list[dict], pp: dict, spec) -> tuple[str, str]:
    """(filename, text). An Arduino sketch for a microcontroller, a Python script for a Raspberry Pi. Built from one
    pattern per device; every reading is printed to the serial monitor and shown on the display if there is one."""
    by = {s["block"]: s for s in subs}
    pins = {(r["device"], r["signal"]): r["pin"] for r in pp.get("pins", [])}
    devs = [p for s in subs for p in s["parts"]]
    has = lambda w: any(w in (p["id"] + " " + p["name"]).lower() for p in devs)

    def pin(sig: str, dev: str = "") -> str:
        for (d, s), p in pins.items():
            if sig.lower() in s.lower() and dev.lower() in d.lower():
                return str(p)
        return "0 /* set */"
    if pp.get("board_id") == "raspberry-pi":
        return "scan.py", _pi_script(by, pins, spec)
    board = (pp.get("board") or "").lower()
    esp32 = "esp32" in board
    inc, libs, glob, setup, loop, show = ["Arduino.h", "Wire.h"], [], [], [], [], []
    interval = spec.value("interval_s")
    stepper = None
    if has("28byj") or has("uln2003"):
        stepper = "half4"
        inc.append("AccelStepper.h"); libs.append("AccelStepper")
        glob.append(f"AccelStepper motor(AccelStepper::HALF4WIRE, {pin('IN1')}, {pin('IN3')}, {pin('IN2')}, "
                    f"{pin('IN4')});")
        setup += ["motor.setMaxSpeed(500);", "motor.setAcceleration(200);"]
    elif has("a4988") or has("tmc2209") or has("drv8825"):
        stepper = "driver"
        inc.append("AccelStepper.h"); libs.append("AccelStepper")
        glob += [f"AccelStepper motor(AccelStepper::DRIVER, {pin('STEP')}, {pin('DIR')});",
                 f"const int EN_PIN = {pin('EN')};"]
        setup += ["pinMode(EN_PIN, OUTPUT);", "digitalWrite(EN_PIN, LOW);  // driver on",
                  "motor.setMaxSpeed(800);      // steps per second: set from the travel speed in the report",
                  "motor.setAcceleration(400);"]
    if has("bme280"):
        inc.append("Adafruit_BME280.h"); libs.append("Adafruit BME280 Library")
        glob.append("Adafruit_BME280 bme;")
        setup.append('if (!bme.begin(0x76) && !bme.begin(0x77)) Serial.println("BME280 not found");')
        loop += ["float tC = bme.readTemperature();", "float rh = bme.readHumidity();",
                 "float hPa = bme.readPressure() / 100.0F;"]
        show += [("tC", "C"), ("rh", "%RH"), ("hPa", "hPa")]
    elif has("sht4"):
        inc.append("Adafruit_SHT4x.h"); libs.append("Adafruit SHT4x Library")
        glob.append("Adafruit_SHT4x sht4;")
        setup.append('if (!sht4.begin()) Serial.println("SHT4x not found");')
        loop += ["sensors_event_t hum, temp;", "sht4.getEvent(&hum, &temp);", "float tC = temp.temperature;",
                 "float rh = hum.relative_humidity;"]
        show += [("tC", "C"), ("rh", "%RH")]
    elif has("dht22"):
        inc.append("DHT.h"); libs.append("DHT sensor library")
        glob.append(f"DHT dht({pin('signal', 'dht')}, DHT22);")
        setup.append("dht.begin();")
        loop += ["float tC = dht.readTemperature();", "float rh = dht.readHumidity();"]
        show += [("tC", "C"), ("rh", "%RH")]
    if has("hx711"):
        inc.append("HX711.h"); libs.append("HX711 (Bogdan Necula)")
        glob += ["HX711 scale;", "float CAL = 420.0;   // set: put a known weight on, CAL = reading / grams"]
        setup += [f"scale.begin({pin('DOUT')}, {pin('SCK')});", "scale.set_scale(CAL);", "scale.tare();"]
        loop.append("float grams = scale.get_units(5);")
        show.append(("grams", "g"))
    if has("vl53l0x"):
        inc.append("Adafruit_VL53L0X.h"); libs.append("Adafruit_VL53L0X")
        glob.append("Adafruit_VL53L0X lox;")
        setup.append('if (!lox.begin()) Serial.println("VL53L0X not found");')
        loop += ["VL53L0X_RangingMeasurementData_t m;", "lox.rangingTest(&m, false);", "float mm = m.RangeMilliMeter;"]
        show.append(("mm", "mm"))
    elif has("hc-sr04"):
        glob += [f"const int TRIG = {pin('signal 1', 'hc-sr04')};", f"const int ECHO = {pin('signal 2', 'hc-sr04')};"]
        setup += ["pinMode(TRIG, OUTPUT);", "pinMode(ECHO, INPUT);"]
        loop += ["digitalWrite(TRIG, LOW); delayMicroseconds(2); digitalWrite(TRIG, HIGH); delayMicroseconds(10);",
                 "digitalWrite(TRIG, LOW);", "float mm = pulseIn(ECHO, HIGH, 30000) * 0.343 / 2.0;"]
        show.append(("mm", "mm"))
    if has("pir"):
        glob.append(f"const int PIR = {pin('signal', 'pir')};")
        setup.append("pinMode(PIR, INPUT);")
        loop.append("float motion = digitalRead(PIR);")
        show.append(("motion", "(1 = motion)"))
    if has("soil"):
        analog = any(r["bus"] == "ADC" and "soil" in r["device"].lower() for r in pp.get("pins", []))
        if analog:
            glob.append(f"const int SOIL = {pin('analog', 'soil')};")
            loop.append("float soil = analogRead(SOIL);   // dry reads high on a capacitive probe: calibrate in water")
            show.append(("soil", "raw"))
    if has("ssd1306"):
        inc += ["Adafruit_GFX.h", "Adafruit_SSD1306.h"]; libs.append("Adafruit SSD1306")
        glob.append("Adafruit_SSD1306 oled(128, 64, &Wire, -1);")
        setup += ["oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);", "oled.setTextColor(SSD1306_WHITE);"]
    elif has("1602") or has("lcd"):
        inc.append("LiquidCrystal_I2C.h"); libs.append("LiquidCrystal I2C (Frank de Brabander)")
        glob.append("LiquidCrystal_I2C lcd(0x27, 16, 2);   // set: 0x20 to 0x27 on the backpack's jumpers")
        setup += ["lcd.init();", "lcd.backlight();"]
    if "user_input" in by:
        n = int(by["user_input"]["params"].get("qty", 1))
        for i in range(n):
            glob.append(f"const int BTN{i + 1} = {pin(f'button {i + 1}')};")
            setup.append(f"pinMode(BTN{i + 1}, INPUT_PULLUP);")
        if has("hx711"):
            loop.insert(0, "if (digitalRead(BTN1) == LOW) { scale.tare(); delay(300); }   // tare")
    if has("neopixel") or has("ws2812"):
        inc.append("Adafruit_NeoPixel.h"); libs.append("Adafruit NeoPixel")
        n_led = next((int((p["record"].get("specs") or {}).get("count") or 16) for p in devs if p["family"] == "led"), 16)
        glob.append(f"Adafruit_NeoPixel leds({n_led}, {pin('signal', 'neopixel')}, NEO_GRB + NEO_KHZ800);")
        setup += ["leds.begin();", "leds.fill(leds.Color(255, 255, 255));", "leds.show();"]
    if has("ds3231"):
        inc.append("RTClib.h"); libs.append("RTClib")
        glob.append("RTC_DS3231 rtc;")
        setup.append('if (!rtc.begin()) Serial.println("DS3231 not found");')
    if has("buzzer"):
        glob.append(f"const int BUZZER = {pin('signal', 'buzzer')};")
        setup.append("pinMode(BUZZER, OUTPUT);")
        if has("pir"):
            loop.append("digitalWrite(BUZZER, motion > 0 ? HIGH : LOW);")
    def bpin(block: str, sig: str = "") -> str | None:
        r = next((r for r in pp.get("pins", []) if r.get("block") == block and sig.lower() in r["signal"].lower()),
                 None)
        return str(r["pin"]) if r else None
    has_temp = any(v == "tC" for v, _ in show)
    if has("ds18b20") and not has_temp:
        inc += ["OneWire.h", "DallasTemperature.h"]; libs += ["OneWire", "DallasTemperature"]
        glob += [f"OneWire oneWire({pin('signal', 'ds18b20')});", "DallasTemperature probe(&oneWire);"]
        setup.append("probe.begin();")
        loop += ["probe.requestTemperatures();", "float tC = probe.getTempCByIndex(0);"]
        show.append(("tC", "C"))
        has_temp = True
    if "heater" in by and bpin("heater"):
        hold = by["heater"]["numbers"].get("hold_temp_c", 60)
        glob += [f"const int HEAT = {bpin('heater')};", f"float SET_C = {hold:g};   // set: the temperature to hold"]
        setup += ["pinMode(HEAT, OUTPUT);", "digitalWrite(HEAT, LOW);"]
        loop.append("if (tC < SET_C - 1.0) digitalWrite(HEAT, HIGH); else if (tC > SET_C + 1.0) digitalWrite(HEAT, LOW);"
                    "   // on-off control with a 2 degC band" if has_temp else
                    "digitalWrite(HEAT, HIGH);   // no temperature sensor read: add one before leaving it on")
    if "fluid_pump" in by and bpin("fluid_pump"):
        glob += [f"const int PUMP = {bpin('fluid_pump')};",
                 "int DRY = 2000;   // set: the soil reading when it needs water (read it in dry soil)"]
        setup += ["pinMode(PUMP, OUTPUT);", "digitalWrite(PUMP, LOW);"]
        cond = "soil > DRY" if any(v == "soil" for v, _ in show) else "true"
        loop.append(f"if ({cond}) {{ digitalWrite(PUMP, HIGH); delay(3000); digitalWrite(PUMP, LOW); delay(60000); }}"
                    "   // water for 3 s, then let it soak in for a minute before reading again")
    level = "user_input" in by and int(by["user_input"]["params"].get("qty", 1)) >= 2
    if "fan" in by and bpin("fan"):
        glob += [f"const int FAN = {bpin('fan')};", "int level = 128;   // 0 to 255"]
        setup.append("pinMode(FAN, OUTPUT);")
        if level:
            loop.append("if (digitalRead(BTN1) == LOW) level = min(255, level + 32); "
                        "if (digitalRead(BTN2) == LOW) level = max(0, level - 32);   // faster / slower")
        loop += ["analogWrite(FAN, level);", "delay(150);   // button repeat rate"]
    if (has("neopixel") or has("ws2812")) and level and "fan" not in by:
        glob.append("int level = 128;   // brightness 0 to 255")
        loop += ["if (digitalRead(BTN1) == LOW) level = min(255, level + 32); "
                 "if (digitalRead(BTN2) == LOW) level = max(0, level - 32);   // brighter / dimmer",
                 "leds.setBrightness(level);", "leds.fill(leds.Color(255, 255, 255));", "leds.show();",
                 "delay(150);"]
    if "wheel_drive" in by and bpin("wheel_drive", "IN1"):
        glob += [f"const int IN1 = {bpin('wheel_drive', 'IN1')}, IN2 = {bpin('wheel_drive', 'IN2')}, "
                 f"IN3 = {bpin('wheel_drive', 'IN3')}, IN4 = {bpin('wheel_drive', 'IN4')};",
                 "void drive(int left, int right) {   // -255 to 255 per side",
                 "  analogWrite(IN1, left > 0 ? left : 0); analogWrite(IN2, left < 0 ? -left : 0);",
                 "  analogWrite(IN3, right > 0 ? right : 0); analogWrite(IN4, right < 0 ? -right : 0);", "}"]
        setup += ["pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);"]
        line = next((r for r in pp.get("pins", []) if r.get("block") == "sensing" and
                     re.search(r"reflectance|line", r["device"], re.I)), None)
        if line:
            glob.append(f"const int LINE = {line['pin']};")
            setup.append("pinMode(LINE, INPUT);")
            loop.append("if (digitalRead(LINE)) drive(160, 60); else drive(60, 160);   // edge-follow the line")
        elif any(v == "mm" for v, _ in show):
            loop.append("if (mm > 0 && mm < 200) drive(-150, 150); else drive(180, 180);   // turn away from obstacles")
        else:
            loop.append("drive(180, 180);")
    if stepper and "rotary_axis" in by:
        steps = by["rotary_axis"]["numbers"].get("steps_per_rev") or 2048
        deg = by["rotary_axis"]["numbers"].get("view_step_deg") or 10
        glob += [f"const long STEPS_PER_REV = {int(float(steps) * (2 if stepper == 'half4' else 1))};"
                 "   // half steps on a 28BYJ-48", f"const float VIEW_DEG = {deg};",
                 "void triggerCamera() { /* take the photo here: see the build book's camera step */ }"]
        loop += ["motor.move((long)(STEPS_PER_REV * VIEW_DEG / 360.0));", "motor.runToPosition();",
                 "delay(800);   // let the object settle", "triggerCamera();"]
    elif stepper and "linear_axis" in by:
        travel = by["linear_axis"]["numbers"].get("travel_mm", 500)
        spm = by["linear_axis"]["numbers"].get("steps_per_mm") or 1 / by["linear_axis"]["numbers"]["resolution_mm"]
        glob.append(f"const long TRAVEL_STEPS = {int(travel * spm)};   // {travel:g} mm at {spm:g} steps per mm")
        if "user_input" in by:
            loop += ["if (digitalRead(BTN1) == LOW) { motor.moveTo(motor.currentPosition() == 0 ? TRAVEL_STEPS : 0); "
                     "delay(300); }   // start a move to the other end"]
        else:
            loop.append("if (motor.distanceToGo() == 0) motor.moveTo(motor.currentPosition() == 0 ? TRAVEL_STEPS : 0);")
        loop.append("motor.run();")
    if show:
        loop.append("// print every reading, then show it")
        for v, u in show:
            loop.append(f'Serial.print({v}); Serial.print(" {u}  ");')
        loop.append("Serial.println();")
        if has("ssd1306"):
            loop += ["oled.clearDisplay();", "oled.setTextSize(2);", "oled.setCursor(0, 0);"]
            loop += [f'oled.print({v}, 1); oled.println(" {u}");' for v, u in show[:3]]
            loop.append("oled.display();")
        elif has("1602") or has("lcd"):
            loop += ["lcd.clear();"] + [f'lcd.setCursor(0, {i}); lcd.print({v}, 1); lcd.print(" {u}");'
                                         for i, (v, u) in enumerate(show[:2])]
    wifi = spec.has("wifi") and esp32
    if wifi:
        inc.append("WiFi.h")
        glob += ['const char* SSID = "your-network";   // set', 'const char* PASS = "your-password";  // set']
        loop += ["WiFi.begin(SSID, PASS);", "for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) delay(100);",
                 "// send the readings here: an HTTP POST or an MQTT publish to your server"]
    if interval and esp32:
        loop += [f"esp_sleep_enable_timer_wakeup({int(interval)}ULL * 1000000ULL);   // every {interval:g} s",
                 "esp_deep_sleep_start();"]
    elif interval:
        loop.append(f"delay({int(interval * 1000)}UL);")
    elif show and not stepper:
        loop.append("delay(200);")
    head = ["// Benchwright firmware starting point for: " + spec.request,
            "// Board: " + str(pp.get("board")),
            "// Libraries (Arduino Library Manager): " + (", ".join(dict.fromkeys(libs)) or "none"),
            "// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing."]
    body = head + [f"#include <{i}>" for i in dict.fromkeys(inc)] + [""] + glob + \
        ["", "void setup() {", "  Serial.begin(115200);", "  Wire.begin();"] + ["  " + x for x in setup] + \
        ["}", "", "void loop() {"] + ["  " + x for x in loop] + ["}"]
    return "firmware.ino", "\n".join(body) + "\n"


def _pi_script(by, pins, spec) -> str:
    steps = (by.get("rotary_axis") or {}).get("numbers", {}).get("steps_per_rev", 2048)
    deg = (by.get("rotary_axis") or {}).get("numbers", {}).get("view_step_deg", 10)
    ins = [pins.get(k) for k in sorted(pins) if k[1].startswith("IN")]
    return f'''"""Benchwright scan script for: {spec.request}
Runs on the Raspberry Pi: turns the table {deg} degrees, takes a photo with the camera module, repeats for a full
turn. Needs: sudo apt install python3-picamera2 python3-gpiozero. Pins match 05_electronics/wiring.md (BCM)."""
import time
from gpiozero import OutputDevice
from picamera2 import Picamera2

PINS = {[int(p) for p in ins if p and str(p).isdigit()] or [17, 27, 22, 23]}   # ULN2003 IN1..IN4
SEQ = [[1,0,0,0],[1,1,0,0],[0,1,0,0],[0,1,1,0],[0,0,1,0],[0,0,1,1],[0,0,0,1],[1,0,0,1]]   # half steps
STEPS_PER_REV = {int(steps) * 2}
VIEW_DEG = {deg}
coils = [OutputDevice(p) for p in PINS]
cam = Picamera2(); cam.configure(cam.create_still_configuration()); cam.start(); time.sleep(2)

def turn(n):
    for i in range(n):
        for c, v in zip(coils, SEQ[i % 8]):
            c.value = v
        time.sleep(0.002)
    for c in coils:
        c.off()

views = int(360 / VIEW_DEG)
for k in range(views):
    cam.capture_file(f"view_{{k:03d}}.jpg")
    turn(int(STEPS_PER_REV * VIEW_DEG / 360))
    time.sleep(0.8)
print(f"{{views}} photos taken: load them into Meshroom (AliceVision) or another photogrammetry tool")
'''
