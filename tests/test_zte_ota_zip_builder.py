"""Unit tests for tools/zte_ota_zip_builder.py."""

import sys
import tempfile
import unittest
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
            self.assertEqual(info["comment_len"], 96)
            self.assertEqual(info["sign_offset"], 0)
            self.assertEqual(info["custom_len"], 96)

    def test_rejects_plain_zip_without_comment(self) -> None:
        import io
        import zipfile

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("a.txt", b"hello")
        ok, info = ota_mod.verify_ota_zip(buf.getvalue())
        self.assertFalse(ok)
        self.assertEqual(info["comment_len"], 0)


if __name__ == "__main__":
    unittest.main()
