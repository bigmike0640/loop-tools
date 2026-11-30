#!/usr/bin/env python3
"""Nucleus Nano II -> virtual Xbox 360 controller bridge.

Connects to the wheel over BLE, listens for notifications (it never writes to
the wheel), and feeds wheel / rocker / REC into a virtual gamepad.
Reconnects automatically. Mapping lives in config.toml.

    python bridge.py              # real virtual gamepad (needs vgamepad + ViGEmBus)
    python bridge.py --dry-run    # no driver needed: just print the values
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
import tomllib
from pathlib import Path

from nano2 import AXIS_MAX, DATA_UUID, Axis, Rec, parse

STICKS = ("left_x", "left_y", "right_x", "right_y")
TRIGGERS = ("left_trigger", "right_trigger")
BUTTONS = {
    "A": "XUSB_GAMEPAD_A", "B": "XUSB_GAMEPAD_B", "X": "XUSB_GAMEPAD_X", "Y": "XUSB_GAMEPAD_Y",
    "LB": "XUSB_GAMEPAD_LEFT_SHOULDER", "RB": "XUSB_GAMEPAD_RIGHT_SHOULDER",
    "START": "XUSB_GAMEPAD_START", "BACK": "XUSB_GAMEPAD_BACK",
    "LS": "XUSB_GAMEPAD_LEFT_THUMB", "RS": "XUSB_GAMEPAD_RIGHT_THUMB",
}


class DryPad:
    """Stands in for the virtual gamepad; sends nothing."""

    def send(self, state: dict[str, float], buttons: set[str]) -> None:
        pass


class XboxPad:
    def __init__(self) -> None:
        try:
            import vgamepad
        except Exception as e:  # noqa: BLE001 - missing package or missing driver
            sys.exit(f"Could not start the virtual gamepad ({type(e).__name__}: {e}).\n"
                     "Install it with:  .venv\\Scripts\\pip install vgamepad   (this also offers to\n"
                     "install the ViGEmBus driver), or run with --dry-run to test without it.")
        self.vg = vgamepad
        self.pad = vgamepad.VX360Gamepad()
        self.down: set[str] = set()

    def send(self, state: dict[str, float], buttons: set[str]) -> None:
        p = self.pad
        p.left_joystick_float(state["left_x"], state["left_y"])
        p.right_joystick_float(state["right_x"], state["right_y"])
        p.left_trigger_float(state["left_trigger"])
        p.right_trigger_float(state["right_trigger"])
        for b in buttons - self.down:
            p.press_button(getattr(self.vg.XUSB_BUTTON, BUTTONS[b]))
        for b in self.down - buttons:
            p.release_button(getattr(self.vg.XUSB_BUTTON, BUTTONS[b]))
        self.down = set(buttons)
        p.update()


class Mapper:
    """Turns parsed wheel events into gamepad state, according to the config."""

    def __init__(self, cfg: dict, pad, readout: bool = False, label: str = "") -> None:
        self.pad = pad
        self.readout = readout
        self.label = label
        self.raw: dict[str, int | None] = {"focus": None, "zoom": None, "iris": None}
        self.recording: bool | None = None
        self.axes = cfg.get("axes", {})
        self.rec = cfg.get("rec", {})
        self.state = {k: 0.0 for k in STICKS + TRIGGERS}
        self.buttons: set[str] = set()
        for name, a in self.axes.items():
            out = a.get("output", "none")
            if out != "none" and out not in self.state:
                sys.exit(f"config: axes.{name}.output = {out!r}; use one of {STICKS + TRIGGERS} or \"none\"")
        btn = self.rec.get("button", "none")
        if btn != "none" and btn not in BUTTONS:
            sys.exit(f"config: rec.button = {btn!r}; use one of {tuple(BUTTONS)} or \"none\"")
        if self.rec.get("mode", "pulse") not in ("pulse", "hold"):
            sys.exit("config: rec.mode must be \"pulse\" or \"hold\"")

    def status_line(self) -> str:
        """One-line live readout: raw wheel values (0..9999) with a bar each."""
        parts = []
        for name in ("focus", "zoom", "iris"):
            out = self.axes.get(name, {}).get("output", "none")
            if out == "none" and name == "iris":
                continue
            v = self.raw[name]
            if v is None:
                parts.append(f"{name.upper():5} ----  [{'.' * 20}]")
            else:
                fill = round(v / AXIS_MAX * 20)
                parts.append(f"{name.upper():5} {v:4d}  [{'#' * fill}{'.' * (20 - fill)}]")
        rec = "--" if self.recording is None else ("ON " if self.recording else "off")
        return "   ".join(parts) + f"   REC {rec}" + (f"   {self.label}" if self.label else "")

    def handle(self, event) -> None:
        if isinstance(event, Axis):
            self.raw[event.name] = event.value
        elif isinstance(event, Rec):
            self.recording = event.recording
        if self.readout:
            print("\r" + self.status_line() + "  ", end="", flush=True)
        self._apply(event)

    def _apply(self, event) -> None:
        if isinstance(event, Axis):
            a = self.axes.get(event.name, {})
            out = a.get("output", "none")
            if out == "none":
                return
            n = event.value / AXIS_MAX
            if a.get("invert", False):
                n = 1.0 - n
            self.state[out] = n if out in TRIGGERS else n * 2.0 - 1.0
            self.pad.send(self.state, self.buttons)
        elif isinstance(event, Rec):
            btn = self.rec.get("button", "none")
            if btn == "none":
                return
            if self.rec.get("mode", "pulse") == "hold":
                (self.buttons.add if event.recording else self.buttons.discard)(btn)
                self.pad.send(self.state, self.buttons)
            else:
                asyncio.get_running_loop().create_task(self._pulse(btn))

    async def _pulse(self, btn: str) -> None:
        self.buttons.add(btn)
        self.pad.send(self.state, self.buttons)
        await asyncio.sleep(self.rec.get("pulse_ms", 100) / 1000)
        self.buttons.discard(btn)
        self.pad.send(self.state, self.buttons)


async def run(cfg: dict, mapper: Mapper) -> None:
    from bleak import BleakClient, BleakScanner

    dev_cfg = cfg.get("device", {})
    name = dev_cfg.get("name", "NUCLEUS").lower()
    address = dev_cfg.get("address", "").upper()
    loop = asyncio.get_running_loop()
    backoff = 1.0

    def matches(dev, adv) -> bool:
        if address:
            return dev.address.upper() == address
        return name in (adv.local_name or dev.name or "").lower()

    def on_data(_char, data: bytearray) -> None:
        event = parse(bytes(data))
        if event is not None:
            mapper.handle(event)

    while True:
        print(f"\n[{time.strftime('%H:%M:%S')}] looking for the wheel...")
        try:
            device = await BleakScanner.find_device_by_filter(matches, timeout=10.0)
            if device is None:
                print("  not found; is it on, and not connected to something else?")
            else:
                dropped = asyncio.Event()
                kwargs = {"winrt": {"use_cached_services": False}} if sys.platform == "win32" else {}
                async with BleakClient(
                    device, timeout=20.0,
                    disconnected_callback=lambda _c: loop.call_soon_threadsafe(dropped.set), **kwargs,
                ) as client:
                    await client.start_notify(DATA_UUID, on_data)
                    print(f"[{time.strftime('%H:%M:%S')}] connected to {device.address}. Ctrl+C to quit.\n"
                          "Live readout (0-9999). Values fill in as you move each control:")
                    backoff = 1.0
                    await dropped.wait()
                print(f"\n[{time.strftime('%H:%M:%S')}] link dropped")
        except Exception as e:  # noqa: BLE001 - keep trying whatever happens
            print(f"\n  {type(e).__name__}: {e}")
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 15.0)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(Path(__file__).with_name("config.toml")))
    p.add_argument("--dry-run", action="store_true", help="print values instead of driving a virtual gamepad")
    args = p.parse_args()
    with open(args.config, "rb") as f:
        cfg = tomllib.load(f)
    if args.dry_run:
        pad = DryPad()
    else:
        pad = XboxPad()
    mapper = Mapper(cfg, pad, readout=True, label="(dry run)" if args.dry_run else "")
    try:
        asyncio.run(run(cfg, mapper))
    except KeyboardInterrupt:
        print("\nstopped")


if __name__ == "__main__":
    main()
