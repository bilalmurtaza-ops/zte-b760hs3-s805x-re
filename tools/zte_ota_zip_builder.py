#!/usr/bin/env python3
"""Build and validate ZTE USB OTA packages matching `USB_downHeader` (0x34b60).

Reverse-engineered requirements from `libzteupgrade_jni.so` (ARM Thumb):
  - `comment_len` = uint16_le at `filelen - 2` must be > 0x5f (95)
  - `signOffset`  = uint16_le at `filelen - 6`
  - `customLength = comment_len - signOffset` must equal 0x60 (96 bytes)
    when no extended signature block is present.

NOTE: Satisfying `USB_downHeader` only resolves `Fault code: 0004`. Stock Android
Recovery still enforces cryptographic signature verification (`error code 10015`).
"""

from __future__ import annotations

import argparse
import io
import os
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HEADER_LEN = 96
EOCD_MIN_LEN = 22
EOCD_SIG = b"PK\x05\x06"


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


def build_ota_comment(header_bytes: bytes | None = None, sign_offset: int = 0) -> bytes:
    """Build a conforming ZIP EOCD comment satisfying `USB_downHeader` (0x34b60).

    Tail layout (relative to EOF of the ZIP archive):
      - `filelen - 6 .. filelen - 4`: uint16_le `signOffset`
      - `filelen - 4 .. filelen - 2`: reserved (0x0000)
      - `filelen - 2 .. filelen`:     uint16_le `comment_len` (total comment length)
    """
    if header_bytes is None:
        header_bytes = b"ZTE_OTA_HDR_V1".ljust(HEADER_LEN, b"\x00")
    if len(header_bytes) != HEADER_LEN:
        raise ValueError(f"Header must be exactly {HEADER_LEN} bytes (got {len(header_bytes)})")
    if sign_offset < 0 or (HEADER_LEN + sign_offset) > 0xFFFF:
        raise ValueError(
            f"sign_offset out of valid ZIP comment range (0..{0xFFFF - HEADER_LEN}): {sign_offset}"
        )
    if sign_offset == 0:
        body = bytearray(header_bytes)
        total_len = len(body)  # 96 (0x0060)
        body[-6:-4] = struct.pack("<H", 0)
        body[-4:-2] = struct.pack("<H", 0)
        body[-2:] = struct.pack("<H", total_len)
        return bytes(body)
    if sign_offset < 6:
        raise ValueError("Non-zero sign_offset must be >= 6 bytes to hold the tail fields.")
    total_len = HEADER_LEN + sign_offset
    tail = b"\x00" * (sign_offset - 6) + struct.pack("<HHH", sign_offset, 0, total_len)
    return header_bytes + tail


def build_ota_zip(
    output_path: Path,
    inner_files: dict[str, bytes] | None = None,
    sign_offset: int = 0,
) -> None:
    """Write a minimal ZIP archive with a valid 96-byte ZTE EOCD comment."""
    if inner_files is None:
        inner_files = {"META-INF/placeholder.txt": b"ZTE USB_downHeader test payload\n"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_STORED) as zf:
        for arcname, content in inner_files.items():
            zf.writestr(arcname, content)
        zf.comment = build_ota_comment(sign_offset=sign_offset)
    _atomic_write_bytes(output_path, buf.getvalue())


def verify_ota_zip(data: bytes) -> tuple[bool, dict[str, int | str | bool]]:
    """Replicate `libzteupgrade_jni.so` `USB_downHeader` (0x34b60..0x34c02) + ZIP EOCD check."""
    if len(data) < EOCD_MIN_LEN:
        return False, {"error": f"File smaller than minimum ZIP EOCD ({EOCD_MIN_LEN} bytes)"}

    comment_len = struct.unpack_from("<H", data, len(data) - 2)[0]
    sign_offset = struct.unpack_from("<H", data, len(data) - 6)[0]
    custom_len = comment_len - sign_offset

    eocd_pos = len(data) - comment_len - EOCD_MIN_LEN
    eocd_ok = (
        eocd_pos >= 0
        and data[eocd_pos : eocd_pos + 4] == EOCD_SIG
        and struct.unpack_from("<H", data, eocd_pos + 20)[0] == comment_len
    )

    ok = eocd_ok and comment_len > 0x5F and custom_len == HEADER_LEN
    return ok, {
        "file_size": len(data),
        "eocd_ok": eocd_ok,
        "comment_len": comment_len,
        "sign_offset": sign_offset,
        "custom_len": custom_len,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build & verify ZTE USB_downHeader OTA ZIP archives.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="Create a test update.zip with a conforming 96-byte comment.")
    p_build.add_argument("output", type=Path, help="Output ZIP path")
    p_build.add_argument("--manifest", type=Path, help="Optional zteSTBVer.cfg to embed inside ZIP")
    p_build.add_argument(
        "--sign-offset",
        type=int,
        default=0,
        help="Optional signOffset tail padding (0 or >= 6, default: 0)",
    )

    p_verify = sub.add_parser("verify", help="Run exact USB_downHeader (0x34b60) validation on a ZIP.")
    p_verify.add_argument("input", type=Path, help="Path to update.zip")

    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            files: dict[str, bytes] = {"META-INF/placeholder.txt": b"ZTE USB_downHeader test payload\n"}
            if args.manifest:
                if not args.manifest.is_file():
                    raise FileNotFoundError(f"Manifest file not found or not a file: {args.manifest}")
                files[args.manifest.name] = args.manifest.read_bytes()
            build_ota_zip(args.output, inner_files=files, sign_offset=args.sign_offset)
            print(f"Created {args.output} ({args.output.stat().st_size} bytes)")
            return 0

        if not args.input.is_file():
            raise FileNotFoundError(f"ZIP file not found or not a file: {args.input}")
        ok, info = verify_ota_zip(args.input.read_bytes())
        print(f"USB_downHeader valid={ok} details={info}")
        return 0 if ok else 1
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
