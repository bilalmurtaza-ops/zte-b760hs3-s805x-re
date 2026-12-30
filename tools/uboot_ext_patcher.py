#!/usr/bin/env python3
"""Inspect and safely patch `boot_targets` inside a mainline Amlogic `u-boot.ext`.

Performs an exact equal-length 19-byte swap so binary offsets and checksums stay valid:
    old: b"mmc0 mmc1 mmc2 usb0"
    new: b"usb0 mmc0 mmc1 mmc2"
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

OLD_ORDER = b"mmc0 mmc1 mmc2 usb0"
NEW_ORDER = b"usb0 mmc0 mmc1 mmc2"


def inspect_uboot_binary(data: bytes) -> dict[str, list[tuple[int, str]]]:
    """Extract version, stdout, and boot_targets strings with exact file offsets."""
    patterns = {
        "version": rb"U-Boot 20\d\d\.[^\x00]{0,96}",
        "stdout": rb"stdout=[^\x00]{0,64}",
        "boot_targets": rb"boot_targets=[^\x00]{0,96}",
    }
    result: dict[str, list[tuple[int, str]]] = {}
    for key, pat in patterns.items():
        result[key] = [
            (m.start(), m.group(0).decode("ascii", errors="replace"))
            for m in re.finditer(pat, data)
        ]
    return result


def patch_boot_targets(data: bytes, old: bytes = OLD_ORDER, new: bytes = NEW_ORDER) -> tuple[bytes, int]:
    """Replace `old` with equal-length `new` exactly once inside `data`."""
    if len(old) != len(new):
        raise ValueError(f"Replacement length mismatch: {len(old)} != {len(new)}")
    count = data.count(old)
    if count == 0:
        if new in data:
            raise ValueError("Binary is already patched (new boot_targets order found).")
        raise ValueError(f"Pattern not found: {old.decode('ascii', errors='replace')!r}")
    if count > 1:
        raise ValueError(f"Refusing to patch: pattern matched {count} times (expected exactly 1).")
    offset = data.index(old)
    patched = data[:offset] + new + data[offset + len(old) :]
    return patched, offset


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect and patch boot_targets in mainline u-boot.ext.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Print version, stdout, and boot_targets offsets.")
    p_inspect.add_argument("binary", type=Path, help="Path to u-boot.ext")

    p_patch = sub.add_parser("patch", help="Swap boot_targets to prioritize usb0 before mmc0..mmc2.")
    p_patch.add_argument("binary", type=Path, help="Path to u-boot.ext")
    p_patch.add_argument("-o", "--output", type=Path, help="Output path (omit with --in-place)")
    p_patch.add_argument("--in-place", action="store_true", help="Modify file in place")

    args = parser.parse_args(argv)
    data = args.binary.read_bytes()

    if args.command == "inspect":
        info = inspect_uboot_binary(data)
        print(f"size={len(data)} bytes (0x{len(data):x})")
        for key, hits in info.items():
            if not hits:
                print(f"{key}: (not found)")
            for off, text in hits:
                print(f"{key} @ 0x{off:x} ({off}): {text}")
        return 0

    if args.command == "patch":
        if not args.in_place and not args.output:
            print("ERROR: specify --output <path> or --in-place", file=sys.stderr)
            return 2
        patched, offset = patch_boot_targets(data)
        dest = args.binary if args.in_place else args.output
        dest.write_bytes(patched)
        print(f"Patched {dest} @ 0x{offset:x} ({offset}): {OLD_ORDER.decode()} -> {NEW_ORDER.decode()}")
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
