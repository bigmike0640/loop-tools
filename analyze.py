#!/usr/bin/env python3
"""Summarise a discover.py capture: which bytes change with which input.

Usage:  python analyze.py logs/capture-XXXX.jsonl

For every characteristic that produced data it prints, per phase:
  - packet count, rate and packet lengths
  - each byte offset that varied, with its min..max and number of distinct
    values; offsets that also vary while idle are flagged as noise
    (counters, timestamps, checksums)
  - 16-bit little/big-endian ranges for adjacent offsets that varied
  - a few sample packets
Standard library only.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict

IDLE = "idle"
SAMPLES = 6


def load(path: str):
    events = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return events


def varying_offsets(packets: list[bytes]) -> dict[int, set[int]]:
    """offset -> set of values seen, only for offsets with more than one value."""
    seen: dict[int, set[int]] = defaultdict(set)
    for p in packets:
        for i, b in enumerate(p):
            seen[i].add(b)
    return {i: v for i, v in seen.items() if len(v) > 1}


def u16_ranges(packets: list[bytes], i: int):
    le = [p[i] | (p[i + 1] << 8) for p in packets if len(p) > i + 1]
    be = [(p[i] << 8) | p[i + 1] for p in packets if len(p) > i + 1]
    return (min(le), max(le), len(set(le))), (min(be), max(be), len(set(be)))


def summarise(events) -> str:
    out: list[str] = []
    w = out.append

    w("== GATT table ==")
    for e in events:
        if e["type"] == "service":
            w(f"service {e['uuid']}  ({e.get('description')})")
        elif e["type"] == "characteristic":
            w(f"  char h{e['handle']:<3} {e['uuid']}  {','.join(e['properties'])}")
        elif e["type"] == "descriptor":
            w(f"      desc h{e['handle']:<3} {e['uuid']}  value={e.get('value')}")
    for e in events:
        if e["type"] == "advertisement":
            w(f"\nadvertisement: {json.dumps({k: v for k, v in e.items() if k not in ('t', 'dt', 'phase', 'type')})}")
            break

    drops = [e for e in events if e["type"] == "disconnected"]
    errs = [e for e in events if e["type"].endswith("_error")]
    w(f"\n== Link ==\nconnections: {sum(e['type'] == 'connected' for e in events)}, drops: {len(drops)}")
    for e in drops:
        w(f"  dropped at dt={e['dt']} after {e['after_s']}s (phase {e['phase']})")
    for e in errs:
        w(f"  {e['type']} h{e.get('handle', '-')}: {e.get('error')}")

    # phase -> duration
    dur: dict[str, float] = {}
    starts: dict[str, float] = {}
    order: list[str] = []
    for e in events:
        if e["type"] == "phase_start":
            starts[e["phase"]] = e["t"]
            order.append(e["phase"])
        elif e["type"] == "phase_end" and e["phase"] in starts:
            dur[e["phase"]] = e["t"] - starts[e["phase"]]

    for kind in ("notify", "read"):
        by_char: dict[tuple, dict[str, list[bytes]]] = defaultdict(lambda: defaultdict(list))
        for e in events:
            if e["type"] == kind:
                by_char[(e["handle"], e["uuid"])][e["phase"]].append(bytes.fromhex(e["hex"]))
        w(f"\n== {kind.upper()} data ==")
        if not by_char:
            w("(none)")
        for (handle, uuid), phases in sorted(by_char.items()):
            total = sum(len(v) for v in phases.values())
            w(f"\n--- h{handle} {uuid}  ({total} packets) ---")
            noise = set(varying_offsets(phases.get(IDLE, [])))
            all_packets = [p for v in phases.values() for p in v]
            if kind == "read":
                distinct = sorted(set(all_packets))
                if len(distinct) == 1:
                    w(f"  constant: {distinct[0].hex(' ')}  |{printable(distinct[0])}|")
                    continue
            names = [n for n in order if n in phases] + [n for n in phases if n not in order]
            for name in names:
                pk = phases[name]
                rate = f", {len(pk) / dur[name]:.1f}/s" if dur.get(name) and kind == "notify" else ""
                w(f"  [{name}] {len(pk)} packets{rate}, lengths {sorted({len(p) for p in pk})}")
                var = varying_offsets(pk)
                for i in sorted(var):
                    vals = var[i]
                    tag = "  (also varies while idle: likely counter/checksum)" if i in noise and name != IDLE else ""
                    w(f"      byte[{i}]: 0x{min(vals):02x}..0x{max(vals):02x}, {len(vals)} distinct{tag}")
                for i in sorted(var):
                    if i + 1 in var:
                        le, be = u16_ranges(pk, i)
                        w(f"      u16[{i}:{i + 2}]: LE {le[0]}..{le[1]} ({le[2]} distinct)   "
                          f"BE {be[0]}..{be[1]} ({be[2]} distinct)")
                if not var and len(pk) > 1:
                    w("      all packets identical")
                seen: list[bytes] = []
                for p in pk:
                    if p not in seen:
                        seen.append(p)
                    if len(seen) >= SAMPLES:
                        break
                for p in seen:
                    w(f"      e.g. {p.hex(' ')}")

    w("\n== Notifications per phase ==")
    counts: dict[str, int] = defaultdict(int)
    for e in events:
        if e["type"] == "notify":
            counts[e["phase"]] += 1
    for name in order:
        w(f"  {name:16} {counts.get(name, 0)}")
    if not any(counts.get(n) for n in order):
        w("\nNo notifications during any input phase: the wheel is probably waiting for a\n"
          "handshake, or is in a mode that doesn't stream. See 'If Phase 1 shows no data'\n"
          "in the README.")
    return "\n".join(out)


def printable(b: bytes) -> str:
    return "".join(chr(x) if 32 <= x < 127 else "." for x in b)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(summarise(load(sys.argv[1])))
