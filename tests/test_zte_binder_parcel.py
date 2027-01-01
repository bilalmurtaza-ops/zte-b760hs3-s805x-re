"""Unit tests for Binder UTF-16LE Parcel decoding in tools/zte_binder_env_dump.py."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import zte_binder_env_dump as binder_mod


def _encode_parcel(text: str, status: int = 0) -> str:
    raw = status.to_bytes(4, "little", signed=True)
    raw += len(text).to_bytes(4, "little")
    raw += (text + "\x00").encode("utf-16-le")
    while len(raw) % 4 != 0:
        raw += b"\x00"
    words = [int.from_bytes(raw[i : i + 4], "little") for i in range(0, len(raw), 4)]
    lines = ["Result: Parcel("]
    for off in range(0, len(words), 4):
        chunk = " ".join(f"{w:08x}" for w in words[off : off + 4])
        lines.append(f"  0x{off * 4:08x}: {chunk} '................'")
    lines.append(")")
    return "\n".join(lines)


class TestZteBinderParcel(unittest.TestCase):
    def test_decode_bootcmd_bootsys(self) -> None:
        parcel = _encode_parcel("bootsys")
        self.assertEqual(binder_mod.decode_binder_parcel(parcel), "bootsys")

    def test_decode_multiline_storeboot(self) -> None:
        expected = "if imgread kernel boot ${loadaddr}; then bootm ${loadaddr}; fi; run update;"
        parcel = _encode_parcel(expected)
        self.assertEqual(binder_mod.decode_binder_parcel(parcel), expected)

    def test_nonzero_status_raises(self) -> None:
        parcel = _encode_parcel("denied", status=-1)
        with self.assertRaises(ValueError):
            binder_mod.decode_binder_parcel(parcel)

    def test_permission_denial_and_missing_service_raise(self) -> None:
        with self.assertRaises(ValueError):
            binder_mod.decode_binder_parcel("Permission Denial: can't use system control service")
        with self.assertRaises(ValueError):
            binder_mod.decode_binder_parcel("Service system_control does not exist.")

    def test_truncated_utf16_parcel_raises(self) -> None:
        raw = (0).to_bytes(4, "little") + (40).to_bytes(4, "little") + b"a\x00b\x00"
        words = [int.from_bytes(raw[i : i + 4], "little") for i in range(0, len(raw), 4)]
        dump = "Result: Parcel(\n  0x00000000: " + " ".join(f"{w:08x}" for w in words) + " '...'\n)"
        with self.assertRaises(ValueError):
            binder_mod.decode_binder_parcel(dump)

    def test_validate_key_rejects_shell_metacharacters(self) -> None:
        self.assertEqual(binder_mod.validate_key("recovery_from_udisk"), "recovery_from_udisk")
        for bad in ("bootcmd; id", "bootcmd && reboot", "../etc/passwd", ""):
            with self.assertRaises(ValueError):
                binder_mod.validate_key(bad)


if __name__ == "__main__":
    unittest.main()
