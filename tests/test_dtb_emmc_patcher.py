"""Unit tests for tools/dtb_emmc_patcher.py."""

import sys
import tempfile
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

UPSTREAM_DTS = """\
&sd_emmc_c {
\tstatus = "okay";
\t/* stray brace } inside comment must not end node early */
\tlabel = "brace } in string";
\tmax-frequency = <200000000>;
\tmmc-hs200-1_8v;
\tmmc-ddr-1_8v;
};
"""


class TestDtbEmmcPatcher(unittest.TestCase):
    def test_patches_only_mmc_74000(self) -> None:
        patched, changes = dtb_mod.patch_dts_text(SAMPLE_DTS)
        self.assertEqual(len(changes), 2)
        self.assertNotIn("mmc-hs200-1_8v", patched)
        self.assertIn("max-frequency = <0x2faf080>;", patched)
        self.assertIn("\t\t\tmmc-ddr-1_8v;", patched)
        # Ensure unrelated mmc@72000 is untouched
        self.assertIn("max-frequency = <0x5f5e100>;", patched)

    def test_patches_upstream_sd_emmc_c_decimal_and_ignores_comment_braces(self) -> None:
        patched, changes = dtb_mod.patch_dts_text(UPSTREAM_DTS)
        self.assertEqual(len(changes), 2)
        self.assertNotIn("mmc-hs200-1_8v", patched)
        self.assertIn("max-frequency = <0x2faf080>;", patched)
        self.assertIn("mmc-ddr-1_8v;", patched)

    def test_does_not_raise_already_lower_frequency(self) -> None:
        low_dts = "mmc@74000 {\n\tmax-frequency = <25000000>;\n\tmmc-ddr-1_8v;\n};\n"
        patched, changes = dtb_mod.patch_dts_text(low_dts)
        self.assertEqual(changes, [])
        self.assertIn("max-frequency = <25000000>;", patched)

    def test_idempotent_second_pass(self) -> None:
        once, _ = dtb_mod.patch_dts_text(SAMPLE_DTS)
        twice, changes2 = dtb_mod.patch_dts_text(once)
        self.assertEqual(once, twice)
        self.assertEqual(changes2, [])

    def test_missing_node_raises(self) -> None:
        with self.assertRaises(ValueError):
            dtb_mod.patch_dts_text("/ { };")

    def test_patch_dtb_rejects_non_fdt_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "not_a_dtb.dts"
            out = Path(tmp) / "out.dtb"
            fake.write_text(SAMPLE_DTS, encoding="utf-8")
            with self.assertRaises(ValueError):
                dtb_mod.patch_dtb_file(fake, out)


if __name__ == "__main__":
    unittest.main()
