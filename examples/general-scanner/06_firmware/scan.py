"""Benchwright scan script for: a 3D scanner for small objects
Runs on the Raspberry Pi: turns the table 15.0 degrees, takes a photo with the camera module, repeats for a full
turn. Needs: sudo apt install python3-picamera2 python3-gpiozero. Pins match 05_electronics/wiring.md (BCM)."""
import time
from gpiozero import OutputDevice
from picamera2 import Picamera2

PINS = [17, 27, 22, 23]   # ULN2003 IN1..IN4
SEQ = [[1,0,0,0],[1,1,0,0],[0,1,0,0],[0,1,1,0],[0,0,1,0],[0,0,1,1],[0,0,0,1],[1,0,0,1]]   # half steps
STEPS_PER_REV = 8192
VIEW_DEG = 15.0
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
    cam.capture_file(f"view_{k:03d}.jpg")
    turn(int(STEPS_PER_REV * VIEW_DEG / 360))
    time.sleep(0.8)
print(f"{views} photos taken: load them into Meshroom (AliceVision) or another photogrammetry tool")
