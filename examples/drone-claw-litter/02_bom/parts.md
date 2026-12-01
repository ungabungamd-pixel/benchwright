# Parts to buy

Cost to build: **$427.51**. Cost to run it (things you need to use it, skip any you already own): **$58.19**.

Every part below is a specific product read from the shop on the date shown. Each spec that matters says why the build needs it and which part of the listing states it, so you can judge a substitute.

## To build it

### motor: RCINPOWER EX2809 Plus 800KV 4-6S Brushless Cinelifter Motors

- **Buy:** 4 x $29.99 at Pyrodrone (Shop), read 2026-12-01: [product page](https://pyrodrone.com/products/rcinpower-ex2809-plus-800kv-4-6s-brushless-cinelifter-motors?variant=40981433450539&_gsid=UkdZLii5dXL9&utm_source=shopify&utm_medium=catalog) · [checkout](https://pyrodrone.com/buy/40981433450539:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=UkdZLii5dXL9&_gsid=UkdZLii5dXL9&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** spins a propeller; four of them hold the build up and steer it.
- **Specs that matter:**
  - thrust at full throttle >= 8.23 N (with this motor's own mass): **12.36 N**. Twice the hover thrust leaves half for control and climb. (Stated in: engcalc power_motors.motor_propeller_operating_point)
  - current at full throttle within the motor's rating: **26.5 A vs 68 A**. The motor must not be driven past its stated current. (Stated in: engcalc power_motors.motor_propeller_operating_point)
  - kv 618-1854 rpm/V: **800**. The speed this propeller must reach for the thrust the build needs at this pack voltage. (Stated in: title)
  - cells_max >= 4 S: **6**. Rated for the 4S pack. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

### propeller: Gemfan 1045 Propeller CW CCW for Multi-Rotor Propeller

- **Buy:** 4 x $3.40 at Dronehint.com (Shop), read 2026-12-01: [product page](https://www.dronehint.com/products/gemfan-1045-propeller-cw-ccw-for-multi-rotor-propeller?variant=49300623261879&_gsid=YhgKnmX97kzL&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.dronehint.com/buy/49300623261879:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=YhgKnmX97kzL&_gsid=YhgKnmX97kzL&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** turns motor power into thrust.
- **Specs that matter:**
  - diameter_in == 10 in: **10**. The size every thrust check was run for. (Stated in: title)
  - pitch_in 3-7.5 in: **4.5**. Inside the measured propeller data the thrust checks use. (Stated in: title)
  - rotation all of cw, ccw: **ccw, cw**. Half the rotors spin each way so their torques cancel and the build can hold its heading: the set must have both directions. (Stated in: title)
  - blades one of 2: **2**. Two blades: the measured data is for two-blade propellers. (Stated in: Dronehint.com (Shop): title, [another listing of the same product](https://www.dronehint.com/products/10-1045-2-blade-propeller-props-cw-ccw-pair-for-fpv-quadcopter-drone-rc-plane?variant=48504260329655&_gsid=Z2KjNQg1pkKz&utm_source=shopify&utm_medium=catalog))
- Note: shipping not stated by the shop: added at checkout

### flight battery: SMC HCL-EC 4S 14.8V 9000mAh 100C G10 LiPo Battery

- **Buy:** 1 x $69.95 at New England RC (Shop), read 2026-12-01: [product page](https://newenglandrc.us/products/smc-hcl-ec-4s-9000mah-100c-g10-lipo-battery?variant=44235940986958&_gsid=B91RcHZpkRiR&utm_source=shopify&utm_medium=catalog) · [checkout](https://newenglandrc.us/buy/44235940986958:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=B91RcHZpkRiR&_gsid=B91RcHZpkRiR&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** stores the energy for the flight.
- **Specs that matter:**
  - cells_min == 4 S: **4**. The 4S pack every motor check used. (Stated in: title)
  - cells_max == 4 S: **4**. The 4S pack every motor check used. (Stated in: title)
  - capacity_mah >= 8434 mAh: **9000**. Enough energy for the flight time asked, landing with the reserve. (Stated in: title)
  - c_rating >= 1 C: **100**. Its discharge rating is needed to check the peak current. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

### speed controller: JHEMCU EM40A 40A 4-in-1 Brushless ESC 2-6S 20x20mm

- **Buy:** 1 x $31.99 at SpeedyFPV (Shop), read 2026-12-01: [product page](https://speedyfpv.com/products/jhemcu-em-40a-40a-4-in-1-brushless-esc-2-6s-20x20mm?variant=43028528922838&_gsid=mBiK5kzq13jn&utm_source=shopify&utm_medium=catalog) · [checkout](https://speedyfpv.com/buy/43028528922838:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=mBiK5kzq13jn&_gsid=mBiK5kzq13jn&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** switches the battery current to each motor at the speed the flight controller asks.
- **Specs that matter:**
  - form one of 4in1: **4in1**. One board drives all four motors. (Stated in: title)
  - current_a >= 26.5 A: **40**. Each motor's current at full throttle. (Stated in: title)
  - cells_max >= 4 S: **6**. Rated for the 4S pack. (Stated in: title)
  - mount_mm one of 20.0, 30.5: **20**. A standard stack the flight controller mounts on. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

### frame: iFlight Chimera CX10 10" Frame Kit

- **Buy:** 1 x $119.99 at RaceDayQuads (Shop), read 2026-12-01: [product page](https://www.racedayquads.com/products/iflight-chimera-cx10-10-frame-kit?variant=41060053188721&_gsid=Z3t3gM7F7pyG&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.racedayquads.com/buy/41060053188721:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=Z3t3gM7F7pyG&_gsid=Z3t3gM7F7pyG&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** holds the motors at the right spacing and carries every other part.
- **Specs that matter:**
  - max_prop_in >= 10 in: **10**. The propellers must fit with clearance. (Stated in: title)
  - mass_g >= 1 g: **383**. Its mass goes into the all-up mass. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout

### flight controller: 20x20mm / 30.5x30.5mm F420 MK1 F405 Flight Controller 2-6S 42688P 5V 9V BEC Output Support Betaflight / INAV / Ardupilot for 2-12 Inch RC FPV Racing Drone

- **Buy:** 1 x $36.69 at OntProduct (Shop), read 2026-12-01: [product page](https://ontproduct.com/products/20x20mm-30-5x30-5mm-f420-mk1-f405-flight-controller-2-6s-42688p-5v-9v-bec-output-support-betaflight-inav-ardupilot-for-2-12-inch-rc-fpv-racing-drone?variant=49121192116449&_gsid=2fBE8KNAELq1&utm_source=shopify&utm_medium=catalog) · [checkout](https://ontproduct.com/buy/49121192116449:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=2fBE8KNAELq1&_gsid=2fBE8KNAELq1&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** keeps the build level and flies it, reading the radio and sensors.
- **Specs that matter:**
  - firmware one of ardupilot, px4: **ardupilot, betaflight, inav**. It must run a firmware that can gripper, position_hold, return_home, stabilise. (Stated in: title)
  - uarts >= 2: **6**. 2 serial ports: GNSS receiver, radio receiver. (Stated in: Description)
  - mount_mm one of 20.0: **choose the 20 option (listed: 20, 30.5)**. Mounts on the speed controller's stack. (Stated in: title)
  - cells_max >= 4 S: **6**. Powered from the 4S pack. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout
- Note: mount_mm: choose the 20 option (listed: 20, 30.5)

### GNSS receiver: MicoAir M10G-5883 M10 GPS with Compass QMC5883L Module for FPV / Racing Drones / Robotics / Boats

- **Buy:** 1 x $15.00 at RoboFusion (Shop), read 2026-12-01: [product page](https://robofusion.ca/products/m10g-5883-m10-gps-with-compass-qmc5883l-module-for-fpv-racing-drones-robotics-boats?variant=46251278336319&_gsid=1fw4Sa8RDQq8&utm_source=shopify&utm_medium=catalog) · [checkout](https://robofusion.ca/buy/46251278336319:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=1fw4Sa8RDQq8&_gsid=1fw4Sa8RDQq8&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** tells the flight controller where it is and which way it points.
- **Specs that matter:**
  - gnss all of gps, compass: **compass, gps, m10**. Position for position hold and return home, and a compass for heading. (Stated in: title)
  - mass_g >= 0.1 g: **7**. Its mass goes into the all-up mass. (Stated in: Pyrodrone (Shop): Description, [another listing of the same product](https://pyrodrone.com/products/micoair-m10g-5883-gnss-gps-compass-module?variant=41215023087659&_gsid=hJgy5s88hpTK&utm_source=shopify&utm_medium=catalog))
- Note: shipping not stated by the shop: added at checkout

### gripper servo: MG996R 55g Metal Gear Torque Digital Servo 15KG for RC Helicopter Car Robot

- **Buy:** 1 x $7.99 at DIYMORE (Shop), read 2026-12-01: [product page](https://www.diymore.cc/products/diymore-mg996r-metal-gear-high-speed-torque-servo-motor-digital-servo-55g-for-rc-helicopter-airplane-car-boat-robot-controls?variant=14873834553402&_gsid=UG94Sn5K44k7&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.diymore.cc/buy/14873834553402:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=UG94Sn5K44k7&_gsid=UG94Sn5K44k7&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** opens and closes the claw.
- **Specs that matter:**
  - torque_kgcm >= 3.66 kgf*cm: **choose the 13 option (listed: 13, 15)**. Closes the jaws hard enough that friction holds the heaviest object while moving. (Stated in: Description)
  - mass_g >= 1 g: **55**. Its mass goes into the all-up mass. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout
- Note: torque_kgcm: choose the 13 option (listed: 13, 15)

### radio receiver: RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver

- **Buy:** 1 x $12.34 at NewBeeDrone (Shop), read 2026-12-01: [product page](https://newbeedrone.com/products/radiomaster-xr2-nano-2-4ghz-expresslrs-receiver?variant=51869476553072&_gsid=VkgieD5basva&utm_source=shopify&utm_medium=catalog) · [checkout](https://newbeedrone.com/buy/51869476553072:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=VkgieD5basva&_gsid=VkgieD5basva&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** receives the pilot's stick commands.
- **Specs that matter:**
  - protocol one of elrs, crsf: **elrs**. A serial (CRSF) link the flight controller reads. (Stated in: title)
  - mass_g >= 0.1 g: **0.8**. Its mass goes into the all-up mass. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout

## To run it (skip any you already own)

### battery charger: LiPo Battery Charger - 2S 3S 4S RC Car Batteries Balance Chargers 18W 2A for LiPo(7.4-14.8V) LiHV(8.7-17.4V) with XH3P XH4P XH5P Plug for RC Battery Boat Airplane Truck Quadcopter Airsoft

- **Buy:** 1 x $15.19 at Amazon, read 2026-12-01: [product page](https://www.amazon.com/dp/B0FS23G6KD)
- **What it does:** charges the 4S flight battery (needed to use it).
- **Specs that matter:**
  - chemistry one of lipo, lihv: **lihv, lipo**. Charges the flight battery's chemistry. (Stated in: title)
  - cells_max >= 4 S: **4**. Balances a 4S pack cell by cell. (Stated in: title)

### radio transmitter: RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2

- **Buy:** 1 x $43.00 at FpvFaster (Shop), read 2026-12-01: [product page](https://www.fpvfaster.com.au/products/radiomaster-t8l-radio-transmitter-elrs-2-4g-controller-mode-2?variant=42226132451410&_gsid=STUDHfEiWKzP&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.fpvfaster.com.au/buy/42226132451410:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=STUDHfEiWKzP&_gsid=STUDHfEiWKzP&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** the handheld controller the pilot flies with (needed to operate the receiver).
- **Specs that matter:**
  - protocol one of elrs: **elrs**. The same protocol as the receiver. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

## Amazon cart

[Add every Amazon part to your cart](https://www.amazon.com/gp/aws/cart/add.html?ASIN.1=B0FS23G6KD&Quantity.1=1). Open it signed in to Amazon and confirm; you buy, Benchwright never does.

