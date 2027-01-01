"""Unit tests for tools/zte_ota_zip_builder.py."""

import io
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import zte_ota_zip_builder as ota_mod


class TestZteOtaZipBuilder(unittest.TestCase):
    def test_generated_zip_passes_usb_down_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "update.zip"
            ota_mod.build_ota_zip(out)
            ok, info = ota_mod.verify_ota_zip(out.read_bytes())
            self.assertTrue(ok, f"Expected valid header, got {info}")
            self.assertTrue(info["eocd_ok"])
            self.assertEqual(info["comment_len"], 96)
            self.assertEqual(info["sign_offset"], 0)
            self.assertEqual(info["custom_len"], 96)

    def test_nonzero_sign_offset_validates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "signed_stub.zip"
            ota_mod.build_ota_zip(out, sign_offset=16)
            ok, info = ota_mod.verify_ota_zip(out.read_bytes())
            self.assertTrue(ok, f"Expected valid header with sign_offset=16, got {info}")
            self.assertEqual(info["comment_len"], 112)
            self.assertEqual(info["sign_offset"], 16)
            self.assertEqual(info["custom_len"], 96)

    def test_sign_offset_overflow_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            ota_mod.build_ota_comment(sign_offset=65500)
        with self.assertRaises(ValueError):
            ota_mod.build_ota_comment(sign_offset=3)

    def test_fake_non_zip_with_matching_tail_fails_eocd_check(self) -> None:
        fake = b"\x00" * 120 + struct.pack("<HHH", 0, 0, 96)
        ok, info = ota_mod.verify_ota_zip(fake)
        self.assertFalse(ok)
        self.assertFalse(info["eocd_ok"])

    def test_rejects_plain_zip_without_comment(self) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("a.txt", b"hello")
        ok, info = ota_mod.verify_ota_zip(buf.getvalue())
        self.assertFalse(ok)
        self.assertEqual(info["comment_len"], 0)


if __name__ == "__main__":
    unittest.main()
