"""Unit tests for tools/dtb_emmc_patcher.py."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import dtb_emmc_patcher as dtb_mod


SAMPLE_DTS = """\
/ {
\tsoc {
\t\tmmc@72000 {
\t\t\tmax-frequency = <0x5f5e100>;
\t\t\tstatus = "okay";
\t\t};

\t\tmmc@74000 {
\t\t\tcompatible = "amlogic,meson-gx-mmc";
\t\t\tmax-frequency = <0xbebc200>;
\t\t\tmmc-hs200-1_8v;
\t\t\tmmc-ddr-1_8v;
\t\t\tstatus = "okay";
\t\t};
\t};
};
"""


class TestDtbEmmcPatcher(unittest.TestCase):
    def test_patches_only_mmc_74000(self) -> None:
        patched, changes = dtb_mod.patch_dts_text(SAMPLE_DTS)
        self.assertEqual(len(changes), 2)
        self.assertNotIn("mmc-hs200-1_8v", patched)
        self.assertIn("max-frequency = <0x2faf080>;", patched)
        self.assertIn("mmc-ddr-1_8v;", patched)
        # Ensure unrelated mmc@72000 is untouched
        self.assertIn("max-frequency = <0x5f5e100>;", patched)

    def test_idempotent_second_pass(self) -> None:
        once, _ = dtb_mod.patch_dts_text(SAMPLE_DTS)
        twice, changes2 = dtb_mod.patch_dts_text(once)
        self.assertEqual(once, twice)
        self.assertEqual(changes2, [])

    def test_missing_node_raises(self) -> None:
        with self.assertRaises(ValueError):
            dtb_mod.patch_dts_text("/ { };")


if __name__ == "__main__":
    unittest.main()
