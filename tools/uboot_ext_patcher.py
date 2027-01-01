#!/usr/bin/env python3
"""Inspect and safely patch `boot_targets` inside a mainline Amlogic `u-boot.ext`.

Performs an exact equal-length 19-byte swap so binary offsets stay identical:
    old: b"mmc0 mmc1 mmc2 usb0"
    new: b"usb0 mmc0 mmc1 mmc2"
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

OLD_ORDER = b"mmc0 mmc1 mmc2 usb0"
NEW_ORDER = b"usb0 mmc0 mmc1 mmc2"


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    """Atomically write bytes and fsync to prevent corrupting boot binaries."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, dest)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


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


def patch_boot_targets(
    data: bytes,
    old: bytes = OLD_ORDER,
    new: bytes = NEW_ORDER,
    require_boot_targets_context: bool = True,
) -> tuple[bytes, int]:
    """Replace `old` with equal-length `new` exactly once inside `data`."""
    if not old:
        raise ValueError("Search pattern `old` must not be empty.")
    if old == new:
        raise ValueError("Search pattern `old` and replacement `new` are identical.")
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
    if require_boot_targets_context:
        # Locate the start of the enclosing NUL-terminated environment string
        str_start = data.rfind(b"\x00", 0, offset) + 1
        enclosing = data[str_start : offset + len(old)]
        if not enclosing.startswith(b"boot_targets="):
            raise ValueError(
                f"Match at 0x{offset:x} is not inside a `boot_targets=` string "
                f"(enclosing prefix: {enclosing[:32]!r}). Refusing to patch."
            )

    patched = data[:offset] + new + data[offset + len(old) :]
    return patched, offset


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect and patch boot_targets in mainline u-boot.ext.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="Print version, stdout, and boot_targets offsets.")
    p_inspect.add_argument("binary", type=Path, help="Path to u-boot.ext")

    p_patch = sub.add_parser("patch", help="Swap boot_targets to prioritize usb0 before mmc0..mmc2.")
    p_patch.add_argument("binary", type=Path, help="Path to u-boot.ext")
    dest_group = p_patch.add_mutually_exclusive_group(required=True)
    dest_group.add_argument("-o", "--output", type=Path, help="Output file path")
    dest_group.add_argument("--in-place", action="store_true", help="Modify file in place (atomically)")
    dest_group.add_argument("--dry-run", action="store_true", help="Verify patch offset without writing any file")
    p_patch.add_argument(
        "--no-backup",
        action="store_true",
        help="With --in-place, skip writing a `<binary>.bak` backup before replacing",
    )
    p_patch.add_argument("--old", default=OLD_ORDER.decode("ascii"), help="Exact ASCII substring to replace")
    p_patch.add_argument("--new", default=NEW_ORDER.decode("ascii"), help="Equal-length ASCII replacement")

    args = parser.parse_args(argv)
    try:
        if not args.binary.is_file():
            raise FileNotFoundError(f"Binary not found or not a file: {args.binary}")
        data = args.binary.read_bytes()
        if not data:
            raise ValueError(f"Binary file is empty: {args.binary}")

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
            old_b = args.old.encode("ascii")
            new_b = args.new.encode("ascii")
            patched, offset = patch_boot_targets(data, old=old_b, new=new_b)
            if args.dry_run:
                print(f"DRY-RUN OK @ 0x{offset:x} ({offset}): {args.old} -> {args.new}")
                return 0
            dest = args.binary if args.in_place else args.output
            if args.in_place and not args.no_backup:
                bak = args.binary.with_name(args.binary.name + ".bak")
                if not bak.exists():
                    _atomic_write_bytes(bak, data)
                    print(f"Backup saved: {bak}")
            _atomic_write_bytes(dest, patched)
            print(f"Patched {dest} @ 0x{offset:x} ({offset}): {args.old} -> {args.new}")
            return 0
    except (OSError, ValueError, UnicodeEncodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
