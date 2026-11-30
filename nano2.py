"""Parser for the Nucleus Nano II BLE packets (see PROTOCOL.md)."""

from __future__ import annotations

from dataclasses import dataclass

SERVICE_UUID = "0000ffe0-0000-1000-8000-00805f9b34fb"
DATA_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"

AXIS_MAX = 9999
# Channel ids are bit flags. 1 = wheel and 4 = rocker are observed; 2 is
# assumed to be iris (it only ever reported 0 in the captures).
CHANNELS = {0x01: "focus", 0x02: "iris", 0x04: "zoom"}
REC_HEADER = 0xC9
AXIS_MARK = 0x05


@dataclass(frozen=True)
class Axis:
    name: str    # "focus", "iris" or "zoom"
    value: int   # 0..AXIS_MAX, absolute position


@dataclass(frozen=True)
class Rec:
    recording: bool


def checksum_ok(packet: bytes) -> bool:
    """All six bytes sum to 0 mod 256."""
    return len(packet) == 6 and sum(packet) & 0xFF == 0


def parse(packet: bytes) -> Axis | Rec | None:
    """Return an Axis or Rec event, or None for anything malformed or unknown."""
    if not checksum_ok(packet):
        return None
    if packet[0] == REC_HEADER and packet[1] == 0:
        return Rec(recording=bool(packet[4]))
    if packet[0] in CHANNELS and packet[1] == AXIS_MARK and packet[2] == 0:
        return Axis(CHANNELS[packet[0]], min((packet[3] << 8) | packet[4], AXIS_MAX))
    return None
