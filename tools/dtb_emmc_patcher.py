#!/usr/bin/env python3
"""Patch Amlogic S805X (`meson-gxl-s805x-p241`) DTS/DTB to fix Linux 6.12 eMMC error -5.

Removes `mmc-hs200-1_8v;` and clamps `max-frequency` to `<0x2faf080>` (50 MHz DDR52)
inside the `mmc@74000` node (internal eMMC controller on GXL/S805X).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TARGET_NODE = "mmc@74000"
TARGET_MAX_FREQ = "<0x2faf080>"  # 50,000,000 Hz (DDR52)


def patch_dts_text(dts_text: str, target_node: str = TARGET_NODE) -> tuple[str, list[str]]:
    """Patch `target_node` inside a DTS string. Returns (patched_dts, changes)."""
    changes: list[str] = []
    node_pat = re.compile(rf"\b{re.escape(target_node)}\s*\{{")
    m = node_pat.search(dts_text)
    if not m:
        raise ValueError(f"Node {target_node!r} not found in DTS.")

    # Walk braces to isolate the exact node body
    start_brace = m.end() - 1
    depth = 0
    end_brace = -1
    for i in range(start_brace, len(dts_text)):
        ch = dts_text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end_brace = i
                break
    if end_brace == -1:
        raise ValueError(f"Unbalanced braces in node {target_node!r}.")

    body = dts_text[start_brace + 1 : end_brace]

    # 1. Remove mmc-hs200-1_8v;
    new_body, hs200_count = re.subn(r"^[ \t]*mmc-hs200-1_8v[ \t]*;[ \t]*\r?\n?", "", body, flags=re.MULTILINE)
    if hs200_count:
        changes.append(f"Removed mmc-hs200-1_8v ({hs200_count} occurrence(s))")

    # 2. Clamp max-frequency to 50 MHz (0x2faf080)
    freq_pat = re.compile(r"(max-frequency\s*=\s*)<[^>]+>(\s*;)")
    if freq_pat.search(new_body):
        def _replace(match: re.Match[str]) -> str:
            if TARGET_MAX_FREQ in match.group(0):
                return match.group(0)
            changes.append(f"Clamped max-frequency to {TARGET_MAX_FREQ} (50 MHz)")
            return f"{match.group(1)}{TARGET_MAX_FREQ}{match.group(2)}"

        new_body = freq_pat.sub(_replace, new_body, count=1)
    else:
        indent_m = re.search(r"^([ \t]+)\S", new_body, flags=re.MULTILINE)
        indent = indent_m.group(1) if indent_m else "\t"
        new_body = new_body.rstrip() + f"\n{indent}max-frequency = {TARGET_MAX_FREQ};\n"
        changes.append(f"Inserted max-frequency = {TARGET_MAX_FREQ} (50 MHz)")

    patched = dts_text[: start_brace + 1] + new_body + dts_text[end_brace:]
    return patched, changes


def patch_dtb_file(input_dtb: Path, output_dtb: Path) -> list[str]:
    """Decompile DTB with `dtc`, patch `mmc@74000`, and recompile."""
    dtc = shutil.which("dtc")
    if not dtc:
        raise RuntimeError("`dtc` (device-tree-compiler) not found on PATH.")

    with tempfile.TemporaryDirectory() as tmp:
        dts_in = Path(tmp) / "in.dts"
        dts_out = Path(tmp) / "out.dts"
        subprocess.run([dtc, "-I", "dtb", "-O", "dts", "-o", str(dts_in), str(input_dtb)], check=True)
        patched, changes = patch_dts_text(dts_in.read_text(encoding="utf-8"))
        dts_out.write_text(patched, encoding="utf-8")
        output_dtb.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([dtc, "-I", "dts", "-O", "dtb", "-o", str(output_dtb), str(dts_out)], check=True)
        return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Disable HS200 and clamp mmc@74000 to 50 MHz DDR52.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dts = sub.add_parser("patch-dts", help="Patch a plain-text .dts file.")
    p_dts.add_argument("input", type=Path)
    p_dts.add_argument("output", type=Path)

    p_dtb = sub.add_parser("patch-dtb", help="Decompile, patch, and recompile a binary .dtb via `dtc`.")
    p_dtb.add_argument("input", type=Path)
    p_dtb.add_argument("output", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.command == "patch-dts":
            patched, changes = patch_dts_text(args.input.read_text(encoding="utf-8"))
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(patched, encoding="utf-8")
        else:
            changes = patch_dtb_file(args.input, args.output)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if changes:
        for ch in changes:
            print(f"APPLIED: {ch}")
    else:
        print("NO-OP: mmc@74000 already patched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
