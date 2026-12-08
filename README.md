# Tadiran central AC on ESPHome (WR3 module)

ESPHome firmware for the Tadiran WR3 WiFi module. The module controls a Tadiran central AC (TAC640 board, "640H" variant) over Modbus RTU on RS485.
The firmware replaces the stock Tuya firmware. Compared with the stock firmware:

- Home Assistant gets one climate entity and a set of diagnostic sensors.
- There is no cloud dependency.
- The module responds to commands faster, and state changes are reported faster.

Tested: all 5 modes, the 4 fan speeds, the setpoint and power, against the wall panel.

## Disclaimer

- This project is not affiliated with, endorsed by, or supported by Tadiran or Tuya. "Tadiran" and "Tuya" are trademarks of their owners. We use the names only to identify the compatible hardware.
- Use this project at your own risk. The author gives no warranty and accepts no liability for any damage or loss that results from its use.
- A change to the module firmware might void the warranty of the module or the AC.
- This firmware writes to the AC control board. Read [What the configuration does](#what-the-configuration-does) before you flash it.

## Repository layout

| Path | Purpose |
|---|---|
| `esphome/central-ac.yaml` | The ESPHome configuration |
| `esphome/components/modbus/` | Local copy of the ESPHome `modbus` component, with one patch (see below) |
| `esphome/secrets.example.yaml` | Template for `secrets.yaml` |
| `register-map.md` | The Modbus register map, from the stock firmware disassembly and live measurements |
| `tools/` | Helper scripts for firmware analysis and bus diagnostics |

## Hardware

- Module: Tadiran WR3, chip RTL8710BN (LibreTiny family `rtl87xx`, board `wr3`).
- The module talks Modbus RTU to the AC board through an RS485 transceiver. It does NOT use the Tuya MCU serial protocol, so the ESPHome `tuya:` component does not apply.

| Function | Pin | WR3 pad |
|---|---|---|
| UART0 TX → RS485 | PA23 | 16 (TXD) |
| UART0 RX ← RS485 | PA18 | 15 (RXD) |
| RS485 direction (DE/RE) | PA05 | 13 |
| Status LED | PA12 | 14 |
| Button (active low) | PA15 | 6 |
| Log / flash UART | Log_TX, Log_RX | adapter board pads |

Bus: 9600 baud, 8N1, slave address 1, one register per request, writes with FC 6.

## First flash (serial)

Only needed once. After that, update over the air.

1. Solder wires to the adapter board pads GND, +3.3V, Log_TX and Log_RX.
2. Power the module from a regulated bench supply: connect the supply + to +3.3V and the supply − to GND. Set it to 3.3V with a 0.5A current limit.
   - Do not power the module from the 3.3V pin of the USB-serial adapter. WiFi transmit peaks reach about 300–350mA, and an adapter pin usually cannot supply this. The module then resets.
   - Do not use 5V. It damages the module.
3. Connect a USB-serial adapter: adapter GND to the module GND (common ground with the supply), and TX/RX as below. Do not connect the adapter's power pin. If the adapter has 5V logic, add level shifting. This divider works:
   - Adapter TX → 330Ω + 220Ω in series → Log_RX, with 1kΩ from Log_RX to GND.
   - Log_TX → 1kΩ → adapter RX.
4. Enter download mode: short Log_TX to GND on the module side, power on, then release.
5. Back up the full flash with `ltchiptool` before you write anything. Read it twice and compare the code regions.
6. Write the ESPHome image with `ltchiptool`.

Run `ltchiptool` with `-B 115200 -b 115200`. At 460800 baud and above, bytes are lost.

## Build and update over the air

```sh
cd esphome
cp secrets.example.yaml secrets.yaml   # first time only, then fill it in
esphome compile central-ac.yaml
esphome upload central-ac.yaml --device <module-ip>
```

- Built and tested with ESPHome 2026.11.2.
- Each OTA toggles the boot slot (OTA1/OTA2). This is normal.

## LibreTiny: why the framework is pinned

LibreTiny 1.14.0 (the version that ESPHome 2026.11 uses) has two bugs that break this module:

1. **UART RX does not work on AmebaZ.** `UART_Init` resets the interrupt enable register after RX is enabled, so no byte is received. Fix: [libretiny PR #429](https://github.com/libretiny-eu/libretiny/pull/429).
2. **OTA corrupts the image in slot OTA2.** Compressed OTA writes to OTA2 are damaged, and the image is activated before the MD5 check. Fix: [libretiny PR #433](https://github.com/libretiny-eu/libretiny/pull/433).

The YAML pins the framework to commit `3f48f287f26a31cc2308bf7112509aa5ab84e574` of the `hn/libretiny` fork. That commit is v1.14.0 plus 3 commits, which include both fixes.

When a LibreTiny release includes both PRs, remove the `framework:` block from the YAML.

## Local modbus component patch

`esphome/components/modbus/` is a copy of the ESPHome 2026.11.2 `modbus` component, under the ESPHome license (GPLv3 for the C++ files, MIT for the Python files, see `esphome/components/modbus/LICENSE`). It has one change in `modbus.cpp` (`send`):

- On LibreTiny AmebaZ, `SerialClass::flush()` calls `UART_WaitBusy(uart, 10)` and gives up after ~1ms. At 9600 baud, an 8-byte request takes ~8.3ms.
- The stock code then drops DE (the RS485 direction pin) too early, which can cut the end of the frame.
- The patch holds DE for the full frame time (bytes × bits per byte ÷ baud) plus 200µs, then drops it.

The bug is in LibreTiny, not in ESPHome: the `modbus` component correctly relies on `flush()`. [libretiny PR #450](https://github.com/libretiny-eu/libretiny/pull/450) fixes the same bug on LN882H. No report for AmebaZ was found.

Not verified: the patch went in together with the RX fix, and the stock component was never tested with the RX fix alone. The timing makes the failure likely, but it was not measured.

Options:

- Fix `flush()` for AmebaZ in LibreTiny (wait until the TX FIFO and the shift register are empty, as in PR #450), then remove the local copy and the `external_components` block.
- To confirm the bug first: flash once with the stock `modbus` component and look for CRC errors and timeouts.

## What the configuration does

Reads, every 2s:

| Entity | Register | Notes |
|---|---|---|
| Current temperature | input 105 | Return air + a fixed offset per mode (see below) |
| Air return | input 101 | The actual room temperature |
| Coil out | input 102 | Indoor coil sensor (TH2) |
| IDU error code | input 100 | 0 = no error. Codes 1–8 are not documented |
| Running fan raw, ODU fan raw | input 111, 1201 | 0 stop, 1 low, 2 middle, 3 high |
| Compressor raw, Four-way valve raw | input 1204, 1205 | 1 = on. The valve is on in heat |

Writes: only holding registers 100–103 (power, mode, fan, setpoint), with FC 6, and only on a climate command over the ESPHome native API (for example, from Home Assistant).
The 4 write entities are `internal: true`, and the climate entity drives them. Nothing is written at boot (`restore_mode: NO_RESTORE`).

Climate entity (`climate: platform: template`):

- Modes: off, cool, heat, dry, fan only, auto. Mode register value: 1 cool, 2 heat, 3 dry, 4 fan only, 5 auto.
- Fan: auto, low, medium, high = register values 0–3.
- Setpoint: 16–32°C in whole degrees. Values are rounded, not truncated.
- Action (what the AC is doing now): derived from the compressor, valve and indoor fan registers. Compressor + valve → heating. Compressor only → cooling, or drying in dry mode. Indoor fan only → fan. Otherwise → idle.

### Current temperature

The climate entity uses input register 105. This is the same value that the stock Tuya firmware reports as the current temperature (DP 3).

- Register 105 = return air (register 101) + an offset per mode: off 0, fan only 0, cool −1, dry −1, heat −3.
- The board computes this value. It probably compares it with the setpoint, but this is not confirmed.
- While the AC runs, the value is 1–3°C below the actual room temperature. For the actual value, use the "Air return" sensor.

Details: `register-map.md`.

## Known behavior and limits

- The wall panel is not on this bus. Changes made on the panel show in the registers within one poll.
- After a power off, the compressor can take a few minutes to start again (restart protection).
- Heat start sequence: outdoor fan, then the four-way valve, then the compressor, then the indoor fan once the coil is warm.
- In cool mode with the room below the setpoint, the compressor stays off and the action is "fan". This is correct.
- During a heat-pump defrost, the valve can switch off while the compressor runs. The action can then show "cooling" for a few minutes. Writes are not affected.
- Auto mode: in one short test the compressor did not start. Not investigated and not tested further.

## Rollback

- To an older configuration: check out an older commit, then compile and upload over the air.
- To a read-only firmware: delete the `switch`, `select`, `number`, `climate` and `script` blocks, and the `on_value` triggers on the sensors. Nothing then writes to the AC.
- To the stock Tuya firmware: write the stock dump back over serial with `ltchiptool`. Then pair the module again in the Tuya app.

## Tools

Run with `uv run -q --no-project --with capstone python -I tools/<script>.py ...`:

- `tools/disasm.py <bin> <start> <end>`: disassemble Thumb code from a flash dump. Addresses are hex code addresses (flash offset + 0x08000000). String literals show next to the loads that reference them.
- `tools/find_calls.py <bin> <target> ...`: find every `BL` call to the given code addresses.
- `tools/modbus_log_stats.py <log>`: count requests, replies, CRC errors and timeouts in an ESPHome log with `uart_debug`, and list register value changes. No extra packages needed.

## License

MIT, see `LICENSE`. Exception: `esphome/components/modbus/` is a copy of ESPHome code under the ESPHome license (GPLv3 for the C++ files, MIT for the Python files). See `esphome/components/modbus/LICENSE`.
