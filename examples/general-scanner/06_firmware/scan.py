"""Benchwright scan script for: a 3D scanner for small objects
Runs on the Raspberry Pi: turns the table 10 degrees, takes a photo with the camera module, repeats for a full turn.
Needs: sudo apt install python3-picamera2 python3-gpiozero; pip install rpi_ws281x adafruit-circuitpython-vl53l0x.
Pins match 05_electronics/wiring.md (BCM numbers)."""
import time
from gpiozero import Button, OutputDevice
from picamera2 import Picamera2

STEP, DIR, EN = OutputDevice(17), OutputDevice(27), OutputDevice(22)   # the driver's inputs
STEPS_PER_REV = 3200   # full steps x the microstepping set on the driver

def turn(n):
    EN.off()   # the driver is on while EN is low
    DIR.on()
    for _ in range(n):
        STEP.on(); time.sleep(0.0005); STEP.off(); time.sleep(0.0005)

from rpi_ws281x import PixelStrip, Color   # run with sudo: the LEDs need the PWM hardware
LEDS = PixelStrip(8, 18); LEDS.begin()

def lights(on):
    for i in range(LEDS.numPixels()):
        LEDS.setPixelColor(i, Color(255, 255, 255) if on else Color(0, 0, 0))
    LEDS.show()

import board, busio, adafruit_vl53l0x
TOF = adafruit_vl53l0x.VL53L0X(busio.I2C(board.SCL, board.SDA))
OBJECT_MM = 150   # set: an object on the platter reads closer than this

BUTTONS = [Button(23), Button(24)]   # the first starts a scan
cam = Picamera2(); cam.configure(cam.create_still_configuration()); cam.start(); time.sleep(2)
VIEW_DEG = 10

BUTTONS[1].when_pressed = lambda: turn(int(STEPS_PER_REV / 8))   # the second nudges the platter round


def scan(run):
    views = int(360 / VIEW_DEG)
    lights(True)
    for k in range(views):
        cam.capture_file(f"{run}_view_{k:03d}.jpg")
        turn(int(STEPS_PER_REV * VIEW_DEG / 360))
        time.sleep(0.8)   # let the object settle
    lights(False)
    print(f"{views} photos taken: load them into Meshroom (AliceVision) or another photogrammetry tool")


run = 0
while True:
    BUTTONS[0].wait_for_press()
    if TOF.range > OBJECT_MM:
        print('nothing on the platter:', TOF.range, 'mm')
        continue
    run += 1
    scan(f"scan{run}")
