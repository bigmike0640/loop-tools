#!/usr/bin/env python3
"""Phase 1 discovery logger for the Tilta Nucleus Nano II hand wheel.

READ / NOTIFY ONLY. The only thing this script ever writes to the device is
the standard "enable notifications" descriptor (via start_notify). It never
calls write_gatt_char or write_gatt_descriptor, and it never initiates pairing.

What it does:
  1. Scans for the wheel and logs its advertisement data.
  2. Connects and holds the link (reconnects automatically if it drops).
  3. Dumps every service / characteristic / descriptor.
  4. Reads every readable characteristic, subscribes to every notify/indicate one.
  5. Walks you through one input at a time, tagging every packet with the
     phase it arrived in, so analyze.py can attribute bytes to inputs.

Output: logs/capture-<timestamp>.jsonl (one JSON event per line) and the same
events echoed to the console.

Usage:
    python discover.py                  # guided capture
    python discover.py --no-guide       # just log until Ctrl+C
    python discover.py --address AA:BB:CC:DD:EE:FF
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path

from bleak import BleakClient, BleakScanner

# (phase id, what to do). One input at a time so bytes can be attributed.
# Edit freely if the labels don't match your unit; extra phases can also be
# typed in at the end of the guided run.
PHASES = [
    ("idle", "Hands off everything for about 10 seconds (baseline)."),
    ("wheel_cw_slow", "Turn the focus wheel SLOWLY from one hard stop to the other."),
    ("wheel_ccw_slow", "Turn the focus wheel SLOWLY back to where it started."),
    ("wheel_fast", "Spin the wheel quickly end to end and back, once."),
    ("rocker_up", "Push the zoom rocker one way: gently, then fully, then release. 3 times."),
    ("rocker_down", "Push the zoom rocker the other way: gently, then fully, then release. 3 times."),
    ("btn_rec", "Press and release the REC / run-stop button 3 times, about 1 s apart."),
    ("btn_fn", "Press and release the function button 3 times, about 1 s apart."),
    ("btn_mark", "Press and release the mark (A-B) button 3 times, about 1 s apart."),
    ("switch_tf_df", "Flip the TF/DF switch to the other position, wait 2 s, flip it back."),
]


class Log:
    def __init__(self, path: Path, quiet_notify: bool = False):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.f = path.open("w", encoding="utf-8")
        self.t0 = time.time()
        self.phase = "setup"
        self.quiet_notify = quiet_notify
        self.counts: dict[str, int] = {}

    def event(self, type_: str, **fields) -> None:
        now = time.time()
        rec = {"t": round(now, 4), "dt": round(now - self.t0, 4), "phase": self.phase, "type": type_, **fields}
        self.f.write(json.dumps(rec) + "\n")
        self.f.flush()
        self.counts[self.phase] = self.counts.get(self.phase, 0) + (type_ == "notify")
        if type_ == "notify" and self.quiet_notify:
            return
        if type_ in ("notify", "read"):
            ascii_ = "".join(chr(b) if 32 <= b < 127 else "." for b in bytes.fromhex(fields["hex"]))
            print(f"{rec['dt']:9.3f} [{self.phase}] {type_:6} h{fields['handle']:<3} {fields['uuid'][:8]}  "
                  f"{spaced(fields['hex'])}  |{ascii_}|")
        else:
            detail = " ".join(f"{k}={v}" for k, v in fields.items())
            print(f"{rec['dt']:9.3f} [{self.phase}] {type_}: {detail}")

    def close(self) -> None:
        self.f.close()


def spaced(hexstr: str) -> str:
    return " ".join(hexstr[i:i + 2] for i in range(0, len(hexstr), 2))


async def ask(prompt: str) -> str:
    return (await asyncio.to_thread(input, prompt)).strip()


async def find_device(args, log: Log):
    """Scan until the wheel is seen. Returns a BLEDevice, or the raw address
    if --address was given and it never showed up in a scan."""
    for attempt in range(1, args.scan_attempts + 1):
        print(f"Scanning {args.scan_time:.0f}s (attempt {attempt}/{args.scan_attempts})...")
        found = await BleakScanner.discover(timeout=args.scan_time, return_adv=True)
        named = []
        for dev, adv in found.values():
            name = adv.local_name or dev.name or ""
            if name:
                named.append(f"{name} ({dev.address}, rssi {adv.rssi})")
            match = (args.address and dev.address.upper() == args.address.upper()) or \
                    (not args.address and args.name.lower() in name.lower())
            if match:
                log.event(
                    "advertisement", name=name, address=dev.address, rssi=adv.rssi,
                    service_uuids=adv.service_uuids,
                    manufacturer_data={f"0x{k:04x}": v.hex() for k, v in adv.manufacturer_data.items()},
                    service_data={k: v.hex() for k, v in adv.service_data.items()},
                    tx_power=adv.tx_power,
                )
                return dev
        print("  Not seen. Named devices in range:")
        for n in sorted(named):
            print("    " + n)
    if args.address:
        print("Never seen in a scan; trying a direct connect to the address anyway.")
        return args.address
    return None


async def dump_gatt(client: BleakClient, log: Log) -> None:
    for svc in client.services:
        log.event("service", uuid=svc.uuid, handle=svc.handle, description=svc.description)
        for ch in svc.characteristics:
            log.event("characteristic", service=svc.uuid, uuid=ch.uuid, handle=ch.handle,
                      properties=ch.properties, description=ch.description)
            for d in ch.descriptors:
                value = None
                try:
                    value = bytes(await client.read_gatt_descriptor(d.handle)).hex()
                except Exception as e:  # noqa: BLE001 - log and carry on
                    value = f"<read failed: {e}>"
                log.event("descriptor", char_handle=ch.handle, uuid=d.uuid, handle=d.handle,
                          description=d.description, value=value)


async def read_all(client: BleakClient, log: Log) -> None:
    for svc in client.services:
        for ch in svc.characteristics:
            if "read" not in ch.properties:
                continue
            try:
                data = bytes(await client.read_gatt_char(ch))
                log.event("read", uuid=ch.uuid, handle=ch.handle, hex=data.hex())
            except Exception as e:  # noqa: BLE001
                log.event("read_error", uuid=ch.uuid, handle=ch.handle, error=str(e))


async def subscribe_all(client: BleakClient, log: Log) -> int:
    n = 0
    for svc in client.services:
        for ch in svc.characteristics:
            if not ({"notify", "indicate"} & set(ch.properties)):
                continue

            def on_data(char, data: bytearray) -> None:
                log.event("notify", uuid=char.uuid, handle=char.handle, hex=bytes(data).hex())

            try:
                await client.start_notify(ch, on_data)
                log.event("subscribed", uuid=ch.uuid, handle=ch.handle, properties=ch.properties)
                n += 1
            except Exception as e:  # noqa: BLE001
                log.event("subscribe_error", uuid=ch.uuid, handle=ch.handle, error=str(e))
    return n


class State:
    def __init__(self) -> None:
        self.client: BleakClient | None = None
        self.ready = asyncio.Event()   # set while connected and subscribed
        self.stop = asyncio.Event()
        self.dumped = False
        self.sessions = 0


async def connection_loop(args, log: Log, state: State) -> None:
    """Connect, subscribe, hold the link; reconnect whenever it drops."""
    loop = asyncio.get_running_loop()
    backoff = 1.0
    while not state.stop.is_set():
        target = await find_device(args, log)
        if target is None:
            print("\nCould not find the wheel. Things to try, in order:\n"
                  "  1. Make sure the wheel is on and its Bluetooth is enabled.\n"
                  "  2. Remove 'NUCLEUS Nano II' from Windows Bluetooth settings (it may stop\n"
                  "     advertising to others while Windows holds the bond), then rerun.\n"
                  "  3. Toggle the Bluetooth mode in the wheel's on-screen menu, then rerun.\n"
                  "  4. Rerun with --name '' to list everything, or --address if you know it.\n")
            state.stop.set()
            return

        dropped = asyncio.Event()
        kwargs = {}
        if sys.platform == "win32":
            # Force a fresh service discovery instead of Windows' cached GATT table.
            kwargs["winrt"] = {"use_cached_services": False}
        t_conn = time.time()
        try:
            async with BleakClient(
                target, timeout=args.connect_timeout,
                disconnected_callback=lambda _c: loop.call_soon_threadsafe(dropped.set),
                **kwargs,
            ) as client:
                state.sessions += 1
                log.event("connected", address=client.address, mtu=client.mtu_size, session=state.sessions)
                if not state.dumped:
                    await dump_gatt(client, log)
                    state.dumped = True
                await read_all(client, log)
                n = await subscribe_all(client, log)
                log.event("holding_link", subscriptions=n)
                state.client = client
                state.ready.set()
                backoff = 1.0
                waiters = [asyncio.ensure_future(dropped.wait()), asyncio.ensure_future(state.stop.wait())]
                await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
                for w in waiters:
                    w.cancel()
        except Exception as e:  # noqa: BLE001
            log.event("connect_error", error=f"{type(e).__name__}: {e}")
        finally:
            state.ready.clear()
            state.client = None
        if not state.stop.is_set():
            log.event("disconnected", after_s=round(time.time() - t_conn, 2), retry_in_s=backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 15.0)


async def run_phase(name: str, instruction: str, log: Log, state: State) -> bool:
    """Returns False if the user asked to quit."""
    print(f"\n=== {name} ===\n    {instruction}")
    ans = (await ask("    Enter = start recording, s = skip, q = finish: ")).lower()
    if ans == "q":
        return False
    if ans == "s":
        log.event("phase_skipped", name=name)
        return True
    if not state.ready.is_set():
        print("    (waiting for the link to come back...)")
        await state.ready.wait()
    prev, log.phase = log.phase, name
    log.event("phase_start", instruction=instruction)
    await ask("    RECORDING - do it now, then press Enter when done: ")
    # Some devices only expose state through reads, so re-read after each input.
    client = state.client
    if client is not None and client.is_connected:
        await read_all(client, log)
    log.event("phase_end", notifications=log.counts.get(name, 0))
    print(f"    {log.counts.get(name, 0)} notifications during '{name}'")
    log.phase = prev
    return True


async def guide(log: Log, state: State) -> None:
    print("\nConnecting. The guided capture starts once the link is up.")
    waiters = [asyncio.ensure_future(state.ready.wait()), asyncio.ensure_future(state.stop.wait())]
    await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
    for w in waiters:
        w.cancel()
    if state.stop.is_set():
        return
    log.phase = "between"
    print("\nLink is up. One input at a time; do nothing else during a phase.")
    for name, instruction in PHASES:
        if not await run_phase(name, instruction, log, state):
            break
    else:
        while True:
            extra = await ask("\nAnother input to capture? Type a short name (or just Enter to finish): ")
            if not extra:
                break
            name = "extra_" + "".join(c if c.isalnum() else "_" for c in extra.lower())
            if not await run_phase(name, extra, log, state):
                break
    state.stop.set()


async def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", default="NUCLEUS", help="substring of the device name to look for (default: NUCLEUS)")
    p.add_argument("--address", help="connect to this Bluetooth address instead of matching by name")
    p.add_argument("--scan-time", type=float, default=8.0)
    p.add_argument("--scan-attempts", type=int, default=3)
    p.add_argument("--connect-timeout", type=float, default=20.0)
    p.add_argument("--no-guide", action="store_true", help="no prompts; log everything until Ctrl+C")
    p.add_argument("--quiet", action="store_true", help="don't echo notifications to the console (still logged)")
    p.add_argument("--log-dir", default="logs")
    args = p.parse_args()

    path = Path(args.log_dir) / f"capture-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    log = Log(path, quiet_notify=args.quiet)
    log.event("start", platform=sys.platform, python=sys.version.split()[0], argv=sys.argv[1:])
    state = State()
    conn = asyncio.create_task(connection_loop(args, log, state))
    try:
        if args.no_guide:
            log.phase = "free"
            print("Logging until Ctrl+C.")
            await conn
        else:
            await guide(log, state)
            await conn
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        state.stop.set()
        try:
            await asyncio.wait_for(conn, timeout=10)
        except Exception:  # noqa: BLE001
            conn.cancel()
        log.phase = "end"
        log.event("stop", sessions=state.sessions, notifications_by_phase=log.counts)
        log.close()
        print(f"\nLog written to {path}\nNext: python analyze.py {path}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        sys.exit(130)
