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
        "trigger": r"\brotat|turntable|\bspin|\bturns?\b(?!\s+(?:\w+\s+){0,3}?(?:on|off)\b)|dispens|auger|"
                   r"\bwind(?:s|er)?\b(?! ?(?:speed|direction|gauge|meter|vane|sensor|turbine|chime|break|shield))|crank"},
    "linear_axis": {
        "title": "linear axis", "does": "moves a carriage along a straight line",
        "parts": [("rail", "guides the carriage straight"), ("carriage and wheels", "carries the load along the rail"),
                  ("motor", "the force and speed the carriage needs"), ("motor driver", "switches the motor current"),
                  ("belt or lead screw", "turns the motor's rotation into travel")],
        "trigger": r"\bslider|slides?|(?<!linear )\btravel|\brail(?!way|road)|gantry|linear (?:axis|stage|rail|motion)\b|"
                   r"\b(?:plotters?|drawbots?|draw(?:ing)? (?:robot|machine)|cnc|engravers?|xy (?:table|stage|plotter)|"
                   r"draws? on|writes? on)\b"},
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
        "trigger": r"\bwheels?|drives? around|robot car|rover\b|\b(?:rc|r/c|remote[- ]control(?:led)?|radio[- ]"
                   r"control(?:led)?|toy|robot(?:ic)?)\s+(?:cars?|trucks?|tanks?|buggy|buggies|crawlers?)\b"},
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
                   r"pen lift|plotters?|drawbots?|draws? on|writes? on|fingers?|robot(?:ic)? hands?|sorts?|sorting|"
                   r"tilts?|pan|shutter(?: button| release)?|laser (?:toy|pointer)|cat laser|barriers?|boom gate|"
                   r"crossing gate|level crossing)\b"},
    "sensing": {
        "title": "sensors", "does": "measures what the request names",
        "parts": [("sensor", "the cheapest sensor that covers the quantity, range and accuracy")],
        "trigger": r"\bsens|measur|monitor|detect|temperature|humidity|pressure|distance|motion|moisture|light level|"
                   r"speedometer|odometer|\bco2\b|carbon dioxide|air quality|\bbreathaly[sz]\w*|breath tester|"
                   r"alcohol (?:tester|sensor|meter|detector)|heart ?rate|\bpulse ?ox\w*|\boximeter|\bspo2\b|"
                   r"current|(?<!pan )(?<!pan-)(?<!pan/)tilt|vibration|thermometer|hygrometer|barometer|walks? (?:in|by|past)|someone|intruder|"
                   r"obstacles?|soil is dry|when the soil|counts?|visits?|line[- ]follow\w*|follows? (?:a |the )?"
                   r"(?:black )?line\b|\b(?:sound|music)[- ]reactive|(?:with|to) (?:the )?music\b|\bclaps?\b|"
                   r"\bclapping\b|noise level|\bmicrophone|\b(?:by|its|their) colou?rs?\b|colou?r sensor|"
                   r"(?:detects?|reads?|sorts?) \w* ?colou?rs?\b|\b(?:gets?|is|too) (?:hot|cold|warm)\b|"
                   r"room (?:is|gets) (?:hot|cold)|\bsunrise|\bsunset|gets dark|\bat dusk|\bat dawn|"
                   r"self[- ]balancing|\bbalanc(?:es|ing)\b|\bdeter\w*|\bscares?\b|\bscaring\b|\brepel\w*|"
                   r"\bkeeps? (?:\w+ ){1,3}(?:off|away|out of)\b|\bshoo\w*|\bthermostats?\b|\bhygrostats?\b"},
    "weighing": {
        "title": "weighing", "does": "measures a weight with a strain-gauge load cell",
        "parts": [("load cell", "capacity at or above the heaviest load"),
                  ("load-cell amplifier", "reads the bridge with enough resolution")],
        "trigger": r"\bweigh|scale\b|load cell"},
    "imaging": {
        "title": "camera", "does": "takes images with the resolution the job needs",
        "parts": [("camera module", "pixels and field of view for the detail asked for")],
        # "video editing", "video calls", a "video game": what the user does on a computer, not a camera to buy
        "trigger": r"\bcamera|photo|image|picture|video(?! ?(?:edit\w*|calls?|conferenc\w*|games?|player|chat))|"
                   r"scan(?:s|ner|ners|ning)?\b|photogrammetry"},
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
                   r"speed control|press(?:es)?\b|\bkeys\b|\bkey ?pads?\b|\bmacro ?pads?\b|\bhot ?keys?\b|"
                   r"\bjoy-?sticks?\b|\bthumb-?sticks?\b"},
    "card_reader": {
        "title": "card reader", "does": "reads an RFID or NFC card or key fob and tells known ones from the rest",
        "parts": [("RFID reader", "reads the 13.56 MHz cards and fobs it comes with")],
        "trigger": r"\brfid\b|\bnfc\b|\bkey ?cards?\b|\bkey ?fobs?\b|\bcard reader\b|\btag reader\b|\bmifare\b"},
    "alert": {
        "title": "alert", "does": "makes a sound or sends a message when something happens",
        "parts": [("buzzer", "sound at the device")],
        # a build that keeps an animal or a person away does it with a sound when it senses them
        "trigger": r"\b(?:alarm\w*|alerts?|beeps?|buzz(?:es|er|ing)?|warns?|door ?bell|chimes?|rings?|deter\w*|"
                   r"scares?|scaring|repel\w*|keeps? (?:\w+ ){1,3}(?:off|away|out of)|shoo\w*)\b"},
    "timekeeping": {
        "title": "clock", "does": "keeps the time through a power cut",
        "parts": [("real-time clock", "keeps time on a coin cell")],
        "trigger": r"\bschedul|times? a day|every day|daily|\b(?:at|from|until|till) \d{1,2}(?::\d\d)? ?(?:am|pm)\b|"
                   r"clock|alarm clock\b|\btimers?\b|\b(?:every|each) (?:morning|evening|night|hour)\b|"
                   r"\b(?:sunrise|sunset) (?:timer|alarm)\b|\b\d+ ?hours? (?:a|per) day\b|\btwice (?:a|per) day\b|"
                   r"\btwice daily\b|\b(?:two|three|four) times (?:a|per) day\b"},
    "storage": {
        "title": "data storage", "does": "stores readings on a memory card",
        "parts": [("microSD module", "writes the readings to a card")],
        "trigger": None},
    "fluid_pump": {
        "title": "pump", "does": "moves liquid at the flow and head asked for",
        "parts": [("pump", "flow at the head"), ("tubing", "carries the water"),
                  ("MOSFET switch", "lets a 3.3 V pin switch the pump current")],
        # watering, not water as a thing ("keeps the water at 26 C" is a heater's job)
        "trigger": r"\bpump|\bwater(?:s|ing|ers?)\b|\bwater (?:the|my|your|plants?|pots?|garden|lawn|flowers)\b|"
                   r"irrigat|fountain"},
    "heater": {
        "title": "heater", "does": "keeps something warm at a set temperature",
        "parts": [("heater pad", "power for the heat it loses at that temperature"),
                  ("MOSFET switch", "lets the controller switch the heater"),
                  ("temperature sensor", "closes the loop")],
        "trigger": r"\bwarm(?:er|s|ing)?\b|heat(?:er|ed|s|ing)?\b|keeps? .* hot|\bdry(?:er|ers|ing)\b|\bdehydrat\w*"},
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
    "relay": {
        "title": "relay switch", "does": "switches something you already own on and off: a lamp, a heater, a "
                                         "garage door opener",
        "parts": [("relay module", "contacts rated for the load's current at its voltage")],
        # the thing switched is the user's own: "my lamp", "my space heater", an appliance, a garage door
        "replaces": ["heater", "fan", "illumination"],
        "trigger": r"\b(?:relays?|appliances?|smart plug|power outlet|mains|garage door|gate opener)\b|"
                   r"\bmy (?:\w+ )?(?:lamps?|lights?|heaters?|fans?|kettle|coffee maker|tv|television|air "
                   r"conditioner|ac unit|christmas lights)\b"},
    "valve": {
        "title": "water valve", "does": "opens and closes a water line that is already under pressure: a tap, a "
                                        "hose, a sprinkler line",
        "parts": [("solenoid valve", "normally closed, so it shuts when power is off"),
                  ("MOSFET switch", "lets a 3.3 V pin switch the coil, with its flyback diode")],
        "replaces": ["fluid_pump"],
        "trigger": r"\b(?:valves?|sprinklers?|hose|garden tap|faucet|drip line|irrigation line)\b"},
    "audio": {
        "title": "audio player", "does": "plays sounds or music from a memory card through a speaker",
        "parts": [("MP3 player", "decodes the files and drives the speaker"), ("speaker", "makes the sound"),
                  ("microSD card", "holds the sound files")],
        "replaces": ["alert"],                # the speaker makes the alert's sound
        "trigger": r"\b(?:speakers?|music player|mp3|plays? (?:music|sounds?|songs?|audio|a sound|a song|"
                   r"messages?)|sound effects?|talks?|talking|voice lines?)\b"},
    "haptic": {
        "title": "vibration", "does": "buzzes against the skin or a surface to get attention",
        "parts": [("vibration motor", "a coin motor small enough to wear"),
                  ("MOSFET switch", "switches the motor current, with its flyback diode")],
        "replaces": ["alert"],
        "trigger": r"\b(?:vibrat(?:e|es|ing|or)|haptic|wristband|wearable)\b"},
    "conveyor": {
        "title": "conveyor belt", "does": "carries objects along a belt at a steady speed",
        "parts": [("gear motor", "the roller torque for the belt's load and friction, at the belt speed"),
                  ("motor driver", "runs the motor and sets its speed"),
                  ("printed rollers and frame", "carry the belt")],
        "trigger": r"\bconveyors?\b|conveyor belt|\bbelt that (?:carries|moves)\b"},
    "blinds": {
        "title": "blind or curtain drive", "does": "winds a roller blind, a curtain cord or a tilt rod open and shut",
        "parts": [("gear motor", "the roller torque to lift the blind, at the speed that opens it in under a minute"),
                  ("motor driver", "runs the motor both ways"),
                  ("printed coupler and bracket", "joins the motor to the roller or rod and holds it at the window")],
        "replaces": ["rotary_axis"],
        "trigger": r"\b(?:blinds|curtains?|roller shades?|window shades?|drapes)\b"},
    "electromagnet": {
        "title": "electromagnet", "does": "holds or picks up steel by switching a magnet on and off",
        "parts": [("electromagnet", "holding force above the heaviest steel part's weight with margin"),
                  ("MOSFET switch", "switches the coil, with its flyback diode")],
        "replaces": ["grip", "solenoid"],
        "trigger": r"\belectro-?magnets?\b|\bmagnetic (?:pick|lift|grip)\w*|lifting magnet"},
    "fixings": {
        "title": "wall fixings", "does": "fasten the project to a wall or a stud",
        "parts": [("wood screws", "withdrawal strength in the stud above the pull-out force")],
        "trigger": None},
}

