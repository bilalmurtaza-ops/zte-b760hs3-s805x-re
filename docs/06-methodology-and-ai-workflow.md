# 06 — Reverse-Engineering Methodology & AI-Assisted Workflow Lessons

This project combined hands-on embedded hardware debugging with local static analysis (REA / disassembly) and iterative AI-assisted engineering. Just as valuable as the final technical discoveries are the **five concrete failure modes** where AI-generated hypotheses or code looked plausible on paper—yet were caught and disproven by **direct binary inspection or physical measurement**.

---

## 1. Core Engineering Loop

Every claim in this repository was held to a single rule: **ground truth beats plausibility**.

1. **Observe physically or dump live state** (PCB IC markings, `service call system_control 9`, `/proc/meminfo`, `dmesg`, oscilloscope/LED/PnP probes).
2. **Disassemble or inspect exact bytes** (ARM Thumb disassembly of `libzteupgrade_jni.so`, Dalvik bytecode of `ZTEUpgrade.apk`, raw string/offset inspection of `u-boot.ext`).
3. **Form a falsifiable hypothesis** and build the smallest reproducible test (e.g., HDD enclosure VBUS LED test vs RGB keyboard; 50 ms `cfgmgr32.dll` PnP monitor).
4. **Automate & unit-test critical binary formats** (`uboot_script_builder.py`, `zte_ota_zip_builder.py`, `dtb_emmc_patcher.py`) so silent formatting bugs cannot recur.

---

## 2. Five AI-Assisted Engineering Bugs Caught via Empirical Verification

| # | Bug / False Claim | How It Happened | How It Was Caught & Fixed |
| :-: | :--- | :--- | :--- |
| **1** | **PowerShell `${var}` stripping** | Inline double-quoted `python -c "..."` in PowerShell 5.1 expanded `${devnum}` and `${loadaddr}` to empty strings before Python ever saw the U-Boot script text. | Verified compiled `.scr` payload bytes; switched to external `.cmd` source files + `uboot_script_builder.py` verification. |
| **2** | **Omitted 8-byte `IH_TYPE_SCRIPT` subheader** | Standard 64-byte `image_header_t` was generated without Amlogic's mandatory 8-byte `[uint32_be len, 0]` script subheader, causing `autoscr` to reject/truncate scripts. | Audited binary layout and encoded the full 72-byte header with dual CRC32 + unit tests in `test_uboot_script_builder.py`. |
| **3** | **RAM self-overwrite (`0x01080000` / `0x02000000`)** | Multiple suggested "one-file" `aml_autoscript` rewrites loaded `u-boot.ext` (`0x01000000`–`0x0109DD36`) right over the executing script at `0x01080000`, silently killing the subsequent `go 0x01000000`. | Built an automated overlap linter inside `tools/uboot_script_builder.py` and kept the verified 2-stage trampoline (`0x01080000` → `0x02000000` → `0x01000000`). |
| **4** | **False "0 V USB VBUS MOSFET" diagnosis** | Because an RGB keyboard stayed dark during `S1` black-screen boots, an agent concluded U-Boot left the 5 V USB rail powered OFF. | User tested a passive HDD enclosure whose LED connects directly to 5 V VBUS — **both `X2` and `X3` lit up immediately**, falsifying the dead-rail theory. |
| **5** | **External AI's false `u-boot.ext` & `ih_type` claims** | An external advisor claimed `u-boot.ext` was `U-Boot 2021.04` with `Out: serial` only, and briefly claimed `IH_TYPE_SCRIPT` was `4` instead of `6`. | Direct byte audit of `u-boot.ext` (`646,455` B) proved `U-Boot 2020.07-dirty armbian-gxl` @ `0x790a1` and `stdout=vidconsole,serial` @ `0x6a6b1`; U-Boot `include/image.h` confirms `IH_TYPE_SCRIPT = 6` (`4` is `IH_TYPE_MULTI`). |

---

## 3. Practical Takeaways for Embedded RE Teams

- **Never inline shell/script templates inside double-quoted PowerShell strings.** Commit `.cmd` sources separately and inspect the extracted payload after compilation.
- **Always validate binary structures with round-trip tests.** A `verify` subcommand catches header/CRC/subheader mismatches in milliseconds instead of costing 30 minutes of physical power-cycling.
- **Separate electrical observations from protocol observations.** A dark smart peripheral (RGB keyboard) only proves missing HID enumeration — a dumb load (HDD enclosure LED) isolates raw VBUS power in 3 seconds.
- **Never trust an AI's quoted version strings or enum integers without opening the binary.** Even confident external models misremember `IH_TYPE_SCRIPT` (`6`) vs `IH_TYPE_MULTI` (`4`) or hallucinate `U-Boot` versions.
- **Add memory-map linting for RAM-constrained SoCs.** A 15-line overlap/ceiling check prevents both `>= 0x40000000` aborts and `0x01080000` self-overwrites automatically.
