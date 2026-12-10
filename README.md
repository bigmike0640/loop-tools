# Tilta Nucleus Nano II -> virtual game controller (Windows 11)

Makes the Nano II hand wheel appear in Windows as an Xbox 360 controller:
focus wheel and zoom rocker become analog axes, REC becomes a button.
The protocol is documented in [PROTOCOL.md](PROTOCOL.md).

The bridge only listens. It never writes to the wheel.

## Using it

**Step-by-step instructions for new users are in [INSTRUCTIONS.md](INSTRUCTIONS.md).**

Short version: install Python 3.11+, double-click `setup.bat` once (it
installs the ViGEmBus driver), then double-click `run.bat` with the wheel on.
`run.bat --dry-run` shows the values without creating a controller.

Driver status, checked Nov 2026: ViGEmBus is retired. The repository was
archived on 2 Nov 2023 and the last release is v1.22.0 of that date, built
for Windows 10/11. It still installs and works, but gets no further updates.

### Mapping

Edit `config.toml`. Defaults: focus wheel -> left stick X, zoom rocker ->
right stick X, REC -> a short tap of A.

Things to know:
- The wheel sends absolute positions (0..9999). Mid-travel is stick centre.
- The rocker is not spring-to-centre from the PC's point of view: the wheel
  turns it into a zoom position that stays put when you let go.
- Games usually apply a deadzone around stick centre. If that hurts, map to
  a trigger instead (no deadzone, but only 256 steps).
- The function button and TF/DF switch send nothing, so they can't be mapped.
- The stick is not centred at rest. If another controller drives a robot or
  rig, make sure that software listens only to the real controller.

### Tests

```powershell
.venv\Scripts\python -m unittest
```

## Phase 1: capture what the wheel sends

Kept for re-capturing in other wheel modes. Run the guided capture, with the wheel switched on:

```powershell
.venv\Scripts\python discover.py
```

It scans for a device whose name contains `NUCLEUS`, connects, holds the link
(reconnecting if it drops), dumps the GATT table, reads every readable
characteristic, subscribes to every notify/indicate characteristic, then
prompts you through one input at a time. Everything goes to
`logs/capture-<timestamp>.jsonl`.

Then summarise which bytes moved with which input:

```powershell
.venv\Scripts\python analyze.py logs\capture-<timestamp>.jsonl
```

Commit the `logs/` file (or send it back) along with the analyze output.

`discover.py` is **read/notify only**: the only write it performs is the
standard enable-notifications descriptor. It never writes a characteristic
and never initiates pairing.

Useful flags: `--address AA:BB:CC:DD:EE:FF`, `--name ""` (match anything, lists
what is in range), `--no-guide` (log until Ctrl+C), `--quiet`.

### If it can't find or connect to the wheel

1. Remove "NUCLEUS Nano II" in Windows Settings > Bluetooth & devices, then
   rerun (bleak connects unpaired).
2. Toggle the Bluetooth mode in the wheel's on-screen menu, then rerun.

### If Phase 1 shows no data

1. Check the wheel's Bluetooth menu for modes (camera vs. Khronos pairing)
   and repeat the capture in each.
2. Plug in via USB-C and check Device Manager for a new COM port or HID device.
3. Capture what a real Tilta/Khronos peer sends on connect (Android HCI snoop
   log) to find the handshake. Not to be replayed without explicit sign-off.
