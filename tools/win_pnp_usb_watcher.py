#!/usr/bin/env python3
"""50 ms Windows PnP USB device-arrival watcher using `cfgmgr32.dll`.

Designed to catch transient Amlogic USB Burning / MaskROM enumeration events
(`VID_1B8E&PID_C003` — Amlogic GX/GXL WorldCup Device) during cold-boot S1 tests
or eMMC CLK shorting, without waiting for slow WMI or Device Manager refreshes.

On Linux, use `udevadm monitor --subsystem-match=usb` or `dmesg -w | grep -i 1b8e`.
"""

from __future__ import annotations

import argparse
import ctypes
import sys
import time

AMLOGIC_VID = "1B8E"
AMLOGIC_PID = "C003"
CM_GETIDLIST_FILTER_PRESENT = 0x100
CR_SUCCESS = 0x00
CR_BUFFER_SMALL = 0x1A


def classify_device_id(device_id: str) -> str:
    """Return an annotation tag if `device_id` matches Amlogic VID/PID."""
    upper = device_id.upper()
    has_vid = f"VID_{AMLOGIC_VID}" in upper
    has_pid = f"PID_{AMLOGIC_PID}" in upper
    if has_vid and has_pid:
        return " [AMLOGIC MASKROM 1B8E:C003!]"
    if has_vid:
        return " [AMLOGIC USB!]"
    return ""


def _load_cfgmgr32():
    if sys.platform != "win32":
        raise RuntimeError(
            "win_pnp_usb_watcher.py requires Windows (cfgmgr32.dll). "
            "On Linux, run: `udevadm monitor --subsystem-match=usb` or `dmesg -w | grep -i 1b8e`."
        )
    cfgmgr32 = ctypes.WinDLL("cfgmgr32")
    cfgmgr32.CM_Get_Device_ID_List_SizeW.argtypes = [
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_wchar_p,
        ctypes.c_uint32,
    ]
    cfgmgr32.CM_Get_Device_ID_List_SizeW.restype = ctypes.c_uint32
    cfgmgr32.CM_Get_Device_ID_ListW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
    ]
    cfgmgr32.CM_Get_Device_ID_ListW.restype = ctypes.c_uint32
    return cfgmgr32


def get_pnp_device_ids() -> set[str] | None:
    """Query current Windows PnP device instance IDs via `cfgmgr32.dll`.

    Returns `None` on transient API failure so callers can skip a tick rather than
    treating every existing device as removed.
    """
    cfgmgr32 = _load_cfgmgr32()
    for _ in range(3):
        size = ctypes.c_uint32(0)
        rc_size = cfgmgr32.CM_Get_Device_ID_List_SizeW(
            ctypes.byref(size), None, CM_GETIDLIST_FILTER_PRESENT
        )
        if rc_size != CR_SUCCESS or size.value == 0:
            return None
        buf = ctypes.create_unicode_buffer(size.value)
        rc = cfgmgr32.CM_Get_Device_ID_ListW(
            None, buf, size.value, CM_GETIDLIST_FILTER_PRESENT
        )
        if rc == CR_BUFFER_SMALL:
            # A device arrived between SizeW and ListW — immediately retry
            continue
        if rc != CR_SUCCESS:
            return None
        raw = ctypes.wstring_at(buf, size.value)
        return {entry for entry in raw.split("\x00") if entry}
    return None


def watch(interval_ms: int, duration_s: float) -> int:
    if interval_ms < 10:
        raise ValueError(f"--interval-ms must be >= 10 ms to avoid CPU spin (got {interval_ms}).")
    if duration_s < 0:
        raise ValueError(f"--duration must be >= 0 seconds (got {duration_s}).")

    baseline = get_pnp_device_ids()
    if baseline is None:
        raise RuntimeError("Failed to query initial Windows PnP device list from cfgmgr32.dll.")

    print(
        f"Baseline: {len(baseline)} PnP devices. Polling every {interval_ms} ms (Ctrl+C to stop)...",
        flush=True,
    )
    t0 = time.monotonic()
    arrivals = 0
    try:
        while duration_s <= 0 or (time.monotonic() - t0) < duration_s:
            current = get_pnp_device_ids()
            if current is not None:
                added = current - baseline
                removed = baseline - current
                for dev in sorted(added):
                    arrivals += 1
                    tag = classify_device_id(dev)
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
    parser.add_argument("--interval-ms", type=int, default=50, help="Polling interval in ms (min 10, default: 50)")
    parser.add_argument("--duration", type=float, default=0.0, help="Stop after N seconds (0 = run until Ctrl+C)")
    args = parser.parse_args(argv)
    try:
        return watch(args.interval_ms, args.duration)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
