#!/usr/bin/env python3
"""Dump Stock Amlogic U-Boot environment variables via ADB Binder transaction 9.

On ZTE ZXV10 B760HS3 (Android 7.1.2), `droidlogic.ISystemControlService`
allows unprivileged ADB shell (`uid=2000`) to call transaction 9 (`getBootenv`)
while restricting transaction 10 (`setBootenv`) to `uid=1000`.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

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

VALID_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def validate_key(key: str) -> str:
    """Reject keys containing shell metacharacters or whitespace."""
    if not VALID_KEY_RE.fullmatch(key):
        raise ValueError(
            f"Unsafe or invalid U-Boot env key {key!r} (allowed: letters, digits, '_', '-', '.')."
        )
    return key


def decode_binder_parcel(output: str) -> str:
    """Decode `service call ...` hex Parcel dump into a UTF-8 string.

    Standard Android `Parcel( ... )` lines have format:
        0x00000000: 00000000 00000007 006f0062 0074006f  '........b.o.o.t.'
    First uint32 is status (0 = OK), second uint32 is UTF-16 char length,
    followed by little-endian UTF-16 code units.
    """
    if "Permission Denial" in output:
        raise ValueError(f"Binder permission denied: {output.strip()}")
    if "does not exist" in output:
        raise ValueError(f"Binder service unavailable: {output.strip()}")

    words: list[int] = []
    for line in output.splitlines():
        if not re.match(r"\s*0x[0-9a-fA-F]+:", line):
            continue
        hex_part = line.split(":", 1)[1].split("'", 1)[0]
        for tok in hex_part.split():
            if re.fullmatch(r"[0-9a-fA-F]{8}", tok):
                words.append(int(tok, 16))
    if len(words) < 2:
        if output.strip() and "Parcel(" not in output:
            raise ValueError(f"Unexpected non-Parcel response: {output.strip()[:160]}")
        return ""
    raw = b"".join(w.to_bytes(4, "little") for w in words)
    status = int.from_bytes(raw[0:4], "little", signed=True)
    if status != 0:
        raise ValueError(f"Binder parcel returned non-zero status: {status}")
    char_len = int.from_bytes(raw[4:8], "little", signed=True)
    if char_len <= 0:
        return ""
    available_bytes = len(raw) - 8
    needed_bytes = char_len * 2
    if needed_bytes > available_bytes:
        raise ValueError(
            f"Truncated Binder string: parcel declares {char_len} UTF-16 chars "
            f"({needed_bytes} bytes), only {available_bytes} bytes present."
        )
    utf16_bytes = raw[8 : 8 + needed_bytes]
    return utf16_bytes.decode("utf-16-le", errors="replace").rstrip("\x00")


def resolve_adb(adb: str) -> str:
    """Resolve `adb` executable path cleanly across Windows, Linux, and macOS."""
    candidate = Path(adb)
    if candidate.is_file():
        return str(candidate)
    found = shutil.which(adb)
    if found:
        return found
    raise FileNotFoundError(
        f"ADB executable {adb!r} not found. Install Android Platform Tools or pass --adb /path/to/adb."
    )


def query_key(adb: str, target: str | None, key: str, timeout: float = 15.0) -> str:
    validate_key(key)
    cmd = [adb]
    if target:
        cmd.extend(["-s", target])
    cmd.extend(["shell", f"service call system_control 9 s16 ubootenv.var.{key}"])
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=True,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"adb timed out after {timeout}s querying {key!r}") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise RuntimeError(f"adb exited {exc.returncode}: {detail}") from exc
    return decode_binder_parcel(proc.stdout)


def _safe_print(text: str, stream=None) -> None:
    out = stream or sys.stdout
    try:
        print(text, file=out)
    except UnicodeEncodeError:
        enc = getattr(out, "encoding", None) or "ascii"
        print(text.encode(enc, errors="replace").decode(enc), file=out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dump U-Boot env vars via ADB Binder tx 9.")
    parser.add_argument("--adb", default="adb", help="Path to adb executable (default: adb)")
    parser.add_argument("-s", "--target", help="ADB device serial or ip:port")
    parser.add_argument("--keys", nargs="+", default=list(DEFAULT_KEYS), help="ubootenv.var.* keys to read")
    parser.add_argument("--timeout", type=float, default=15.0, help="Per-query ADB timeout in seconds (default: 15)")
    parser.add_argument("--decode-stdin", action="store_true", help="Decode a raw Parcel dump from stdin offline")
    args = parser.parse_args(argv)

    if args.timeout <= 0:
        print("ERROR: --timeout must be positive.", file=sys.stderr)
        return 2

    if args.decode_stdin:
        try:
            _safe_print(decode_binder_parcel(sys.stdin.read()))
            return 0
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1

    try:
        adb_bin = resolve_adb(args.adb)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    failures = 0
    for key in args.keys:
        try:
            val = query_key(adb_bin, args.target, key, timeout=args.timeout)
            _safe_print(f"{key} = {val}")
        except Exception as exc:
            failures += 1
            _safe_print(f"{key} = <ERROR: {exc}>", stream=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
