"""The sub-assembly vocabulary: every block type the general path can size, what it is for, the parts it is made of
and what each part does, and the request words that call for it.

A planner model's breakdown must use these block types (its schema is an enum of them), so every sub-assembly it
names is one the harness has a sizer and CAD for. The part roles are the "parts and functions" stage: a block's
parts are the roles below, each filled by a catalog part, a printed part or a stock item in selection.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# block -> title, what it does, part roles (role, function), trigger words (regex) for the rule breakdown
BLOCKS: dict[str, dict] = {
    "structure": {
        "title": "frame or structure", "does": "carries the loads and holds the other parts where they work",
        "parts": [("printed frame", "the load path: sized from the forces on it by beam bending"),
                  ("fasteners", "join the printed parts and hold bought parts to them")],
        "trigger": r"\b(?:frames?|stands?|mounts?|brackets?|holders?|base|chassis|hooks?|racks?|shel(?:f|ves)|towers?|"
                   r"hoppers?|lamps?|arms?)\b"},
    "enclosure": {
        "title": "electronics enclosure", "does": "holds and protects the electronics, with openings for ports, "
                                                   "controls, sensors and air",
        "parts": [("printed box and lid", "walls, standoffs and lid drawn around the chosen boards"),
                  ("screws and inserts", "hold the lid and the boards")],
        "trigger": None},
    "controller": {
        "title": "controller", "does": "reads the inputs and drives the outputs; runs the firmware",
        "parts": [("microcontroller board", "the cheapest board with the pins, buses and radio the design needs")],
        "trigger": None},
    "power": {
        "title": "power", "does": "supplies every rail for as long as the request asks",
        "parts": [("battery or supply", "energy for the runtime, or a wall supply"),
                  ("regulator or charger", "makes the rails the parts need, charges the battery")],
        "trigger": None},
    "rotary_axis": {
        "title": "rotary axis", "does": "turns a load to a position or at a speed",
        "parts": [("motor", "the torque and step size the load needs"), ("motor driver", "switches the motor current"),
                  ("bearing", "carries the load so the motor only turns it"),
                  ("printed platter or rotor", "the part that turns")],
        "trigger": r"\brotat|turntable|spin|turns?\b|dispens|auger|wind(?:s|er)?\b|crank"},
    "linear_axis": {
        "title": "linear axis", "does": "moves a carriage along a straight line",
        "parts": [("rail", "guides the carriage straight"), ("carriage and wheels", "carries the load along the rail"),
                  ("motor", "the force and speed the carriage needs"), ("motor driver", "switches the motor current"),
                  ("belt or lead screw", "turns the motor's rotation into travel")],
        "trigger": r"\bslider|slides?|(?<!linear )\btravel|\brail|gantry|linear (?:axis|stage|rail|motion)\b"},
    "linear_actuator": {
        "title": "linear actuator", "does": "pushes, pulls or lifts something in a straight line over a stroke",
        "parts": [("linear actuator", "the force over the stroke"),
                  ("motor driver", "runs it out and back (an H-bridge)")],
        "trigger": r"\blinear actuators?|\bactuators?\b|push(?:es)? (?:it |the \w+ )?(?:open|up|out)\b|\braises?\b|"
                   r"\blowers?\b|\blifts? (?:the|a)\b|tilts? (?:the|a) (?:lid|panel|bed)\b"},
    "solenoid": {
        "title": "solenoid", "does": "a short, fast push or pull: a latch, a striker, a plunger",
        "parts": [("solenoid", "the force at its stroke"), ("MOSFET switch", "switches its coil, with a flyback diode")],
        "trigger": r"\bsolenoids?|\bstrikers?\b|\bplungers?\b|\bknocks?\b|\btaps? (?:on|the)\b"},
    "wheel_drive": {
        "title": "wheel drive", "does": "drives a vehicle on its wheels",
        "parts": [("gearmotors", "torque at the wheels for the speed and slope"), ("wheels", "grip and size"),
                  ("motor driver", "switches the motor current")],
        "trigger": r"\bwheels?|drives? around|robot car|rover\b"},
    "arm": {
        "title": "articulated arm", "does": "reaches a point and holds the load there through a chain of servo joints",
        "parts": [("joint servo", "each joint's torque, sized from the tip in: a joint carries everything beyond it"),
                  ("printed links", "the arm segments between the joints")],
        # what it already is: a planner's joint, link or shoulder by name is part of it
        "covers": r"\b(?:joints?\s*\d*|links?\s*\d*|shoulder|elbow|wrist|base (?:rotation|servo|motor|joint)|"
                  r"(?:arm|joint) (?:servos?|motors?|actuators?)\s*\d*)\b",
        # a "lift a 200 g ..." or "raise" on an arm is the arm's own work, not a separate actuator
        "replaces": ["linear_actuator", "positioner"],
        "trigger": r"\b(?:robot(?:ic)? arms?|manipulators?|(?:\d+|one|two|three|four|five|six|seven)[- ]?"
                   r"(?:joints?|dof|axis arm|axes arm)|degrees? of freedom|shoulder|elbow)\b"},
    "positioner": {
        "title": "positioner (servo)", "does": "moves a flap, latch or arm to a set angle",
        "parts": [("servo", "the torque at the arm length"), ("printed horn or arm", "the moving part")],
        "trigger": r"\b(?:latch(?:es)?|flaps?|lid that opens|opens? and closes?|locks?|unlock\w*|point(?:s|ing)? at|"
                   r"tilts?|pan)\b"},
    "sensing": {
        "title": "sensors", "does": "measures what the request names",
        "parts": [("sensor", "the cheapest sensor that covers the quantity, range and accuracy")],
        "trigger": r"\bsens|measur|monitor|detect|temperature|humidity|pressure|distance|motion|moisture|light level|"
                   r"current|tilt|vibration|thermometer|hygrometer|barometer|walks? (?:in|by|past)|someone|intruder|"
                   r"obstacles?|soil is dry|when the soil|counts?|visits?|line[- ]follow\w*|follows? (?:a |the )?"
                   r"(?:black )?line\b"},
    "weighing": {
        "title": "weighing", "does": "measures a weight with a strain-gauge load cell",
        "parts": [("load cell", "capacity at or above the heaviest load"),
                  ("load-cell amplifier", "reads the bridge with enough resolution")],
        "trigger": r"\bweigh|scale\b|load cell"},
    "imaging": {
        "title": "camera", "does": "takes images with the resolution the job needs",
        "parts": [("camera module", "pixels and field of view for the detail asked for")],
        "trigger": r"\bcamera|photo|image|picture|video|scan(?:s|ner|ners|ning)?\b|photogrammetry"},
    "illumination": {
        "title": "lighting", "does": "lights the subject or the room",
        "parts": [("LEDs", "light where it is needed")],
        "trigger": r"\b(?:lamp|light(?:ing|s)?|leds?|glow\w*|illuminat\w*)\b"},
    "display": {
        "title": "display", "does": "shows readings to the user",
        "parts": [("display module", "enough characters or pixels for the readings")],
        "trigger": r"\bdisplay|screen|shows?|readout\b"},
    "user_input": {
        "title": "controls", "does": "lets the user start, stop, set or zero it",
        "parts": [("buttons", "one per action")],
        "trigger": r"\bbuttons?|knob|switch(?:es)?\b|control panel|tare|dimm(?:er|able|ing)|adjustable brightness|door ?bell|"
                   r"speed control|press(?:es)?\b"},
    "alert": {
        "title": "alert", "does": "makes a sound or sends a message when something happens",
        "parts": [("buzzer", "sound at the device")],
        "trigger": r"\balarm|alert|beep|buzz|warns?|door ?bell|chime|rings?\b"},
    "timekeeping": {
        "title": "clock", "does": "keeps the time through a power cut",
        "parts": [("real-time clock", "keeps time on a coin cell")],
        "trigger": r"\bschedul|times? a day|every day|daily|at \d+ ?(?:am|pm)|clock|alarm clock\b"},
    "storage": {
        "title": "data storage", "does": "stores readings on a memory card",
        "parts": [("microSD module", "writes the readings to a card")],
        "trigger": None},
    "fluid_pump": {
        "title": "pump", "does": "moves liquid at the flow and head asked for",
        "parts": [("pump", "flow at the head"), ("tubing", "carries the water"),
                  ("MOSFET switch", "lets a 3.3 V pin switch the pump current")],
        "trigger": r"\bpump|water(?:s|ing)?\b|irrigat|aquarium|fountain"},
    "heater": {
        "title": "heater", "does": "keeps something warm at a set temperature",
        "parts": [("heater pad", "power for the heat it loses at that temperature"),
                  ("MOSFET switch", "lets the controller switch the heater"),
                  ("temperature sensor", "closes the loop")],
        "trigger": r"\bwarm(?:er|s|ing)?\b|heat(?:er|ed|s|ing)?\b|keeps? .* hot"},
    "fan": {
        "title": "fan", "does": "moves air",
        "parts": [("fan", "airflow"), ("MOSFET switch", "switches the fan")],
        "trigger": r"\bfans?\b|air ?flow|ventilat|cool(?:s|ing|er)?\b"},
    "elastic_launcher": {
        "title": "elastic launcher", "does": "stores energy in stretched elastic and gives it to a projectile",
        "parts": [("elastic bands", "stretched at full draw, store the shot's energy"),
                  ("pouch", "holds the shot and releases it")],
        "trigger": r"\bslingshot|catapult|launcher|elastic|rubber band\b"},
    "ammo": {
        "title": "ammunition", "does": "the projectile",
        "parts": [("shot", "mass and size the bands are matched to")],
        "trigger": None},
    "lift": {
        "title": "lift", "does": "holds the build up in the air with its own rotors and flies it",
        "parts": [("motors", "spin the propellers fast enough for twice the weight in thrust"),
                  ("propellers", "turn motor power into thrust"),
                  ("speed controller", "switches the battery current to each motor"),
                  ("flight controller", "keeps it level and flies it"),
                  ("flight battery", "energy for the flight time asked"),
                  ("frame", "holds the motors at their spacing and carries everything")],
        # what its bought parts already are or carry: a planner's sub-assembly by one of these names is part of it
        # (a flight controller has the IMU, barometer and OSD on board; the ESC drives the motors)
        "covers": r"\b(?:imu|gyro\w*|accelerometers?|baro(?:meter)?s?|osd|escs?|esc\d|motors?\d*|propellers?\d*|"
                  r"props?\d*|flight (?:controller|battery|stack)|fc|frame|arms?|stack)\b",
        # words that say what it does count anywhere; names of the thing itself count only as the head noun of
        # the request's title ("a drone with a claw" is one; "a drone landing pad" is a pad)
        "trigger": r"\b(?:flies|flying|hovers?|hovering|airborne)\b|\b(?:can|that|to|will|it|and)\s+fly\b",
        "head": r"^(?:drones?|quad(?:copter|rotor)?s?|multi-?(?:rotor|copter)s?|hexacopters?|octocopters?|uavs?)$"},
    "navigation": {
        "title": "navigation", "does": "knows where it is and which way it points",
        "parts": [("GNSS receiver with compass", "position and heading")],
        "trigger": r"\b(?:gps|gnss|waypoints?|returns? home|return to home|position hold|holds? (?:its )?position|"
                   r"autonomous(?:ly)?|missions?)\b"},
    "radio_link": {
        "title": "radio control link", "does": "lets a person steer it from a handheld transmitter",
        "parts": [("radio receiver", "receives the stick commands"),
                  ("radio transmitter", "the handheld controller (needed to operate it)")],
        "trigger": r"\b(?:remote[- ]control(?:led)?|radio[- ]control(?:led)?|transmitter|rc|pilot(?:ed)?)\b"},
    "fpv_video": {
        "title": "FPV video", "does": "sends a live picture from the camera on board to goggles the pilot wears",
        "parts": [("FPV camera", "the picture the pilot flies by"),
                  ("video transmitter", "sends it on 5.8 GHz"),
                  ("FPV goggles", "show it to the pilot (needed to fly by the camera)")],
        "trigger": r"\bfpv\b|first[- ]person|\bgoggles?\b|\bvr\b|\bheadset\b|live (?:video|view|feed)|"
                   r"video (?:feed|link|stream|downlink)"},
    "grip": {
        "title": "gripper", "does": "grabs an object, holds it by friction while moving, and lets it go",
        "parts": [("gripper servo", "closes the jaws with the force the object needs"),
                  ("printed jaws", "the fingers that touch the object")],
        "trigger": r"\b(?:claws?|grab(?:s|bing)?|grip(?:per|s)?|pick(?:s|ing)? up|pincers?|grasp(?:s|ing)?)\b"},
    "fixings": {
        "title": "wall fixings", "does": "fasten the project to a wall or a stud",
        "parts": [("wood screws", "withdrawal strength in the stud above the pull-out force")],
        "trigger": None},
}

CONTROL_NEEDED = {"arm", "lift","navigation", "radio_link", "grip", "heater", "rotary_axis", "linear_axis", "wheel_drive",
                  "positioner", "sensing", "weighing", "imaging", "linear_actuator", "solenoid",
                  "display", "user_input", "alert", "timekeeping", "storage", "fluid_pump", "fan", "illumination"}


def triggered(text: str, title: str | None = None) -> list[str]:
    """Blocks the request's words call for: a block's trigger words anywhere in the request, or its head words as
    the head noun (last word) of the request's title."""
    t = text.lower()
    if title is None:
        from .spec import title_of
        title = title_of(text)
    head = (title.lower().split() or [""])[-1]
    out = [b for b, d in BLOCKS.items()
           if (d.get("trigger") and re.search(d["trigger"], t)) or (d.get("head") and re.search(d["head"], head))]
    for b in list(out):                  # a block that does another's job takes its place ("robot arm" + "lift a")
        for r in BLOCKS[b].get("replaces", []):
            if r in out:
                out.remove(r)
    # an FPV build's camera is the FPV camera: a separate camera only when the request asks for photos or a scan
    if "fpv_video" in out and "imaging" in out and not re.search(r"\bphoto|picture|image|scan|photogrammetry", t):
        out.remove("imaging")
    return out


def block_named(name: str, purpose: str = "") -> str | None:
    """The block a sub-assembly's own name calls for, when exactly one block's trigger words match it ("gps_module"
    is navigation, "vr_controller" is FPV video), else None."""
    words = re.sub(r"[_\-]+", " ", f"{name}").lower()
    hits = [b for b, d in BLOCKS.items() if d.get("trigger") and re.search(d["trigger"], words)]
    return hits[0] if len(hits) == 1 else None


def needs_electronics(blocks: list[str]) -> bool:
    return any(b in CONTROL_NEEDED for b in blocks)
