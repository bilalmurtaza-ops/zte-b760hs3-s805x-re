#!/usr/bin/env python3
"""Patch Amlogic S805X (`meson-gxl-s805x-p241`) DTS/DTB to fix Linux 6.12 eMMC error -5.

Removes `mmc-hs200-1_8v;` and clamps `max-frequency` to 50 MHz (`<0x2faf080>`, DDR52)
inside the internal eMMC controller node (`mmc@74000` in decompiled DTBs or
`&sd_emmc_c` in upstream Linux `.dts` sources).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_NODES = ("mmc@74000", "&sd_emmc_c")
DEFAULT_MAX_FREQ_HZ = 50_000_000  # 0x2faf080 (50 MHz DDR52)
FDT_MAGIC = b"\xd0\x0d\xfe\xed"


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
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


def _find_matching_brace(text: str, open_pos: int) -> int:
    """Find the matching `}` for `{` at `open_pos`, ignoring strings and C/C++ comments."""
    depth = 0
    i = open_pos
    n = len(text)
    in_string = False
    in_line_comment = False
    in_block_comment = False

    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _find_node_match(dts_text: str, target_node: str | None) -> tuple[str, re.Match[str]]:
    candidates = (target_node,) if target_node else DEFAULT_NODES
    for node in candidates:
        # `&sd_emmc_c` starts with `&` (not a word char), so avoid `\b` before `&`
        prefix = r"(?<![\w&])" if node.startswith("&") else r"\b"
        pat = re.compile(rf"{prefix}{re.escape(node)}\s*\{{")
        m = pat.search(dts_text)
        if m:
            return node, m
    tried = ", ".join(repr(c) for c in candidates)
    raise ValueError(f"Target eMMC node not found in DTS (searched: {tried}).")


def patch_dts_text(
    dts_text: str,
    target_node: str | None = None,
    max_freq_hz: int = DEFAULT_MAX_FREQ_HZ,
) -> tuple[str, list[str]]:
    """Patch the eMMC node inside a DTS string. Returns (patched_dts, changes)."""
    if max_freq_hz <= 0:
        raise ValueError(f"max_freq_hz must be positive, got {max_freq_hz}")

    clean_dts = dts_text.lstrip("\ufeff")
    matched_node, m = _find_node_match(clean_dts, target_node)

    start_brace = m.end() - 1
    end_brace = _find_matching_brace(clean_dts, start_brace)
    if end_brace == -1:
        raise ValueError(f"Unbalanced braces in node {matched_node!r}.")

    body = clean_dts[start_brace + 1 : end_brace]
    changes: list[str] = []
    target_hex = f"<0x{max_freq_hz:x}>"

    # 1. Remove mmc-hs200-1_8v;
    new_body, hs200_count = re.subn(
        r"^[ \t]*mmc-hs200-1_8v[ \t]*;[ \t]*\r?\n?", "", body, flags=re.MULTILINE
    )
    if hs200_count:
        changes.append(f"Removed mmc-hs200-1_8v from {matched_node} ({hs200_count} occurrence(s))")

    # 2. Clamp max-frequency (handles both hex <0xbebc200> and decimal <200000000>, never raises a lower clock)
    freq_pat = re.compile(r"(max-frequency[ \t]*=[ \t]*)<\s*((?:0x)?[0-9a-fA-F]+)\s*>([ \t]*;)")
    if freq_pat.search(new_body):
        def _replace(match: re.Match[str]) -> str:
            raw_num = match.group(2)
            try:
                cur_hz = int(raw_num, 0)
            except ValueError:
                cur_hz = max_freq_hz + 1
            if cur_hz <= max_freq_hz:
                return match.group(0)
            changes.append(
                f"Clamped {matched_node} max-frequency from {cur_hz} Hz to {target_hex} ({max_freq_hz // 1_000_000} MHz)"
            )
            return f"{match.group(1)}{target_hex}{match.group(3)}"

        new_body = freq_pat.sub(_replace, new_body, count=1)
    else:
        indent_m = re.search(r"^([ \t]+)\S", new_body, flags=re.MULTILINE)
        indent = indent_m.group(1) if indent_m else "\t"
        new_body = new_body.rstrip() + f"\n{indent}max-frequency = {target_hex};\n"
        changes.append(
            f"Inserted {matched_node} max-frequency = {target_hex} ({max_freq_hz // 1_000_000} MHz)"
        )

    patched = clean_dts[: start_brace + 1] + new_body + clean_dts[end_brace:]
    return patched, changes


def patch_dtb_file(
    input_dtb: Path,
    output_dtb: Path,
    target_node: str | None = None,
    max_freq_hz: int = DEFAULT_MAX_FREQ_HZ,
) -> list[str]:
    """Decompile DTB with `dtc`, patch eMMC node, and atomically write recompiled DTB."""
    if not input_dtb.is_file():
        raise FileNotFoundError(f"Input DTB not found or not a file: {input_dtb}")
    head = input_dtb.read_bytes()[:4]
    if head != FDT_MAGIC:
        raise ValueError(
            f"Input file does not look like a compiled DTB (magic={head.hex()!r}, expected 'd00dfeed'). "
            f"For plain-text .dts files use `patch-dts`."
        )

    dtc = shutil.which("dtc")
    if not dtc:
        raise RuntimeError(
            "`dtc` (device-tree-compiler) not found on PATH. "
            "Install it via `sudo apt install device-tree-compiler` (Debian/Ubuntu/Armbian)."
        )

    with tempfile.TemporaryDirectory() as tmp:
        dts_in = Path(tmp) / "in.dts"
        dts_out = Path(tmp) / "out.dts"
        dtb_tmp = Path(tmp) / "out.dtb"

        res_in = subprocess.run(
            [dtc, "-I", "dtb", "-O", "dts", "-o", str(dts_in), str(input_dtb)],
            capture_output=True,
            text=True,
        )
        if res_in.returncode != 0:
            raise RuntimeError(f"dtc decompile failed ({res_in.returncode}): {res_in.stderr.strip()}")

        patched, changes = patch_dts_text(
            dts_in.read_text(encoding="utf-8-sig"),
            target_node=target_node,
            max_freq_hz=max_freq_hz,
        )
        dts_out.write_text(patched, encoding="utf-8")

        res_out = subprocess.run(
            [dtc, "-I", "dts", "-O", "dtb", "-o", str(dtb_tmp), str(dts_out)],
            capture_output=True,
            text=True,
        )
        if res_out.returncode != 0:
            raise RuntimeError(f"dtc compile failed ({res_out.returncode}): {res_out.stderr.strip()}")

        compiled = dtb_tmp.read_bytes()
        if not compiled.startswith(FDT_MAGIC):
            raise RuntimeError("Recompiled DTB failed FDT magic sanity check.")
        _atomic_write_bytes(output_dtb, compiled)
        return changes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Disable HS200 and clamp Amlogic S805X eMMC controller (`mmc@74000` / `&sd_emmc_c`) to 50 MHz DDR52."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd_name, help_text in (
        ("patch-dts", "Patch a plain-text .dts file."),
        ("patch-dtb", "Decompile, patch, and atomically recompile a binary .dtb via `dtc`."),
    ):
        p = sub.add_parser(cmd_name, help=help_text)
        p.add_argument("input", type=Path)
        p.add_argument("output", type=Path)
        p.add_argument(
            "--node",
            default=None,
            help="Explicit node name to patch (default: auto-detect `mmc@74000` or `&sd_emmc_c`)",
        )
        p.add_argument(
            "--max-freq",
            type=lambda x: int(x, 0),
            default=DEFAULT_MAX_FREQ_HZ,
            help=f"Maximum eMMC frequency in Hz (default: {DEFAULT_MAX_FREQ_HZ} = 50 MHz)",
        )

    args = parser.parse_args(argv)
    try:
        if args.command == "patch-dts":
            if not args.input.is_file():
                raise FileNotFoundError(f"Input DTS not found or not a file: {args.input}")
            patched, changes = patch_dts_text(
                args.input.read_text(encoding="utf-8-sig"),
                target_node=args.node,
                max_freq_hz=args.max_freq,
            )
            _atomic_write_bytes(args.output, patched.encode("utf-8"))
        else:
            changes = patch_dtb_file(
                args.input,
                args.output,
                target_node=args.node,
                max_freq_hz=args.max_freq,
            )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if changes:
        for ch in changes:
            print(f"APPLIED: {ch}")
    else:
        print("NO-OP: target eMMC node already satisfies HS200 removal and frequency limit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
