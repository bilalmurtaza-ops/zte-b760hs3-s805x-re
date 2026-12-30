#!/usr/bin/env python3
"""Dump Stock Amlogic U-Boot environment variables via ADB Binder transaction 9.

On ZTE ZXV10 B760HS3 (Android 7.1.2), `droidlogic.ISystemControlService`
allows unprivileged ADB shell (`uid=2000`) to call transaction 9 (`getBootenv`)
while restricting transaction 10 (`setBootenv`) to `uid=1000`.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

DEFAULT_KEYS = (
    "bootcmd",
    "storeboot",
    "update",
    "recovery_from_udisk",
    "start_usb_autoscript",
    "usb_burning",
    "loadaddr",
    "dtb_mem_addr",
    "fdt_high",
    "bootargs",
)


def decode_binder_parcel(output: str) -> str:
    """Decode `service call ...` hex Parcel dump into a UTF-8 string.

    Standard Android `Parcel( ... )` lines have format:
        0x00000000: 00000000 00000007 006f0062 0074006f  '........b.o.o.t.'
    First uint32 is status (0 = OK), second uint32 is UTF-16 char length,
    followed by little-endian UTF-16 code units.
    """
    words: list[int] = []
    for line in output.splitlines():
        if not re.match(r"\s*0x[0-9a-fA-F]+:", line):
            continue
        hex_part = line.split(":", 1)[1].split("'", 1)[0]
        for tok in hex_part.split():
            if re.fullmatch(r"[0-9a-fA-F]{8}", tok):
                words.append(int(tok, 16))
    if len(words) < 2:
        return ""
    raw = b"".join(w.to_bytes(4, "little") for w in words)
    status = int.from_bytes(raw[0:4], "little", signed=True)
    if status != 0:
        raise ValueError(f"Binder parcel returned non-zero status: {status}")
    char_len = int.from_bytes(raw[4:8], "little", signed=True)
    if char_len <= 0:
        return ""
    utf16_bytes = raw[8 : 8 + char_len * 2]
    return utf16_bytes.decode("utf-16-le", errors="replace").rstrip("\x00")


def query_key(adb: str, target: str | None, key: str) -> str:
    cmd = [adb]
    if target:
        cmd.extend(["-s", target])
    cmd.extend(["shell", f"service call system_control 9 s16 ubootenv.var.{key}"])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return decode_binder_parcel(proc.stdout)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dump U-Boot env vars via ADB Binder tx 9.")
    parser.add_argument("--adb", default="adb", help="Path to adb executable (default: adb)")
    parser.add_argument("-s", "--target", help="ADB device serial or ip:port")
    parser.add_argument("--keys", nargs="+", default=list(DEFAULT_KEYS), help="ubootenv.var.* keys to read")
    parser.add_argument("--decode-stdin", action="store_true", help="Decode a raw Parcel dump from stdin offline")
    args = parser.parse_args(argv)

    if args.decode_stdin:
        print(decode_binder_parcel(sys.stdin.read()))
        return 0

    for key in args.keys:
        try:
            val = query_key(args.adb, args.target, key)
            print(f"{key} = {val}")
        except Exception as exc:
            print(f"{key} = <ERROR: {exc}>", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
