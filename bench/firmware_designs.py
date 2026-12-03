"""Design a spread of common microcontroller projects from the test shelf (no network, no model) and print each
run folder, for demo/compile_firmware.py to compile in CI:

    python bench/firmware_designs.py OUT_DIR > dirs.txt
    python demo/compile_firmware.py --install-libs $(cat dirs.txt)

Each request calls for a different mix of firmware blocks (sensors, displays, motors, servos, pumps, relays,
LEDs, sound, Wi-Fi), so a sketch generator change that breaks one block shows up as a compile error here.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REQUESTS = [
    "a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display",
    "a WiFi weather station that logs temperature, humidity and pressure every 5 minutes",
    "an automatic plant waterer for 4 pots that waters when the soil is dry",
    "a dimmable LED desk lamp",
    "a pan tilt camera mount I can aim from my phone",
    "a desk fan with speed control",
    "a kitchen timer with a buzzer",
    "motion activated stair lights",
    "a digital clock with an alarm",
    "a cocktail machine with 4 pumps",
    "a garage door opener I can control from my phone",
    "a smart sprinkler that opens a valve on a schedule",
    "a line following robot car",
    "a conveyor belt that sorts candies by color",
    "motorized blinds that open at sunrise",
    "an electromagnet that picks up steel screws",
    "a vibrating wristband that buzzes when my phone rings",
    "a music player that plays mp3 files from an SD card",
    "a robotic hand with 5 fingers",
    "a motorized camera slider with 60 cm travel",
    # the blocks added since: each compiles on its board, so a sketch error in one shows up here
    "a pet camera I can watch from my phone",
    "a smart doorbell with a camera",
    "an RFID door lock",
    "a 6 key macro pad for video editing shortcuts",
    "a pulse oximeter",
    "a GPS tracker for my bike",
    "a bluetooth controlled RC car",
    "a CO2 monitor for the office",
    "a bicycle speedometer",
    "a theremin",
    "a desk occupancy sensor that logs when I sit down",
    "a plant grow light on a timer",
    "a magic 8 ball",
    "a vending machine for candy with a coin slot",
    "a garden weather station with wind speed",
    "a fridge alarm if the door is left open for a minute",
]


def main(out: Path) -> int:
    from benchwright.design import pipeline
    from tests.shelf import Shelf
    os.environ.setdefault("BENCHWRIGHT_SHOPS", "")
    out.mkdir(parents=True, exist_ok=True)
    for req in REQUESTS:
        d = out / re.sub(r"[^a-z0-9]+", "-", req.lower()).strip("-")[:40]
        try:
            pipeline.run(req, d, llm=None, shops=[Shelf()])
        except Exception as e:  # a design that cannot be built is reported, the rest still compile
            print(f"# {req}: design failed: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        print(d)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "runs/firmware-designs")))
