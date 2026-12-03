# Parts to buy

Cost to build: **$43.99**. Cost to run it (things you need to use it, skip any you already own): **$3.99**.

Every part below is a specific product read from the shop on the date shown. Each spec that matters says why the build needs it and which part of the listing states it, so you can judge a substitute.

## To build it

### Sensor: BME280 3.3V 5V Digital Sensor Temperature Humidity Barometric…

- **What it does:** Measures what the build needs to know. Here: measures humidity, pressure, temperature; it hangs in the radiation shield, in the air it reads.
- **Buy:** 1 x $1.91 at pfdeal (Shop), price read 2026-12-03: [product page](https://www.pfdeal.com/products/bme280-3-3v-5v-digital-sensor-temperature-humidity-barometric-pressure-sensor-module-i2c-spi-1-8-5v-bme280-sensor-module?variant=33038720696395&_gsid=Wm5nP2HnVjVo&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.pfdeal.com/buy/33038720696395:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=Wm5nP2HnVjVo&_gsid=Wm5nP2HnVjVo&context/payment/0/handler=dev.shopify.shop_pay)
- **Why this one:**
  - Checked: measures humidity, pressure, temperature
  - Measures: **temperature, humidity, pressure** (stated in the title)
- **Shipping:** not stated by the shop; added at checkout

### Controller board: ESP-WROOM-32 ESP32 ESP-32S Development Board 2.4GHz Dual-Mode WiFi +…

- **What it does:** The small computer that reads the inputs and drives everything. Here: cheapest board with the pins, buses and radio needed.
- **Buy:** 1 x $8.99 at Amazon (made by AITRIP), price read 2026-12-03: [product page](https://www.amazon.com/dp/B07WCG1PLV)
- **Why this one:**
  - Checked: 10 GPIO, 4 ADC, Wi-Fi
- **Shop:** Amazon, for one cart: RobotShop USA (Shop) was $5.30 less (under $10)

### Battery: IMREN 25RS 18650 2500mAh 20A Battery

- **What it does:** Stores the energy so it runs without a cable. Here: lasts 216 h at 9.24 mA average.
- **Buy:** 1 x $4.99 at 18650Battery (Shop), price read 2026-12-03: [product page](https://18650battery.com/products/imren-25rs-18650-2500mah-20a-battery?variant=48703013159222&_gsid=8kpBvFoBNbus&utm_source=shopify&utm_medium=catalog) · [checkout](https://18650battery.com/buy/48703013159222:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=8kpBvFoBNbus&_gsid=8kpBvFoBNbus&context/payment/0/handler=dev.shopify.shop_pay)
- **Why this one:**
  - Checked: 216.5 h against 168 h x 1.25
  - Capacity: **2500 mAh** (stated in the listing's battery capacity)
- **Shipping:** not stated by the shop; added at checkout

### Battery holder: 18650 Battery Holder with Leads

- **What it does:** Holds the cell and connects it. Here: holds the 18650 cell.
- **Buy:** 1 x $2.95 at Alpha 3D Lab (Shop), price read 2026-12-03: [product page](https://alpha3dlab.com/products/18650-battery-holder-with-leads?variant=50048345735448&_gsid=afVGFqhXjDS2&utm_source=shopify&utm_medium=catalog) · [checkout](https://alpha3dlab.com/buy/50048345735448:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=afVGFqhXjDS2&_gsid=afVGFqhXjDS2&context/payment/0/handler=dev.shopify.shop_pay)
- **Shipping:** not stated by the shop; added at checkout

### Charger: HiLetgo 3pcs TP4056 Type-c USB 5V 1A 18650 Lithium Battery Charger…

- **What it does:** Charges the battery and cuts it off before it is over-drained. Here: charges the cell over USB, with protection.
- **Buy:** 1 x $5.99 at Amazon (made by HiLetgo), price read 2026-12-02: [product page](https://www.amazon.com/dp/B07PKND8KG)
- **Why this one:**
  - Has: **protection**. Cuts the cell off before over-discharge (stated in the title)
- **Shop:** Amazon, for one cart: PCB HERO (Shop) was $5.67 less (under $10)

### 5 V boost: AITRIP 5pcs Type-C MT3608 DC-DC Adjustable Boost Module 2A DC DC…

- **What it does:** Raises the battery's voltage to the 5 V some parts need. Here: 5 V for the 5 V parts from the 3.7 V cell.
- **Buy:** 1 x $5.99 at Amazon (made by AITRIP), price read 2026-12-02: [product page](https://www.amazon.com/dp/B0C6KHYJJN)
- **Why this one:**
  - Checked: boost, 2.0 A x 0.8 against 0.12 A, 5-28 V adjustable, set to 5 V out
- **Shop:** Amazon, for one cart: Eletechsup Ready Stock Factory Store 6-10days to Worldwide (Shop) was $4.76 less (under $10)

## To run it (skip any you already own)

### USB cable: JXMOX USB Type C Cable,USB A to USB C 3A Fast Charging 3.3ft 2-Pack…

- **What it does:** Connects the board to a computer to load the firmware, and to a charger. Here: charges the battery from any USB charger.
- **Buy:** 1 x $3.99 at Amazon (made by JXMOX), price read 2026-12-02: [product page](https://www.amazon.com/dp/B0794M53HQ)
- **Why this one:**
  - Connector: **USB-C**. Fits the charger's usb-c socket (stated in the listing's connector type)

## Tools you need (rules/needs.json)

- **A 3D printer with a bed of at least 220 x 220 mm, or a print service:** the printed parts are in 04_3d/stl; any print service takes those files
- **A soldering iron and solder:** power modules connect by soldered wires
- **A screwdriver set (Phillips and hex keys):** for the screws and inserts
- **A soldering iron with a heat-set insert tip:** presses the brass inserts into the printed box

## Screws and small hardware

- Brass heat-set inserts M3 x 4 mm, 50-pack (Adafruit 4255): 1 x $5.95 ([page](https://www.adafruit.com/product/4255)). 4 used (lid screw inserts in the box corners); a pack of 50
- M3 x 8 mm pan-head Phillips machine screw, 25-pack (Pololu 1076): 1 x $2.38 ([page](https://www.pololu.com/product/1076/specs)). 4 used (4 lid screws); a pack of 25

## Printed parts

- printed enclosure box (PETG, 42 g): $1.00 of filament
- printed enclosure lid (PETG, 18 g): $0.43 of filament
- printed multi-plate radiation shield (print in white) (PETG, 142 g): $3.41 of filament

## Amazon cart

[Add every Amazon part to your cart](https://www.amazon.com/gp/aws/cart/add.html?ASIN.1=B07WCG1PLV&Quantity.1=1&ASIN.2=B07PKND8KG&Quantity.2=1&ASIN.3=B0C6KHYJJN&Quantity.3=1&ASIN.4=B0794M53HQ&Quantity.4=1). Open it signed in to Amazon and confirm; you buy, Benchwright never does.

