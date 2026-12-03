// Benchwright firmware starting point for: a motorized camera slider with 60 cm travel for a 1.5 kg camera
// Board: UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop))
// Libraries (Arduino Library Manager): AccelStepper
// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing.
#include <Arduino.h>
#include <Wire.h>
#include <AccelStepper.h>

const int BTN1 = 5;
const int BTN2 = 6;
AccelStepper motor(AccelStepper::DRIVER, 2, 3);
const int EN_PIN = 4;
const long TRAVEL_STEPS = 48000;   // 600 mm at 80 steps per mm


void setup() {
  Serial.begin(115200);
  Wire.begin();
  pinMode(BTN1, INPUT_PULLUP);
  pinMode(BTN2, INPUT_PULLUP);
  pinMode(EN_PIN, OUTPUT);
  digitalWrite(EN_PIN, LOW);  // driver on
  motor.setMaxSpeed(800);      // steps per second: set from the travel speed in the report
  motor.setAcceleration(400);
}

void loop() {
  if (digitalRead(BTN1) == LOW) { motor.moveTo(motor.currentPosition() == 0 ? TRAVEL_STEPS : 0); delay(300); }   // start a move to the other end
  motor.run();
}
