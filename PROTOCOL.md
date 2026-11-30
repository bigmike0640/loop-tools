# Nucleus Nano II BLE protocol notes

Based on two passive captures on Windows 11 with bleak (reads and notification
subscription only; nothing was ever written to the wheel):

- `capture-20261129-214449`: only REC packets.
- `capture-20261129-215518`: full stream (1660 packets).

What differed on the wheel between the two runs is not recorded; see "Open
questions".

## Device

- Advertises as `NUCLEUS Nano II`, service `FFE0`.
- Device Information holds the Texas Instruments BLE stack's placeholder
  strings; PnP ID vendor is 0x000D (TI). Manufacturer name reads `TILTA`.
- The link holds as long as a client is subscribed (0 drops in both captures).

## GATT

One vendor service `FFE0` with one characteristic `FFE1` (handle 36): read,
write, write-without-response, notify. All data arrives as notifications on
`FFE1`; it reads back empty.

## Packet format

Every packet is 6 bytes, and all six bytes sum to 0 mod 256 (byte 5 is the
checksum). This holds for every packet sampled from both captures.

### Axis position

| Offset | Value | Meaning |
|---|---|---|
| 0 | `01`, `02`, `04` | channel (bit flag) |
| 1 | `05` | constant |
| 2 | `00` | constant (possibly the top byte of the value) |
| 3-4 | 0..9999 | absolute position, big-endian u16 |
| 5 | | checksum |

| Channel | Control | Evidence |
|---|---|---|
| `01` | focus wheel | swept 0..9998 during the wheel phases |
| `04` | zoom rocker | ramped 0..9999 during the rocker phases |
| `02` | assumed iris | only ever reported 0 |

    01 05 00 00 00 fa    focus = 0
    01 05 00 27 0c c7    focus = 9996
    04 05 00 03 32 c2    zoom  = 818

- Resolution is 10,000 steps (0..9999) end to end.
- The rocker is a rate control on the wheel side: holding it ramps the zoom
  *position* up or down and releasing it leaves the position where it is.
  The rocker's own deflection is not sent.
- Rate while moving: roughly 20-30 packets/s.
- When idle, the wheel repeats the current value of all three channels every
  several seconds, so a newly connected client learns the state without input.

### REC

    c9 00 00 00 01 36    recording
    c9 00 00 00 00 37    not recording

Byte 4 is the record state. One packet per button press; the state toggles.

## Not seen

- Function button: no packet.
- TF/DF switch: no packet attributable to it (only two tiny focus values, 1
  and 3, consistent with the wheel being nudged).
- Mark button: not tested.

## Open questions

- What made the wheel start streaming axis data between the first and second
  capture (a menu setting, motor binding, or mode).
- Whether channel `02` is really iris and what drives it.
- Whether the function / mark buttons and TF/DF switch are reported in some
  other mode.
