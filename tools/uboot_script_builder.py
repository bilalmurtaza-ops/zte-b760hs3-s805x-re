#!/usr/bin/env python3
"""Build, verify, and lint 72-byte Amlogic U-Boot IH_TYPE_SCRIPT images.

Amlogic legacy `autoscr` requires:
  - Standard 64-byte big-endian `image_header_t` (ih_magic=0x27051956, ih_type=6)
  - An 8-byte script subheader `[uint32_be script_len, uint32_be 0]` inside payload
  - Dual CRC32 covering payload (dcrc) and header with zeroed hcrc (hcrc)

The linter also catches the two fatal ZTE B760HS3 (1 GB S805X) traps:
  1. Load addresses >= 0x40000000 (ARMv8 Synchronous Abort on 1 GB DDR)
  2. Loading `u-boot.ext` (0x01000000..0x0109DD37) from a script executing at 0x01080000
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

IH_MAGIC = 0x27051956
IH_OS_LINUX = 5
IH_ARCH_ARM = 2
IH_TYPE_SCRIPT = 6
IH_COMP_NONE = 0
HEADER_SIZE = 64
SUBHEADER_SIZE = 8
RAM_LIMIT_1GB = 0x40000000
UBOOT_EXT_DEFAULT_END = 0x01000000 + 646455  # 0x0109DD37


@dataclass(frozen=True)
class ParsedScript:
    name: str
    ih_type: int
    ih_size: int
    hcrc_ok: bool
    dcrc_ok: bool
    subheader_len: int
    script_text: str


def build_uboot_script(cmd_text: str, name: str = "script", timestamp: int = 0) -> bytes:
    """Compile ASCII U-Boot commands into a 72-byte-prefixed IH_TYPE_SCRIPT image."""
    clean_text = cmd_text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"
    script_bytes = clean_text.encode("ascii")
    payload = struct.pack(">II", len(script_bytes), 0) + script_bytes

    ih_size = len(payload)
    ih_dcrc = zlib.crc32(payload) & 0xFFFFFFFF
    ih_name = name.encode("ascii")[:32].ljust(32, b"\x00")

    hdr_zero = struct.pack(
        ">IIIIIII4B32s",
        IH_MAGIC,
        0,
        timestamp,
        ih_size,
        0,
        0,
        ih_dcrc,
        IH_OS_LINUX,
        IH_ARCH_ARM,
        IH_TYPE_SCRIPT,
        IH_COMP_NONE,
        ih_name,
    )
    ih_hcrc = zlib.crc32(hdr_zero) & 0xFFFFFFFF
    hdr_final = struct.pack(
        ">IIIIIII4B32s",
        IH_MAGIC,
        ih_hcrc,
        timestamp,
        ih_size,
        0,
        0,
        ih_dcrc,
        IH_OS_LINUX,
        IH_ARCH_ARM,
        IH_TYPE_SCRIPT,
        IH_COMP_NONE,
        ih_name,
    )
    return hdr_final + payload


def parse_uboot_script(data: bytes) -> ParsedScript:
    """Parse and verify a U-Boot script image."""
    if len(data) < HEADER_SIZE + SUBHEADER_SIZE:
        raise ValueError(f"Image too short: {len(data)} bytes (minimum 72)")

    hdr = data[:HEADER_SIZE]
    (
        magic,
        hcrc,
        timestamp,
        ih_size,
        load,
        ep,
        dcrc,
        ih_os,
        ih_arch,
        ih_type,
        ih_comp,
        raw_name,
    ) = struct.unpack(">IIIIIII4B32s", hdr)

    if magic != IH_MAGIC:
        raise ValueError(f"Bad magic: 0x{magic:08x} (expected 0x{IH_MAGIC:08x})")
    if len(data) < HEADER_SIZE + ih_size:
        raise ValueError(f"Truncated payload: expected {ih_size} bytes, got {len(data) - HEADER_SIZE}")

    hdr_zero = struct.pack(
        ">IIIIIII4B32s",
        magic,
        0,
        timestamp,
        ih_size,
        load,
        ep,
        dcrc,
        ih_os,
        ih_arch,
        ih_type,
        ih_comp,
        raw_name,
    )
    hcrc_ok = (zlib.crc32(hdr_zero) & 0xFFFFFFFF) == hcrc
    payload = data[HEADER_SIZE : HEADER_SIZE + ih_size]
    dcrc_ok = (zlib.crc32(payload) & 0xFFFFFFFF) == dcrc
    sub_len, sub_zero = struct.unpack(">II", payload[:SUBHEADER_SIZE])
    if sub_zero != 0:
        raise ValueError(f"Unexpected non-zero script subheader terminator: 0x{sub_zero:08x}")
    script_bytes = payload[SUBHEADER_SIZE : SUBHEADER_SIZE + sub_len]
    name = raw_name.split(b"\x00", 1)[0].decode("ascii", errors="replace")
    return ParsedScript(
        name=name,
        ih_type=ih_type,
        ih_size=ih_size,
        hcrc_ok=hcrc_ok,
        dcrc_ok=dcrc_ok,
        subheader_len=sub_len,
        script_text=script_bytes.decode("ascii", errors="replace"),
    )


def lint_script_text(
    cmd_text: str,
    script_load_addr: int = 0x01080000,
    ram_limit: int = RAM_LIMIT_1GB,
    uboot_ext_size: int = 646455,
) -> list[str]:
    """Return a list of safety warnings/errors for a U-Boot script targeting 1 GB S805X."""
    findings: list[str] = []
    # 1. Check all hex literals >= ram_limit (skipping non-address masks like 0xffffffff)
    for m in re.finditer(r"0x([0-9a-fA-F]{7,8})", cmd_text):
        val = int(m.group(1), 16)
        if ram_limit <= val < 0xF0000000:
            findings.append(f"RAM_CEILING: Address 0x{val:08X} exceeds 1 GB limit (0x{ram_limit - 1:08X}).")

    # 2. Check fatload/load writing u-boot.ext over script_load_addr
    pat = re.compile(
        r"\b(?:fatload|load)\s+\S+\s+\S+\s+(0x[0-9a-fA-F]+|\d+)\s+\S*u-boot\.ext\b",
        re.IGNORECASE,
    )
    for m in pat.finditer(cmd_text):
        addr = int(m.group(1), 16) if m.group(1).lower().startswith("0x") else int(m.group(1))
        end = addr + uboot_ext_size
        if addr <= script_load_addr < end:
            findings.append(
                f"SELF_OVERWRITE: Loading u-boot.ext to 0x{addr:08X}..0x{end:08X} "
                f"overwrites executing script at 0x{script_load_addr:08X}. Use a 2-stage trampoline."
            )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build, verify, and lint Amlogic 72-byte U-Boot scripts.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Compile a .cmd file into a 72-byte IH_TYPE_SCRIPT image.")
    p_build.add_argument("input", type=Path, help="Input ASCII .cmd script path")
    p_build.add_argument("output", type=Path, help="Output compiled script path")
    p_build.add_argument("--name", default="script", help="Embedded U-Boot image name (max 32 ASCII chars)")

    p_verify = sub.add_parser("verify", help="Verify CRCs and extract payload text from a compiled script.")
    p_verify.add_argument("input", type=Path, help="Compiled U-Boot script image")

    p_lint = sub.add_parser("lint", help="Check a .cmd script for 1 GB RAM and 0x01080000 self-overwrite hazards.")
    p_lint.add_argument("input", type=Path, help="Input ASCII .cmd script path")
    p_lint.add_argument(
        "--script-load-addr",
        type=lambda x: int(x, 0),
        default=0x01080000,
        help="Address where this script executes in RAM (default: 0x01080000)",
    )

    args = parser.parse_args(argv)

    if args.command == "build":
        text = args.input.read_text(encoding="utf-8")
        blob = build_uboot_script(text, name=args.name)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(blob)
        print(f"Built {args.output} ({len(blob)} bytes, ih_type={IH_TYPE_SCRIPT})")
        return 0

    if args.command == "verify":
        parsed = parse_uboot_script(args.input.read_bytes())
        print(f"name={parsed.name} ih_type={parsed.ih_type} payload={parsed.ih_size}B")
        print(f"hcrc_ok={parsed.hcrc_ok} dcrc_ok={parsed.dcrc_ok} subheader_len={parsed.subheader_len}")
        print("--- script ---")
        print(parsed.script_text, end="")
        return 0 if (parsed.hcrc_ok and parsed.dcrc_ok and parsed.ih_type == IH_TYPE_SCRIPT) else 1

    if args.command == "lint":
        text = args.input.read_text(encoding="utf-8")
        findings = lint_script_text(text, script_load_addr=args.script_load_addr)
        if not findings:
            print(f"OK: {args.input} passed 1 GB RAM ceiling & overlap checks.")
            return 0
        for item in findings:
            print(f"ERROR: {item}", file=sys.stderr)
        return 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