CONTROL_NEEDED = {"blinds", "conveyor", "electromagnet", "relay", "valve", "audio", "haptic", "arm", "lift", "navigation", "radio_link", "grip", "heater", "rotary_axis", "linear_axis", "wheel_drive",
                  "positioner", "sensing", "weighing", "imaging", "linear_actuator", "solenoid",
                  "display", "user_input", "alert", "timekeeping", "storage", "fluid_pump", "fan", "illumination"}


DOORISH = r"doors?|lids?|hatch(?:es)?|gates?|flaps?|windows?"
# a request that watches a door rather than moving it, and one that commands it
WATCH = (r"\bsensors?\b|\bmonitor|\btells? me\b|\bnotif|\balerts?\b|\balarm\b|\bknow (?:if|when|whether)\b|"
         r"\b(?:is|was|were|been|are|gets|got) (?:left )?(?:open(?:ed)?|closed|shut)\b|\bopen or (?:closed|shut)\b|"
         r"\bleft open\b")
COMMAND = (r"\bopener\b(?! (?:sensor|status))|\b(?:to|can|and|remotely) (?:open|close)\b|\bopens? (?:it|the|my)\b|"
           r"\bcloses? (?:it|the|my)\b|\bbutton\b|\btrigger|\b(?:that |which )?(?:opens|closes) (?:at|when|on|for|"
           r"every|each|by itself|automatically)\b")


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
    # a door, window or gate the request only watches ("a garage door sensor", "tells me if the door is open") is a
    # sensor's job (a reed contact on the frame): nothing moves it, and a garage door's opener relay only when the
    # request opens or closes it
    door = re.search(rf"\b(?:{DOORISH})\b|\bmailbox", t)
    watch = door and re.search(WATCH, t) and not re.search(COMMAND, t)
    if watch and "relay" in out and re.search(r"\bgarage door|\bgate opener", t) and \
            not re.search(BLOCKS["relay"]["trigger"], re.sub(r"garage doors?|gate openers?", " ", t)):
        out.remove("relay")
    if watch and "sensing" not in out:
        out.append("sensing")
    # a door, lid, hatch, gate or flap the build opens or closes needs something to move it: a servo for a light flap
    # or lid, a linear actuator for a door or gate; a door an opener relay works, a lock or a mechanism already
    # named, takes care of itself
    moved = re.search(rf"\b({DOORISH})\b(?: \w+){{0,3}}? (?:that |which |to )?(?:automatically |auto )?"
                      r"(?:opens?|closes?|opening|closing|lifts?|raises?)\b|"
                      rf"\b(?:opens?|closes?|opener for) (?:and closes? )?(?:the |a |my )?(?:\w+ )?({DOORISH})\b|"
                      rf"\bautomatic (?:\w+ )?({DOORISH})\b|\b({DOORISH}) openers?\b", t)
    if moved and not watch and not any(b in out for b in ("positioner", "linear_actuator", "relay", "solenoid", "arm",
                                                          "blinds", "card_reader", "lift")):
        what = next(g for g in moved.groups() if g)
        out.append("linear_actuator" if re.match(r"doors?|gates?|windows?", what) else "positioner")
    # an FPV build's camera is the FPV camera: a separate camera only when the request asks for photos or a scan
    # a liquid dispenser (sanitizer, soap, a drink) pumps its dose; a turning wheel is for things that pour as pieces
    if "rotary_axis" in out and re.search(r"\bsanitiz\w*|\bsoap\b|\blotion\b|\bliquid\b|\bdrinks?\b|\bwater "
                                          r"dispens|\bjuice\b|\bshampoo\b", t) and \
            not re.search(r"\bturntable|\brotat\w*|\bspin", t):
        out.remove("rotary_axis")
        if "fluid_pump" not in out:
            out.append("fluid_pump")
    # an "RC car" driven over Bluetooth, WiFi or a phone app: the controller's own radio is the link, not a hobby
    # radio receiver and transmitter
    if "radio_link" in out and re.search(r"\bbluetooth|\bble\b|\bwi-?fi\b|\bphone\b|\bapp\b", t) and \
            not re.search(r"\btransmitter|\bpilot|\belrs\b|\bcrsf\b|\bfpv\b|\b2\.4 ?ghz radio", t):
        out.remove("radio_link")
    # a build that works the user's own camera (presses its shutter, turns the subject for its photos) buys none
    if "imaging" in out and re.search(r"\bshutter\b|\bfor (?:\w+ ){0,2}(?:photos|pictures|photography|photo ?shoots?|"
                                      r"filming|videos?|time ?lapses?)\b|\bphoto turntable|\bcamera (?:slider|dolly|"
                                      r"mount|rig|holder|stand)\b|\bslider for (?:a |my )?camera", t) and \
            not re.search(r"\bcamera (?:that|which|to) (?:takes?|records?|captures?|watch\w*)|\btakes? (?:a )?(?:photos?|"
                          r"pictures?)\b|\bsecurity camera|\bwebcam|\btime-?lapse camera", t):
        out.remove("imaging")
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
