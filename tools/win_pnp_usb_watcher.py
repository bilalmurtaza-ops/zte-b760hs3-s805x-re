#!/usr/bin/env python3
"""50 ms Windows PnP USB device-arrival watcher using `cfgmgr32.dll`.

Designed to catch transient Amlogic USB Burning / MaskROM enumeration events
(`VID_1B8E&PID_C003` — Amlogic GX/GXL WorldCup Device) during cold-boot S1 tests
or eMMC CLK shorting, without waiting for slow WMI or Device Manager refreshes.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import time

AMLOGIC_VID = "1B8E"
AMLOGIC_PID = "C003"


def get_pnp_device_ids() -> set[str]:
    """Query current Windows PnP device instance IDs via `cfgmgr32.dll`."""
    if sys.platform != "win32":
        raise RuntimeError("win_pnp_usb_watcher.py requires Windows (cfgmgr32.dll).")
    cfgmgr32 = ctypes.windll.cfgmgr32
    size = ctypes.c_ulong(0)
    # CM_GETIDLIST_FILTER_PRESENT = 0x100
    cfgmgr32.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), None, 0x100)
    if size.value == 0:
        return set()
    buf = ctypes.create_unicode_buffer(size.value)
    rc = cfgmgr32.CM_Get_Device_ID_ListW(None, buf, size.value, 0x100)
    if rc != 0:
        return set()
    raw = ctypes.wstring_at(buf, size.value)
    return {entry for entry in raw.split("\x00") if entry}


def watch(interval_ms: int, duration_s: float) -> int:
    baseline = get_pnp_device_ids()
    print(f"Baseline: {len(baseline)} PnP devices. Polling every {interval_ms} ms (Ctrl+C to stop)...")
    t0 = time.monotonic()
    arrivals = 0
    try:
        while duration_s <= 0 or (time.monotonic() - t0) < duration_s:
            current = get_pnp_device_ids()
            added = current - baseline
            removed = baseline - current
            for dev in sorted(added):
                arrivals += 1
                tag = " [AMLOGIC MASKROM!]" if (AMLOGIC_VID in dev.upper() or AMLOGIC_PID in dev.upper()) else ""
                print(f"[{time.monotonic() - t0:6.2f}s] +ARRIVED{tag}: {dev}", flush=True)
            for dev in sorted(removed):
                print(f"[{time.monotonic() - t0:6.2f}s] -REMOVED: {dev}", flush=True)
            baseline = current
            time.sleep(interval_ms / 1000.0)
    except KeyboardInterrupt:
        pass
    print(f"Done. Total arrivals observed: {arrivals}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="50 ms Windows cfgmgr32.dll PnP USB arrival watcher.")
    parser.add_argument("--interval-ms", type=int, default=50, help="Polling interval in ms (default: 50)")
    parser.add_argument("--duration", type=float, default=0.0, help="Stop after N seconds (0 = run until Ctrl+C)")
    args = parser.parse_args(argv)
    try:
        return watch(args.interval_ms, args.duration)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
