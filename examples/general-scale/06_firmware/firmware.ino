// Benchwright firmware starting point for: a kitchen scale that weighs up to 5 kg with 1 g resolution and shows it on a display
// Board: UNO R3 Official Version ATMEGA16U2+MEGA328P Chip (pfdeal (Shop))
// Libraries (Arduino Library Manager): HX711 (Bogdan Necula), Adafruit SSD1306
// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing.
#include <Arduino.h>
#include <Wire.h>
#include <HX711.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

const int BTN1 = 4;
HX711 scale;
float CAL = 420.0;   // set: put a known weight on, CAL = reading / grams
Adafruit_SSD1306 oled(128, 64, &Wire, -1);


void setup() {
  Serial.begin(115200);
  Wire.begin();
  pinMode(BTN1, INPUT_PULLUP);
  scale.begin(2, 3);
  scale.set_scale(CAL);
  scale.tare();
  if (!oled.begin(SSD1306_SWITCHCAPVCC, 0x3C)) Serial.println("display not found");
  oled.setTextColor(SSD1306_WHITE);
}

void loop() {
  if (digitalRead(BTN1) == LOW) { scale.tare(); delay(300); }   // tare
  float grams = scale.get_units(5);
  // print every reading, then show it
  Serial.print(grams); Serial.print(" g  ");
  Serial.println();
  oled.clearDisplay();
  oled.setTextSize(2);
  oled.setCursor(0, 0);
  oled.print(grams, 1); oled.println(" g");
  oled.display();
  delay(200);
}
