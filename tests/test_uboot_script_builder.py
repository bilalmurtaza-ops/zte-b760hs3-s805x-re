"""Unit tests for tools/uboot_script_builder.py."""

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import uboot_script_builder as usb_mod


class TestUBootScriptBuilder(unittest.TestCase):
    def test_round_trip_header_and_crc(self) -> None:
        cmd = 'echo "hello world"\nif fatload usb 0 0x02000000 chain.scr; then autoscr 0x02000000; fi;'
        blob = usb_mod.build_uboot_script(cmd, name="aml_autoscript")
        self.assertGreaterEqual(len(blob), 72)

        parsed = usb_mod.parse_uboot_script(blob)
        self.assertEqual(parsed.name, "aml_autoscript")
        self.assertEqual(parsed.ih_type, usb_mod.IH_TYPE_SCRIPT)
        self.assertTrue(parsed.hcrc_ok)
        self.assertTrue(parsed.dcrc_ok)
        self.assertEqual(parsed.subheader_len, len(parsed.script_text.encode("ascii")))
        self.assertEqual(parsed.script_text, cmd + "\n")

    def test_utf8_bom_stripped(self) -> None:
        blob = usb_mod.build_uboot_script("\ufeffecho bom_ok\r\n", name="bom")
        parsed = usb_mod.parse_uboot_script(blob)
        self.assertEqual(parsed.script_text, "echo bom_ok\n")

    def test_rejects_empty_non_ascii_and_long_name(self) -> None:
        with self.assertRaises(ValueError):
            usb_mod.build_uboot_script("   \n\r\n  ")
        with self.assertRaises(ValueError):
            usb_mod.build_uboot_script("echo café\n")
        with self.assertRaises(ValueError):
            usb_mod.build_uboot_script("echo ok\n", name="a" * 33)
        with self.assertRaises(ValueError):
            usb_mod.build_uboot_script("echo ok\n", timestamp=-1)

    def test_corrupted_payload_fails_dcrc(self) -> None:
        blob = bytearray(usb_mod.build_uboot_script("echo test\n", name="test"))
        blob[-2] ^= 0xFF
        parsed = usb_mod.parse_uboot_script(bytes(blob))
        self.assertFalse(parsed.dcrc_ok)

    def test_parse_rejects_ih_size_smaller_than_subheader_and_bad_sublen(self) -> None:
        name = b"bad".ljust(32, b"\x00")
        hdr_small = struct.pack(
            ">IIIIIII4B32s",
            usb_mod.IH_MAGIC,
            0,
            0,
            4,  # ih_size < 8
            0,
            0,
            0,
            5,
            2,
            6,
            0,
            name,
        )
        with self.assertRaises(ValueError):
            usb_mod.parse_uboot_script(hdr_small + b"\x00" * 8)

        bad_payload = struct.pack(">II", 999, 0) + b"echo hi\n"
        dcrc = zlib.crc32(bad_payload) & 0xFFFFFFFF
        hdr_bad_sub = struct.pack(
            ">IIIIIII4B32s",
            usb_mod.IH_MAGIC,
            0,
            0,
            len(bad_payload),
            0,
            0,
            dcrc,
            5,
            2,
            6,
            0,
            name,
        )
        with self.assertRaises(ValueError):
            usb_mod.parse_uboot_script(hdr_bad_sub + bad_payload)

    def test_linter_catches_ram_ceiling_self_overwrite_bare_hex_and_emmc(self) -> None:
        bad = (
            "# Commented example 0x44000000 should be ignored\n"
            "setenv loadaddr 0x44000000\n"
            "fatload usb 0 1000000 u-boot.ext; go 1000000\n"
            "fatload mmc 1 0x01000000 u-boot.emmc; go 0x01000000\n"
        )
        findings = usb_mod.lint_script_text(bad, script_load_addr=0x01080000)
        ram_hits = [f for f in findings if "RAM_CEILING" in f]
        overlap_hits = [f for f in findings if "SELF_OVERWRITE" in f]
        self.assertEqual(len(ram_hits), 1)
        self.assertEqual(len(overlap_hits), 2)

    def test_linter_catches_bare_hex_non_uboot_ram_ceiling(self) -> None:
        bad = (
            "fatload usb 0 44000000 zImage\n"
            "setenv loadaddr 45000000\n"
            'setenv kernel_addr_r "48000000"\n'
            "echo 20261231\n"
        )
        findings = usb_mod.lint_script_text(bad, script_load_addr=0x08000000)
        self.assertEqual(len(findings), 3)
        self.assertTrue(any("0x44000000" in f for f in findings))
        self.assertTrue(any("0x45000000" in f for f in findings))
        self.assertTrue(any("0x48000000" in f for f in findings))

    def test_linter_passes_safe_two_stage_scripts(self) -> None:
        stage1 = "if fatload usb 0 0x02000000 chain.scr; then autoscr 0x02000000; fi;\n"
        stage2 = "if fatload usb 0 0x01000000 u-boot.ext; then go 0x01000000; fi;\n"
        self.assertEqual(usb_mod.lint_script_text(stage1, script_load_addr=0x01080000), [])
        self.assertEqual(usb_mod.lint_script_text(stage2, script_load_addr=0x02000000), [])

    def test_cli_missing_file_returns_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.cmd"
            out = Path(tmp) / "out.scr"
            self.assertEqual(usb_mod.main(["build", str(missing), str(out)]), 1)
            self.assertEqual(usb_mod.main(["verify", str(missing)]), 1)
            self.assertEqual(usb_mod.main(["lint", str(missing)]), 1)


if __name__ == "__main__":
    unittest.main()
