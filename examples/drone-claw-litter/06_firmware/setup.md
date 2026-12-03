# Flight controller setup (ardupilot)

Load `ardupilot.param` into ardupilot (ArduPilot: Mission Planner > Config > Full Parameter List > Load from file). Each setting, its value and why:

| Setting | Value | Why |
|---|---|---|
| FRAME_CLASS | 1 | frame class: 1 quad, 2 hexa, 3 octa (https://ardupilot.org/copter/docs/frame-type-configuration.html) |
| FRAME_TYPE | 1 | X layout (https://ardupilot.org/copter/docs/frame-type-configuration.html) |
| BATT_CAPACITY | 6000 | the flight battery's stated capacity, mAh |
| BATT_LOW_MAH | 1200 | low-battery failsafe at the reserve the flight time was sized with (rules/lift.json usable_fraction) |
| BATT_LOW_VOLT | 21.0 | 3.5 V per cell, the low-voltage failsafe level ArduPilot's battery failsafe page gives for LiPo (https://ardupilot.org/copter/docs/failsafe-battery.html) |
| BATT_CRT_VOLT | 19.8 | 3.3 V per cell, the critical level from the same page |
| BATT_FS_LOW_ACT | 2 | low battery: 2 return to launch when it can navigate, else 1 land (https://ardupilot.org/copter/docs/failsafe-battery.html) |
| BATT_FS_CRT_ACT | 1 | critical battery: land |
| FS_THR_ENABLE | 1 | radio failsafe: return to launch or land when the radio link is lost (https://ardupilot.org/copter/docs/radio-failsafe.html) |
| MOT_PWM_TYPE | 6 | DShot600 to the speed controller, which states DShot support (https://ardupilot.org/copter/docs/common-dshot-escs.html) |
| GRIP_ENABLE | 1 | gripper on (https://ardupilot.org/copter/docs/common-gripper-servo.html) |
| GRIP_TYPE | 1 | servo gripper |
| GRIP_GRAB | 1900 | PWM that closes the claw (ArduPilot default; check the jaws close on the object) |
| GRIP_RELEASE | 1100 | PWM that opens the claw (ArduPilot default) |
| RC8_OPTION | 19 | the pilot works the claw from the transmitter: a two-position switch assigned to channel 8 closes and opens it (auxiliary function 19, Gripper: https://ardupilot.org/copter/docs/common-auxiliary-functions.html) |
| GPS_TYPE | 1 | auto-detect the GNSS receiver (https://ardupilot.org/copter/docs/common-gps-how-to.html) |
| RSSI_TYPE | 3 | link quality from the receiver's CRSF telemetry (https://ardupilot.org/copter/docs/common-tbs-rc.html) |

## Ports: set these for the port you wire each part to

| Part | Setting | Value | |
|---|---|---|---|
| GNSS receiver | SERIALn_PROTOCOL | 5 | GPS on the UART it is wired to |
| gripper servo | SERVOn_FUNCTION | 28 | Gripper, on the servo output it is wired to |
| radio receiver | SERIALn_PROTOCOL | 23 | RC input (CRSF/ELRS) on the UART it is wired to |

Settings reference: https://ardupilot.org/copter/docs/parameters.html
