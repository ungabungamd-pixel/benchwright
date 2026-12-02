// Benchwright firmware starting point for: a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display
// Board: UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop))
// Libraries (Arduino Library Manager): HX711 (Bogdan Necula)
// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing.
#include <Arduino.h>
#include <Wire.h>
#include <HX711.h>

HX711 scale;
float CAL = 420.0;   // set: put a known weight on, CAL = reading / grams
const int BTN1 = 3;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  scale.begin(2, 0 /* set */);
  scale.set_scale(CAL);
  scale.tare();
  pinMode(BTN1, INPUT_PULLUP);
}

void loop() {
  if (digitalRead(BTN1) == LOW) { scale.tare(); delay(300); }   // tare
  float grams = scale.get_units(5);
  // print every reading, then show it
  Serial.print(grams); Serial.print(" g  ");
  Serial.println();
  delay(200);
}
