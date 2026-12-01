# Parts to buy

Cost to build: **$376.85**. Cost to run it (things you need to use it, skip any you already own): **$69.90**.

Every part below is a specific product read from the shop on the date shown. Each spec that matters says why the build needs it and which part of the listing states it, so you can judge a substitute.

## To build it

### motor: RCINPOWER EX2809 Plus 800KV 4-6S Brushless Cinelifter Motors

- **Buy:** 4 x $29.99 at Pyrodrone (Shop), read 2026-12-01: [product page](https://pyrodrone.com/products/rcinpower-ex2809-plus-800kv-4-6s-brushless-cinelifter-motors?variant=40981433450539&_gsid=CMYpxxWyxqAU&utm_source=shopify&utm_medium=catalog) · [checkout](https://pyrodrone.com/buy/40981433450539:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=CMYpxxWyxqAU&_gsid=CMYpxxWyxqAU&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** spins a propeller; four of them hold the build up and steer it.
- **Specs that matter:**
  - thrust at full throttle >= 10.79 N (with this motor's own mass): **25.55 N**. Twice the hover thrust leaves half for control and climb. (Stated in: engcalc power_motors.motor_propeller_operating_point)
  - current at full throttle within the motor's rating: **53.4 A vs 68 A**. The motor must not be driven past its stated current. (Stated in: engcalc power_motors.motor_propeller_operating_point)
  - kv 445-1334 rpm/V: **800**. The speed this propeller must reach for the thrust the build needs at this pack voltage. (Stated in: title)
  - cells_max >= 6 S: **6**. Rated for the 6S pack. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

### propeller: Gemfan 1045 Propeller CW CCW

- **Buy:** 4 x $3.40 at Dronehint.com (Shop), read 2026-12-01: [product page](https://www.dronehint.com/products/gemfan-1045-propeller-cw-ccw-for-multi-rotor-propeller?variant=49300623261879&_gsid=YhgKnmX97kzL&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.dronehint.com/buy/49300623261879:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=YhgKnmX97kzL&_gsid=YhgKnmX97kzL&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** turns motor power into thrust.
- **Specs that matter:**
  - diameter_in == 10 in: **10**. The size every thrust check was run for. (Stated in: title)
  - pitch_in 3-7.5 in: **4.5**. Inside the measured propeller data the thrust checks use. (Stated in: title)
  - rotation all of cw, ccw: **ccw, cw**. Half the rotors spin each way so their torques cancel and the build can hold its heading: the set must have both directions. (Stated in: title)
  - blades one of 2: **2**. Two blades: the measured data is for two-blade propellers. (Stated in: Dronehint.com (Shop): title, [another listing of the same product](https://www.dronehint.com/products/10-1045-2-blade-propeller-props-cw-ccw-pair-for-fpv-quadcopter-drone-rc-plane?variant=48504260329655&_gsid=Z2KjNQg1pkKz&utm_source=shopify&utm_medium=catalog))
- Note: shipping not stated by the shop: added at checkout

### flight battery: HRB 6S 22.2V 7000mAh 100C XT90 Graphene Lipo Battery

- **Buy:** 1 x $84.99 at HRB-POWER (Shop), read 2026-12-01: [product page](https://hrb-power.com/products/hrb-6s-22-2v-7000mah-100c-xt90-graphene-lipo-battery?variant=45465151111360&_gsid=cZors7EtwFss&utm_source=shopify&utm_medium=catalog) · [checkout](https://hrb-power.com/buy/45465151111360:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=cZors7EtwFss&_gsid=cZors7EtwFss&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** stores the energy for the flight.
- **Specs that matter:**
  - cells_min == 6 S: **6**. The 6S pack every motor check used. (Stated in: title)
  - cells_max == 6 S: **6**. The 6S pack every motor check used. (Stated in: title)
  - capacity_mah >= 6971 mAh: **7000**. Enough energy for the flight time asked, landing with the reserve. (Stated in: title)
  - c_rating >= 1 C: **100**. Its discharge rating is needed to check the peak current. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

### speed controller: FT-BLS60A 4in1 60A 2-6S BLHeli_S ESC

- **Buy:** 1 x $22.99 at FpvSupplyCo (Shop), read 2026-12-01: [product page](https://fpvsupplyco.com/products/ft-bls60a-4in1-esc-60a-burst-65a-2-6s-blheli_s-for-fpv-drone?variant=46102243049645&_gsid=zAjJMF1b28Mk&utm_source=shopify&utm_medium=catalog) · [checkout](https://fpvsupplyco.com/buy/46102243049645:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=zAjJMF1b28Mk&_gsid=zAjJMF1b28Mk&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** switches the battery current to each motor at the speed the flight controller asks.
- **Specs that matter:**
  - form one of 4in1: **4in1**. One board drives all four motors. (Stated in: title)
  - current_a >= 53.4 A: **60**. Each motor's current at full throttle. (Stated in: title)
  - cells_max >= 6 S: **6**. Rated for the 6S pack. (Stated in: title)
  - mount_mm one of 20.0, 30.5: **30.5**. A standard stack the flight controller mounts on. (Stated in: FpvSupplyCo (Shop): Description, [another listing of the same product](https://fpvsupplyco.com/products/4in1-esc-60a-max-70a-hv2-6s-blheli-s?variant=46102243836077&_gsid=6kFbm6CTpFq6&utm_source=shopify&utm_medium=catalog))
- Note: shipping not stated by the shop: added at checkout

### frame: DarwinFPV X10 Long Range FPV Drone Frame

- **Buy:** 1 x $59.99 at DarwinFPV - Official Store (Shop), read 2026-12-01: [product page](https://darwinfpv.com/products/darwinfpv-x10-long-range-fpv-drone-frame?variant=43677843947695&_gsid=FVNVjKXoiWbt&utm_source=shopify&utm_medium=catalog) · [checkout](https://darwinfpv.com/buy/43677843947695:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=FVNVjKXoiWbt&_gsid=FVNVjKXoiWbt&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** holds the motors at the right spacing and carries every other part.
- **Specs that matter:**
  - max_prop_in 10-15 in: **10**. The propellers must fit with clearance, on a frame made for this size (a much larger frame carries its own extra mass and arm length for nothing). (Stated in: Description)
  - mass_g >= 1 g: **293.9**. Its mass goes into the all-up mass. (Stated in: QWinOut (Shop): Description, [another listing of the same product](https://qwinout.com/products/darwinfpv-fpv-x10-frame-long-range-folding-frame-kit-10-inch-410mm-wheelbase-for-drone-quadcopter-parts?variant=45246520754417&_gsid=uSXdmGsNpke9&utm_source=shopify&utm_medium=catalog))
  - everything it carries 1906 g within its stated payload: **3500 g**. A frame is made to carry what its maker states, and no more. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout

### flight controller: MicoAir F405 V2 Flight Controller with BMI088 SPL06, Support Ardupilot INAV

- **Buy:** 1 x $39.99 at RoboFusion (Shop), read 2026-12-01: [product page](https://robofusion.ca/products/micoair405-flight-controller-with-bmi088-spl06-support-ardupilot-inav-for-long-range-fpv-drone?variant=47313790763327&_gsid=36BdrYnk44T8&utm_source=shopify&utm_medium=catalog) · [checkout](https://robofusion.ca/buy/47313790763327:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=36BdrYnk44T8&_gsid=36BdrYnk44T8&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** keeps the build level and flies it, reading the radio and sensors.
- **Specs that matter:**
  - firmware one of ardupilot, px4: **ardupilot, inav**. It must run a firmware that can gripper, position_hold, return_home, stabilise. (Stated in: title)
  - uarts >= 2: **6**. 2 serial ports: GNSS receiver, radio receiver. (Stated in: Description)
  - mount_mm one of 30.5, 20.0: **30.5**. Mounts on the speed controller's stack. (Stated in: Description)
  - cells_max >= 6 S: **6**. Powered from the 6S pack. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout

### GNSS receiver: MicoAir M10G-5883 M10 GPS with Compass QMC5883L Module

- **Buy:** 1 x $15.00 at RoboFusion (Shop), read 2026-12-01: [product page](https://robofusion.ca/products/m10g-5883-m10-gps-with-compass-qmc5883l-module-for-fpv-racing-drones-robotics-boats?variant=46251278336319&_gsid=1fw4Sa8RDQq8&utm_source=shopify&utm_medium=catalog) · [checkout](https://robofusion.ca/buy/46251278336319:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=1fw4Sa8RDQq8&_gsid=1fw4Sa8RDQq8&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** tells the flight controller where it is and which way it points.
- **Specs that matter:**
  - gnss all of gps, compass: **compass, gps, m10**. Position for position hold and return home, and a compass for heading. (Stated in: title)
  - mass_g >= 0.1 g: **7**. Its mass goes into the all-up mass. (Stated in: Pyrodrone (Shop): Description, [another listing of the same product](https://pyrodrone.com/products/micoair-m10g-5883-gnss-gps-compass-module?variant=41215023087659&_gsid=jLMTWufwgrQr&utm_source=shopify&utm_medium=catalog))
- Note: shipping not stated by the shop: added at checkout

### gripper servo: MG996R 55g Metal Gear Torque Digital Servo 15KG

- **Buy:** 1 x $7.99 at DIYMORE (Shop), read 2026-12-01: [product page](https://www.diymore.cc/products/diymore-mg996r-metal-gear-high-speed-torque-servo-motor-digital-servo-55g-for-rc-helicopter-airplane-car-boat-robot-controls?variant=14873834553402&_gsid=UG94Sn5K44k7&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.diymore.cc/buy/14873834553402:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=UG94Sn5K44k7&_gsid=UG94Sn5K44k7&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** opens and closes the claw.
- **Specs that matter:**
  - torque_kgcm >= 3.66 kgf*cm: **choose the 13 option (listed: 13, 15)**. Closes the jaws hard enough that friction holds the heaviest object while moving. (Stated in: Description)
  - mass_g >= 1 g: **55**. Its mass goes into the all-up mass. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout

### radio receiver: RadioMaster XR2 Nano 2.4GHz ExpressLRS Receiver

- **Buy:** 1 x $12.34 at NewBeeDrone (Shop), read 2026-12-01: [product page](https://newbeedrone.com/products/radiomaster-xr2-nano-2-4ghz-expresslrs-receiver?variant=51869476553072&_gsid=VkgieD5basva&utm_source=shopify&utm_medium=catalog) · [checkout](https://newbeedrone.com/buy/51869476553072:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=VkgieD5basva&_gsid=VkgieD5basva&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** receives the pilot's stick commands.
- **Specs that matter:**
  - protocol one of elrs, crsf: **elrs**. A serial (CRSF) link the flight controller reads. (Stated in: title)
  - mass_g >= 0.1 g: **0.8**. Its mass goes into the all-up mass. (Stated in: Description)
- Note: shipping not stated by the shop: added at checkout

## To run it (skip any you already own)

### battery charger: ISDT E625 6 Channels Lipo Battery Charger Discharger DC USB C Smart Charger

- **Buy:** 1 x $26.90 at ISDT Shop (Shop), read 2026-12-01: [product page](https://isdtshop.com/products/isdt-e625-6-channels-lipo-battery-charger-discharger-dc-usb-c-smart-charger-for-rc-batteries-balance-charger-for-lipo-lihv-batteries?variant=45317355896875&_gsid=ETb2rUvGZEyp&utm_source=shopify&utm_medium=catalog) · [checkout](https://isdtshop.com/buy/45317355896875:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=ETb2rUvGZEyp&_gsid=ETb2rUvGZEyp&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** charges the 6S flight battery (needed to use it).
- **Specs that matter:**
  - chemistry one of lipo, lihv: **lihv, lipo**. Charges the flight battery's chemistry. (Stated in: title)
  - cells_max >= 6 S: **6**. Balances a 6S pack cell by cell. (Stated in: ISDT Shop (Shop): title, [another listing of the same product](https://isdtshop.com/products/isdt-q6-nano?variant=40986535493675&_gsid=qnGQUBsffejc&utm_source=shopify&utm_medium=catalog))
- Note: shipping not stated by the shop: added at checkout

### radio transmitter: RadioMaster T8L Radio Transmitter ELRS 2.4G Controller Mode 2

- **Buy:** 1 x $43.00 at FpvFaster (Shop), read 2026-12-01: [product page](https://www.fpvfaster.com.au/products/radiomaster-t8l-radio-transmitter-elrs-2-4g-controller-mode-2?variant=42226132451410&_gsid=STUDHfEiWKzP&utm_source=shopify&utm_medium=catalog) · [checkout](https://www.fpvfaster.com.au/buy/42226132451410:1?ucp/version=2026-08-25&attribution/utm_source=shopify&attribution/utm_medium=catalog&attribution/click_id_tag=_gsid&attribution/click_id_value=STUDHfEiWKzP&_gsid=STUDHfEiWKzP&context/payment/0/handler=dev.shopify.shop_pay)
- **What it does:** the handheld controller the pilot flies with (needed to operate the receiver).
- **Specs that matter:**
  - protocol one of elrs: **elrs**. The same protocol as the receiver. (Stated in: title)
- Note: shipping not stated by the shop: added at checkout

## How the parts fit together

Each pair of bought parts that connect was checked against what both listings state (rules/compat.json).

- **The battery plugs into the speed controller's power lead:** check before buying. flight battery XT90; speed controller not stated. Speed controller listing does not state its connector; check it matches before buying.
- **The battery is no larger than the frame is made to take:** fits. flight battery 7000; frame 8000.
- **The flight controller bolts onto the speed controller's stack:** fits. flight controller 30.5; speed controller 30.5.
- **The board is rated for the battery's voltage:** fits. flight battery 6; motor 6.
- **The board is rated for the battery's voltage:** fits. flight battery 6; speed controller 6.
- **The board is rated for the battery's voltage:** fits. flight battery 6; flight controller 6.
- **The charger balances every cell of the battery:** fits. flight battery 6; battery charger 6.
- **The transmitter speaks the receiver's radio protocol:** fits. radio receiver ELRS; radio transmitter ELRS.
- **The transmitter and receiver use the same band:** fits. radio receiver 2400; radio transmitter 2400, 2480.

