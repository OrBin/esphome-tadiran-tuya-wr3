# Tadiran WR3: Modbus register map

Source: the stock firmware, app `rtlbn_aircon_modbus_tadiran` v1.1.1 (OTA1 image), disassembled from a full flash dump.
Flash offset + 0x08000000 = code address. The DP schema comes from the decrypted Tuya storage (UPK2ESPHome `--storage-only`) and the Tuya cloud model.

## Hardware (from the code)

| Function | Pin | WR3 pad |
|---|---|---|
| UART0 TX → RS485 | PA23 | 16 (TXD) |
| UART0 RX ← RS485 | PA18 | 15 (RXD) |
| RS485 direction (DE/RE) | PA05 | 13 |
| LED | PA12 | 14 |
| Button (active low, 5s long press) | PA15 | 6 |

The stock code sets the direction pin high, writes the frame, waits 3 (probably ms), then sets the pin low.
UART: 9600 baud, 8 data bits, no parity, 1 stop bit (from the serial_format arguments).

## Bus

- Modbus RTU, slave address 1, CRC16 Modbus (poly 0xA001, init 0xFFFF).
- Reads: FC 3 (holding) or FC 4 (input), one register per request. The stock firmware polls all 13 registers on a 500ms timer.
- Writes: FC 6 (write single register).
- The wall panel is not on this bus, or it is silent. In 390 requests, no frames from other senders were seen.
- Replies arrive ~25–80ms after the request.

## Board detection

At start, the module reads input register 7 (`01 04 00 07 00 01 CRC`):

- Value 0 → "640H" (Tuya product key `hyfpizc9xabvyyl3`).
- Value non-zero → "680H" (product key `pdwzhqdjh6ppnjpb`).

The TAC640 board is 640H.

## 640H map

| Reg | FC | DP | Schema | Meaning / conversion |
|---|---|---|---|---|
| 100 | 3 / write 6 | 1 | bool rw | Power, 1 = on |
| 101 | 3 / write 6 | 4 | enum rw | Mode: 1 cool, 2 heat, 3 dry, 4 fan, 5 auto (reg = DP index + 1) |
| 102 | 3 / write 6 | 5 | enum rw | Fan: 0 auto, 1 low, 2 middle, 3 high |
| 103 | 3 / write 6 | 2 | value 16–32, scale 0 | Setpoint, °C |
| 105 | 4 | 3 | value ±2000, scale 1 | Current temp, 0.1°C, signed. Derived, see below |
| 100 | 4 | 101 `idu_error` | value 0–8 | Indoor unit error code, 0 = no error |
| 101 | 4 | 102 `air_return` | value ±20000, scale 1 | Return air temp, 0.1°C (sensor TH1) |
| 102 | 4 | 103 `coil_out` | value ±20000, scale 1 | Coil out temp, 0.1°C (sensor TH2) |
| 111 | 4 | 104 `running_fan_speed` | enum stop/low/middle/high | Actual indoor fan speed |
| 1201 | 4 | 105 `odu_fan_speed` | enum stop/low/middle/high | Outdoor unit fan speed |
| 1202 | 4 | 106 `ambien` | value ±2000, scale 1 | Ambient (outdoor?) temp, 0.1°C. Always reads -300 (-30.0): probably no sensor fitted. Not used in the ESPHome config |
| 1204 | 4 | 107 `compressor_command` | bool | Compressor on |
| 1205 | 4 | 108 `fout_way_valve` | bool | Four-way (reversing) valve, on in heat |

DP codes come from the Tuya cloud model (LocalTuya `dps_strings`). The Tadiran WBR3 module reports the same 13 DPs with the same codes.

Board sensor connectors: TH1 → external return air sensor (register 101). TH2 → inside the indoor unit (register 102, coil out). TH3 → jumper across both pins, purpose unknown.

Panel changes show in the registers within one poll: power H100, setpoint H103, fan H102 (auto → I111 low, high → I111 high).

## Current temperature (input register 105)

Register 105 is derived by the board: return air (register 101) + a fixed offset that depends only on the mode.

| Mode | Offset |
|---|---|
| Off | 0 |
| Fan only | 0 |
| Cool | −1 |
| Dry | −1 |
| Heat | −3 |

- The rule holds in the recorded history of both the WR3 and the WBR3 modules, and in the ESPHome tests.
- The stock firmware and the Tuya app show this value as the current temperature (DP 3).
- The reason for the offset is not documented. A likely reason is a correction for the sensor position. The board probably compares this value with the setpoint, but this is not confirmed.
- While the AC runs, register 105 is 1–3°C below the actual room temperature. Register 101 (return air) is the actual room temperature: it closely tracked an independent room sensor. The AC reports temperatures in 0.5°C steps.

## Observed behavior

- Heat start: outdoor fan, then the four-way valve, then the compressor, then the indoor fan (it waits for a warm coil).
- Cool start: the four-way valve pulses on briefly, the indoor and outdoor fans start at once, then the compressor starts.
- In cool mode with the room below the setpoint, the compressor stays off.
- After a power off, the compressor can take a few minutes to start again (restart protection).

## 680H map (not used here)

Holding (write with FC 6): 256 power, 257 mode (+1), 258 fan (mapped: DP 0..7 → 4,1,5,2,6,3,7,0), 259 setpoint.
Input: 0 → DP 123, 1 → DP 3 (current temp), 2 → 101, 3 → 102, 4 → 103, 7 → 104, 9 → 105, 10 → 106, 32 → 107, 33 → 108, 34 → 109, 35 → 124, and 36–46 polled too.

## Open questions

- Coil out (TH2) can read well above the expected coil temperature, both at rest and while cooling (an evaporator coil in cooling is usually 5–12°C). A faulty TH2 sensor is one possible cause.
- The meaning of error codes 1–8 in register 100 (DP 101). The firmware has no names for them, the Tuya cloud defines a plain value 0–8, and no Tadiran table was found.
- Auto mode: in one short test the compressor did not start.
