"""Unit tests for tools/uboot_ext_patcher.py."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import uboot_ext_patcher as patcher


class TestUBootExtPatcher(unittest.TestCase):
    SAMPLE = (
        b"\x00" * 32
        + b"U-Boot 2020.07-dirty (Mar 12 2023) armbian-gxl\x00"
        + b"stdout=vidconsole,serial\x00"
        + b"boot_targets=romusb mmc0 mmc1 mmc2 usb0 pxe dhcp \x00"
    )

    def test_inspect_finds_metadata(self) -> None:
        info = patcher.inspect_uboot_binary(self.SAMPLE)
        self.assertEqual(len(info["version"]), 1)
        self.assertIn("2020.07-dirty", info["version"][0][1])
        self.assertEqual(info["stdout"][0][1], "stdout=vidconsole,serial")
        self.assertIn("mmc0 mmc1 mmc2 usb0", info["boot_targets"][0][1])

    def test_patch_swaps_equal_length(self) -> None:
        patched, offset = patcher.patch_boot_targets(self.SAMPLE)
        self.assertEqual(len(patched), len(self.SAMPLE))
        self.assertIn(b"boot_targets=romusb usb0 mmc0 mmc1 mmc2 pxe dhcp ", patched)
        self.assertEqual(self.SAMPLE[offset : offset + 19], patcher.OLD_ORDER)

    def test_patch_refuses_already_patched_or_mismatched_length(self) -> None:
        patched, _ = patcher.patch_boot_targets(self.SAMPLE)
        with self.assertRaises(ValueError):
            patcher.patch_boot_targets(patched)
        with self.assertRaises(ValueError):
            patcher.patch_boot_targets(self.SAMPLE, old=b"mmc0", new=b"usb00")


if __name__ == "__main__":
    unittest.main()
