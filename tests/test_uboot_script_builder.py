"""Unit tests for tools/uboot_script_builder.py."""

import sys
import unittest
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

    def test_corrupted_payload_fails_dcrc(self) -> None:
        blob = bytearray(usb_mod.build_uboot_script("echo test\n", name="test"))
        blob[-2] ^= 0xFF
        parsed = usb_mod.parse_uboot_script(bytes(blob))
        self.assertFalse(parsed.dcrc_ok)

    def test_linter_catches_ram_ceiling_and_self_overwrite(self) -> None:
        bad = (
            "setenv loadaddr 0x44000000\n"
            "fatload usb 0 0x01000000 u-boot.ext; go 0x01000000\n"
        )
        findings = usb_mod.lint_script_text(bad, script_load_addr=0x01080000)
        self.assertTrue(any("RAM_CEILING" in f for f in findings))
        self.assertTrue(any("SELF_OVERWRITE" in f for f in findings))

    def test_linter_passes_safe_two_stage_scripts(self) -> None:
        stage1 = "if fatload usb 0 0x02000000 chain.scr; then autoscr 0x02000000; fi;\n"
        stage2 = "if fatload usb 0 0x01000000 u-boot.ext; then go 0x01000000; fi;\n"
        self.assertEqual(usb_mod.lint_script_text(stage1, script_load_addr=0x01080000), [])
        self.assertEqual(usb_mod.lint_script_text(stage2, script_load_addr=0x02000000), [])


if __name__ == "__main__":
    unittest.main()
