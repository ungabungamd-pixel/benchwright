// Benchwright firmware starting point for: a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display
// Board: Seeed Studio XIAO ESP32C3
// Libraries (Arduino Library Manager): HX711 (Bogdan Necula), LiquidCrystal I2C (Frank de Brabander)
// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing.
#include <Arduino.h>
#include <Wire.h>
#include <HX711.h>
#include <LiquidCrystal_I2C.h>

HX711 scale;
float CAL = 420.0;   // set: put a known weight on, CAL = reading / grams
LiquidCrystal_I2C lcd(0x27, 16, 2);   // set: 0x20 to 0x27 on the backpack's jumpers
const int BTN1 = D2;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  scale.begin(D0, D1);
  scale.set_scale(CAL);
  scale.tare();
  lcd.init();
  lcd.backlight();
  pinMode(BTN1, INPUT_PULLUP);
}

void loop() {
  if (digitalRead(BTN1) == LOW) { scale.tare(); delay(300); }   // tare
  float grams = scale.get_units(5);
  // print every reading, then show it
  Serial.print(grams); Serial.print(" g  ");
  Serial.println();
  lcd.clear();
  lcd.setCursor(0, 0); lcd.print(grams, 1); lcd.print(" g");
  delay(200);
}
