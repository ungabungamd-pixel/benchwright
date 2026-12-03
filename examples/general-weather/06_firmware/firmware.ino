// Benchwright firmware starting point for: a WiFi weather station that logs temperature, humidity and pressure every 5 minutes and runs on battery for a week
// Board: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi + Bluetooth Dual Cores Microcontroller Processor Integrated with Antenna RF AMP Filter AP STA (Amazon)
// Libraries (Arduino Library Manager): Adafruit BME280 Library
// Pins match 05_electronics/wiring.md. Set every value marked 'set' before flashing.
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_BME280.h>
#include <WiFi.h>
#include <HTTPClient.h>

Adafruit_BME280 bme;
const char* SSID = "your-network";   // set
const char* PASS = "your-password";  // set
const char* SERVER = "http://192.168.1.10:8000/readings";   // set: where the readings go


void setup() {
  Serial.begin(115200);
  Wire.begin();
  if (!bme.begin(0x76) && !bme.begin(0x77)) Serial.println("BME280 not found");
}

void loop() {
  float tC = bme.readTemperature();
  float rh = bme.readHumidity();
  float hPa = bme.readPressure() / 100.0F;
  // print every reading, then show it
  Serial.print(tC); Serial.print(" C  ");
  Serial.print(rh); Serial.print(" %RH  ");
  Serial.print(hPa); Serial.print(" hPa  ");
  Serial.println();
  WiFi.begin(SSID, PASS);
  for (int i = 0; i < 40 && WiFi.status() != WL_CONNECTED; i++) delay(100);
  if (WiFi.status() == WL_CONNECTED) {   // send the readings as JSON
    HTTPClient http; http.begin(SERVER); http.addHeader("Content-Type", "application/json");
    int code = http.POST(String("{") + "\"tC\":" + String(tC) + "," + "\"rh\":" + String(rh) + "," + "\"hPa\":" + String(hPa) + "}");
    Serial.print("sent: "); Serial.println(code); http.end();
  }
  esp_sleep_enable_timer_wakeup(300ULL * 1000000ULL);   // every 300 s
  esp_deep_sleep_start();
}
