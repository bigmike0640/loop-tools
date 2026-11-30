# Nucleus Nano II BLE protocol notes

Status: partial. Based on one capture (`capture-20261129-214449`, Windows 11,
bleak, passive: reads and notification subscription only, no writes).

## Device

- Advertises as `NUCLEUS Nano II`, service `FFE0`.
- Device Information service holds the Texas Instruments BLE stack's
  placeholder strings ("Model Number", "Serial Number", ...); PnP ID vendor is
  0x000D (TI). Manufacturer name reads `TILTA`.
- The link stayed up for the whole capture (1 connection, 0 drops) once a
  client held a subscription.

## GATT

| Service | Characteristic | Properties | Role |
|---|---|---|---|
| `FFE0` (vendor) | `FFE1` (handle 36) | read, write, write-without-response, notify | single serial-style data channel, both directions |

`FFE1` reads back empty. The Service Changed indication (`2A05`) cannot be
subscribed from an app on Windows ("Access Denied"); this is normal.

## Packets seen on FFE1 (notify)

6 bytes:

| Offset | Seen | Meaning |
|---|---|---|
| 0 | `c9` | header / message type (only one type seen so far) |
| 1-3 | `00 00 00` | unknown, constant so far |
| 4 | `00` / `01` | REC run/stop state |
| 5 | `37` / `36` | checksum: all six bytes sum to 0 mod 256 |

    c9 00 00 00 01 36
    c9 00 00 00 00 37

Three REC presses produced three packets (two distinct), i.e. one packet per
press, consistent with byte 4 being a toggled record state rather than
press/release. Inferred from 3 packets; confirm with a longer capture.

## Not seen

With no writes from the PC, nothing was sent for: focus wheel, zoom rocker,
function button, TF/DF switch, or while idle. The mark button was not tested.

Open question: whether wheel/rocker data is sent over BLE at all after a
handshake written to `FFE1`, or only over the wheel's 2.4 GHz motor link.
