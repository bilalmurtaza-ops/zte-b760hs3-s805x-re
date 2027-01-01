# ZTE ZXV10 B760HS3 (Amlogic S805X) — Hardware Reverse Engineering & Mainline Linux 6.12 Bring-Up

[![CI](https://github.com/bilalmurtaza-ops/zte-b760hs3-s805x-re/actions/workflows/ci.yml/badge.svg)](https://github.com/bilalmurtaza-ops/zte-b760hs3-s805x-re/actions/workflows/ci.yml)
[![SoC](https://img.shields.io/badge/SoC-Amlogic_S805X_(gxl__p241__1g)-0f172a?style=flat-square)](docs/01-hardware-and-emmc-layout.md)
[![Hardware](https://img.shields.io/badge/Hardware-ZTE_ZXV10_B760HS3-1e293b?style=flat-square)](docs/01-hardware-and-emmc-layout.md)
[![Kernel](https://img.shields.io/badge/Mainline_Linux-6.12.117--ophub-0284c7?style=flat-square)](docs/03-uboot-internals-and-linux-bringup.md)
[![RAM](https://img.shields.io/badge/RAM-1_GB_DDR4_(Spoofed_2_GB)-dc2626?style=flat-square)](assets/screen-ram-proof.jpg)
[![Tests](https://img.shields.io/badge/Unit_Tests-38%2F38_Passing-16a34a?style=flat-square)](tests/)
[![Python](https://img.shields.io/badge/Toolkit-Python_3.9%2B_Stdlib_Only-334155?style=flat-square)](tools/)
[![License](https://img.shields.io/badge/License-MIT-0284c7?style=flat-square)](LICENSE)
[![AI Prompt](https://img.shields.io/badge/AI_Agent_Prompt-Copy--Paste_Ready-7c3aed?style=flat-square)](AGENT_PROMPT.md)

An evidence-grounded hardware reverse-engineering monograph, Android 7.1.2 Binder/JNI binary audit, bootloader disassembly study, mainline **Armbian Bookworm Linux 6.12** porting guide, post-flash lockout post-mortem, and zero-dependency Python 3 toolkit for the **PTCL ZTE ZXV10 B760HS3** Set-Top Box (`STBAN-ANDROIDSTB-069`).

> [!IMPORTANT]
> **Legal, Ethical & OPSEC Scope**
> All research, probing, and flashing were conducted strictly on **privately owned, retired consumer hardware** for e-waste reduction and local Linux repurposing. **No proprietary firmware images, APKs, shared libraries, compiled `.scr`/`.dtb` artifacts, private keys, or personal credentials** are redistributed here. The rear PCB barcode (`[SERIAL REDACTED]`), unique MAC suffixes (`AC:00:D0:XX:XX:XX`), STBID, CPU serial, local paths, and operator server last octets (`182.176.xxx.xxx`, `182.184.xxx.xxx`, `10.28.xxx.xxx`) have been redacted or anonymized. The MIT license covers only the original code, patches, and documentation authored in this repository.
>
> **Disclaimer & No Warranty:** Everything in this repository is provided **"as is", without warranty of any kind**, strictly for educational and informational purposes. Modifying bootloaders, Device Trees, or internal eMMC carries an inherent risk of **bricking, permanent hardware damage, data loss, voided warranties, or electric shock / short circuits**. Proceed entirely **at your own risk** — the author and contributors assume no liability for any damage, lockout, or loss resulting from using these guides, patches, scripts, or prompts.

> [!NOTE]
> **Transparent Human + AI-Assisted Workflow**
> This investigation paired hands-on hardware testing with local-only reverse-engineering tools and AI-assisted analysis. Every offset, memory address, command string, and patch below is grounded in **direct inspection of physical silicon, live device dumps, or raw binary bytes** — never unverified model output. See [`docs/06-methodology-and-ai-workflow.md`](docs/06-methodology-and-ai-workflow.md) for a candid audit of **five concrete AI-generated bugs** (including PowerShell `${var}` stripping, a missing 8-byte script subheader, and a false 0 V USB VBUS diagnosis) caught and disproven through empirical verification.

> [!WARNING]
> **Learn From Our Mistake — Do NOT Hit the 213 MiB Zombie Boot Lockout**
> **This exact mistake is what locked out our own test unit.** After `armbian-install -a no` succeeded, we rebooted without wiping the legacy Android `boot` partition at **213 MiB (`0xd500000`)** — because `BLANK1="700"` preserves sectors `0`–`700 MiB`, Stock U-Boot `storeboot` kept booting a broken zombie Android kernel instead of Armbian, leaving our box locked out until hardware recovery (`X8` UART or eMMC MaskROM). **If you follow [`docs/04-safe-emmc-installation-guide.md`](docs/04-safe-emmc-installation-guide.md) and run the mandatory 16 MiB wipe at `seek=213` *before* rebooting, you should not hit this lockout.** Full post-mortem: [`docs/05-lockout-postmortem-and-s1-forensics.md`](docs/05-lockout-postmortem-and-s1-forensics.md).

---

> [!TIP]
> **Using an AI coding agent (Claude Code, Antigravity, Codex, Cursor, Gemini CLI)?**
> Skip reading every page manually — copy the ready-made, fail-closed engineering prompt in **[`AGENT_PROMPT.md`](AGENT_PROMPT.md)**. It briefs your agent on every hardware quirk, all **6 fatal traps** (including the 213 MiB zombie Android lockout and `run update` vs `emmc_autoscript` handoff), exact offsets, mandatory off-box backups, and explicit human confirmation gates before any eMMC write.

## Contents

- [Project Milestone Scorecard](#project-milestone-scorecard)
- [Hardware Truth vs. Marketing Claims](#hardware-truth-vs-marketing-claims)
- [Visual Evidence Gallery](#visual-evidence-gallery)
- [Signature Reverse-Engineering Findings](#signature-reverse-engineering-findings)
- [8 GB eMMC Layout & The 213 MiB Zombie Trap](#8-gb-emmc-layout--the-213-mib-zombie-trap)
- [1 GB RAM Ceiling & 2-Stage Trampoline Boot Chain](#1-gb-ram-ceiling--2-stage-trampoline-boot-chain)
- [Five AI-Assisted Bugs Caught by Direct Verification](#five-ai-assisted-bugs-caught-by-direct-verification)
- [Documentation Index](#documentation-index)
- [Zero-Dependency Toolkit (`tools/`) & Quick Start](#zero-dependency-toolkit-tools--quick-start)
- [Repository Structure](#repository-structure)
- [Verification Snapshot](#verification-snapshot)
- [Current Hardware Recovery Status](#current-hardware-recovery-status)

---

## Project Milestone Scorecard

Starting from a locked Android 7.1.2 IPTV box with **no microSD slot**, **no AV-jack reset button**, and **no UART adapter**:

| Phase | Target / Deliverable | Status | Empirical Evidence |
| :--- | :--- | :---: | :--- |
| **1. Hardware Teardown** | Full PCB mapping, IC markings, `X8` UART & `S1` switch ID, RAM spoof proof | ✅ **Verified** | Single `K4A8G165WB-BCRC` (`887 MiB` usable) vs "2 GB" UI |
| **2. Live Bootloader Audit** | Dump Stock U-Boot `V811021` env **without UART** | ✅ **Verified** | Binder tx `9` on `system_control` (`uid=2000` readable) |
| **3. Android & JNI Binary RE** | `ZTEUpgrade.apk` intent flow, BCB writer, ZIP comment parser, 9 `AppName`s | ✅ **Verified** | `0x639cc` / `0x68478` Dalvik; `0x21430` / `0x34b60` Thumb |
| **4. Mainline USB Boot** | Boot Armbian Bookworm `6.12.117-ophub` over Ethernet | ✅ **Verified** | 72-byte `IH_TYPE_SCRIPT` + 2-stage trampoline + 1 GB map |
| **5. Mainline eMMC Bring-Up** | Fix `mmc2: tuning execution failed: -5` on SK Hynix `H8G4a` | ✅ **Verified** | `mmc@74000`: strip HS200, clamp `0x2faf080` (50 MHz DDR52) |
| **6. eMMC Partition & Copy** | `armbian-install -a no` (`p1` FAT32 + `p2` ext4) | ✅ **Verified** | `/dev/mmcblk2` (`7.28 GiB`), `p1` 512M + `p2` 6.1G written |
| **7. Standalone eMMC Boot** | Cold boot directly into Armbian without USB | ⚠️ **Blocked** | Halted by preserved 213 MiB zombie Android `boot`; fix & `X8` UART / MaskROM paths documented |

---

## Hardware Truth vs. Marketing Claims

| Parameter | Vendor UI / Common Assumption | Empirically Verified Ground Truth | Source |
| :--- | :--- | :--- | :--- |
| **Model / Rev** | "PTCL Smart TV Box" | **ZTE ZXV10 B760HS3** (`B760HS3_PTCL`, `STBAN-ANDROIDSTB-069`) | [07-telemetry](docs/07-telemetry-sanitized.md) |
| **SoC** | Generic "Quad-Core" | **Amlogic S805X** (`gxl_p241_1g`, 4× Cortex-A53 `r0p4` / `0xd03`, **1.2 GHz** cap, Mali-450 MP) | [01-hardware](docs/01-hardware-and-emmc-layout.md) |
| **System RAM** | **"2 GB" (spoofed Settings UI)** | **1 GB Samsung DDR4-2400 (`K4A8G165WB-BCRC`)** — `908,484 kB` (`887 MiB`) on Android 3.14, **`905M`** on mainline Linux 6.12 | [RAM Proof](assets/screen-ram-proof.jpg) / [SSH Banner](assets/screen-armbian-ssh-banner.png) |
| **eMMC Flash** | "8 GB" | **SK Hynix `H26M41204HPR` (`H8G4a`)**, 8 GB eMMC 5.1 (`15,269,888` sectors / `7.28 GiB`) | [Macro](assets/pcb-emmc-ram-macro.jpg) |
| **Wi-Fi / LAN** | Wireless + Ethernet | Realtek **`8189FTV`** (2.4 GHz SDIO, `D14`) + `dwmac-meson` via **PPT `PSF-16211`** magnetics | [PCB Photos](#visual-evidence-gallery) |
| **microSD Slot** | Assumed present (S905X-like) | **Absent** (`nosdcard`) | [Front PCB](assets/pcb-front-annotated.jpg) |
| **AV-Jack Reset** | Assumed "toothpick" button in `X12` | **Absent** — `X12` has no switch; recovery tactile switch is underside **`S1`** | [S1 Macro](assets/pcb-s1-switch-macro.jpg) |
| **UART Header** | Unknown | Unpopulated 2×3 header **`X8`** next to 12 V DC jack `X7` (presumed UART; pinout and voltage not yet multimeter-verified) | [UART Macro](assets/pcb-uart-x8-macro.jpg) |
| **Userland ABI** | 64-bit Android assumed | 32-bit `armeabi-v7a` Android 7.1.2 (`NHG47L`, kernel `3.14.29`) on 64-bit `armv8l` CPU | [07-telemetry](docs/07-telemetry-sanitized.md) |
| **USB 5 V VBUS** | Suspected dead on black screen | **Live 5 V on both `X2` and `X3`** (verified via passive HDD enclosure power LED) | [05-postmortem](docs/05-lockout-postmortem-and-s1-forensics.md) |
| **Mainline eMMC** | Plug-and-play HS200 (200 MHz) | Fails (`error -5`) until DTB strips `mmc-hs200-1_8v` and clamps to **50 MHz DDR52** | [03-uboot](docs/03-uboot-internals-and-linux-bringup.md) |

---

## Visual Evidence Gallery

### 1. Annotated PCB Overview

| Front PCB (Component Side) | Rear PCB (Solder Side — Barcode Redacted) |
| :---: | :---: |
| ![ZTE ZXV10 B760HS3 Front PCB Annotated](assets/pcb-front-annotated.jpg) | ![ZTE ZXV10 B760HS3 Rear PCB Annotated](assets/pcb-back-annotated.jpg) |

### 2. Silicon & Board-Level Macro Proofs

| eMMC (`H26M41204HPR`) & DDR4 (`K4A8G165WB`) | Unpopulated 6-Pin UART (`X8`) near `X7` | Underside Recovery Switch (`S1`) |
| :---: | :---: | :---: |
| ![eMMC and Samsung DDR4 macro](assets/pcb-emmc-ram-macro.jpg) | ![X8 unpopulated UART header macro](assets/pcb-uart-x8-macro.jpg) | ![S1 tactile switch macro](assets/pcb-s1-switch-macro.jpg) |

### 3. Live Runtime & Binary-RE Validation Captures

| Spoofed "2 GB" → Actual `887 MiB` RAM | `USB_downHeader` Rejection (`Fault code: 0004`) | Signature Gate (`error code is 10015`) |
| :---: | :---: | :---: |
| ![Device Info HW showing 887 MiB RAM](assets/screen-ram-proof.jpg) | ![ZTE OTA Fault code 0004](assets/screen-ota-fault-0004.png) | ![Android Recovery error 10015](assets/screen-recovery-error-10015.jpg) |

### 4. Live Mainline Linux 6.12 SSH Proof (Windows Direct-Ethernet Link) Before we screwed up :)

Captured over SSH (`root@armbian`) from the host Windows laptop while the B760HS3 was running **Armbian OS `v26.11.0` (`6.12.117-ophub`, Debian 12 Bookworm)** on the isolated direct-Ethernet ICS subnet (`192.168.137.93`):

| Armbian SSH Login Banner (`uptime 2m`) | Live `htop` (`uptime 00:09:05`, 4 Cortex-A53 Cores) |
| :---: | :---: |
| ![Armbian OS v26.11.0 Linux 6.12.117-ophub SSH banner](assets/screen-armbian-ssh-banner.png) | ![htop on Armbian Linux 6.12 showing 4 cores and 148M/905M RAM](assets/screen-armbian-htop.png) |

| Metric Observed Live on Mainline Linux 6.12 | Value | Technical Significance |
| :--- | :--- | :--- |
| **OS / Kernel** | `Armbian v26.11.0` / **`6.12.117-ophub`** | Confirms full mainline Debian 12 Bookworm boot on S805X (`Aml.S905x` profile) |
| **LAN IPv4 (Direct Ethernet)** | `192.168.137.93` (`RX today: 214 KiB`) | Confirms `dwmac-meson` Ethernet + DHCP + OpenSSH (`root@pts/0`) working |
| **Kernel-Visible RAM** | **`905M`** (`148M/905M` idle, `19%` at login) | **4th independent proof** of 1 GB physical DDR4 (`~16–19%` idle leaves >700 MiB free for services) |
| **CPU / Thermals** | **4 cores online** (`0`–`3`), **`53°C`**, load `0.58 0.76 0.48` | Healthy thermal headroom under the stock passive aluminum heatsink |
| **Mounted Storage (eMMC Layout)** | `28% of 6.6G` (`/`) & `39% of 510M` (`/boot`) | Matches `armbian-install -a no` (`mmcblk2p1` 512M FAT32 + `mmcblk2p2` rootfs) |
| **Key Mainline Daemons Active** | `rngd -r /dev/hwrng`, `NetworkManager`, `chronyd`, `vnstatd`, `watchdog`, `agetty` (`115200`), `sshd` | Confirms **Amlogic hardware RNG (`/dev/hwrng`)**, `nowatchdog`, serial console, and networking all operational |

---

## Signature Reverse-Engineering Findings

Every claim below links to the exact monograph, offset, or reproducible tool:

1. **Unprivileged Stock U-Boot Env Extraction (`libsystemcontrolservice.so`):**
   - `BnISystemControlService::onTransact` sits at **`0x61dd`** (`3,012 B`, VTable **`0xe59c`**).
   - Binder transaction **`9` (`getBootenv`)** is readable from unprivileged ADB shell (`uid=2000`), while transaction **`10` (`setBootenv`)** enforces `uid == 1000`. That exposed the complete Stock U-Boot `V811021` environment (`bootcmd=bootsys`, `storeboot`, `update`, `recovery_from_udisk`, `usb_burning=update 1000`, `loadaddr=1080000`) **without soldering UART**.
2. **Software Entry into Recovery (`ZTEUpgrade.apk` → `libzteupgrade_jni.so`):**
   - `UpgradeService.onCreate()` (Dalvik **`0x639cc`**) registers dynamic receiver **`al`**; `al.onReceive()` (**`0x68478`–`0x684b2`**) forwards the `rebootCmd` extra to `UpgradeServiceJni.UpgradeReboot()` (native **`0x11244`**).
   - `NUP_EnterRecovery` (**`0x21430`**) executes the exact BCB writer stored at file offset **`0x49081`**:
     ```bash
     echo boot-recovery > /tmp/misc;dd if=/tmp/misc of=/dev/block/misc;dd if=/dev/zero of=/dev/block/misc seek=13 count=1 bs=1
     ```
3. **ZTE USB OTA 96-Byte ZIP Comment Format (`USB_downHeader` @ `0x34b60`–`0x34c02`):**
   - Requires `uint16_le` at `filelen - 2` (`comment_length`) `> 0x5f`, reads `signOffset` at `filelen - 6`, and validates `comment_length - signOffset == 0x60` (`96` bytes) — otherwise aborts with **`Fault code: 0004`**. Enumerates **9 recognized `AppName` targets** (`0x250ea`–`0x251b8`): `ota`, `incpackage`, `incpack`, `uboot`, `bootloader0`, `bootloader1`, `recovery`, `middleware`, `middleware_app`.
   - Passing `USB_downHeader` advances cleanly to Stock Android Recovery's cryptographic signature gate (**`error code is 10015`**).
4. **Mainline `u-boot.ext` Exact Binary Audit (`646,455` bytes / `0x9DD37`):**
   - Version @ **`0x790a1`**: `U-Boot 2020.07-dirty (Mar 12 2023 - 16:08:54 -0400) armbian-gxl`
   - Console @ **`0x6a6b1`**: `stdout=vidconsole,serial`
   - Boot order @ **`0x6ad34`**: `boot_targets=romusb mmc0 mmc1 mmc2 usb0 pxe dhcp ` — equal-length 19-byte swap at **`0x6ad48`** (`437576`) puts **`usb0`** first (`usb0 mmc0 mmc1 mmc2`).
5. **Linux 6.12 eMMC HS200 Failure Fix (`mmc@74000`):**
   - Mainline kernel `6.12.117-ophub` failed eMMC probe with `mmc2: tuning execution failed: -5` because stock `meson-gxl-s805x-p241.dtb` selects `mmc-hs200-1_8v` at **200 MHz (`<0xbebc200>`)**. Removing `mmc-hs200-1_8v;` and clamping `max-frequency` to **`<0x2faf080>` (50 MHz DDR52)** brings `/dev/mmcblk2` (`MMC H8G4a`, `7.28 GiB`) online cleanly.

<details>
<summary><b>Click to expand: exact <code>USB_downHeader</code> ARM Thumb check &amp; <code>mmc@74000</code> DTS diff</b></summary>

```asm
; libzteupgrade_jni.so — USB_downHeader (0x34b60..0x34c02)
0x34b74: adds  r6, r3, r6       ; r6 = uint16_le at (filelen - 2) [comment_length]
0x34b94: cmp   r6, #0x5f        ; comment_length > 95 (0x5F)?
0x34b96: bhi   #0x34ba8         ; NO -> "Annotation length is error" (Fault code: 0004)
0x34bb4: adds  r4, r3, r4       ; r4 = uint16_le at (filelen - 6) [signOffset]
0x34bba: subs  r5, r6, r4       ; customLength = comment_length - signOffset
0x34bec: cmp   r5, #0x60        ; customLength == 96 (0x60)?
```

```diff
--- a/meson-gxl-s805x-p241.dts
+++ b/meson-gxl-s805x-p241.dts
@@ -1,6 +1,5 @@
 		mmc@74000 {
 			compatible = "amlogic,meson-gx-mmc";
-			max-frequency = <0xbebc200>;
-			mmc-hs200-1_8v;
+			max-frequency = <0x2faf080>;
 			mmc-ddr-1_8v;
 		};
```

</details>

---

## 8 GB eMMC Layout & The 213 MiB Zombie Trap

Measured across Stock Android (`/proc/partitions`, `mmcblk0`) and post-install Armbian (`mmcblk2`, `15,269,888` sectors). `armbian-install -a no` preserves `0`–`700 MiB` (`BLANK1="700"`), overwriting Android `/system` while leaving Android's `boot` partition intact at **213 MiB**:

```mermaid
flowchart LR
    BL["0 - ~1 MiB<br/>BL2/BL30 + Stock U-Boot<br/>V811021 (NEVER wipe)"]
    ENV["p1 env (4 MiB)<br/>bootcmd = bootsys"]
    BOOT["p2 boot @ 213 MiB (0xd500000)<br/>64 MiB Android 3.14.29<br/>ZOMBIE TRAP IF UNWIPED"]
    MID["p3 logo (V810044) · p4 recovery (V810003)<br/>p5 dtb · p6 /tee · p7 misc (BCB)<br/>p8-p12 reserved / cache"]
    GAP["700 MiB BLANK1 Boundary<br/>(sector 1,433,600)"]
    P1["Armbian mmcblk2p1<br/>512 MiB FAT32 (BOOT_EMMC)"]
    P2["Armbian mmcblk2p2<br/>6.1 GiB ext4 (ROOTFS_EMMC)<br/>Overwrites Android /system"]

    BL --> ENV --> BOOT --> MID --> GAP --> P1 --> P2
```

> **What happened to us (and how you avoid it):** Stock `storeboot` runs `if imgread kernel boot ${loadaddr}; then bootm ${loadaddr}; fi; run update;`. We skipped wiping the 213 MiB header before rebooting, so U-Boot kept booting the leftover Android kernel (which hung on the PTCL logo after `/system` was overwritten) and never reached `run update` or `emmc_autoscript`. **Zeroing the first 16 MiB at `seek=213` *before* your first reboot** (as documented in [`docs/04-safe-emmc-installation-guide.md`](docs/04-safe-emmc-installation-guide.md)) avoids the trap we fell into.

---

## 1 GB RAM Ceiling & 2-Stage Trampoline Boot Chain

Stock U-Boot executes `aml_autoscript` at `0x01080000` (`16.5 MiB`), which sits **directly inside** the footprint of mainline `u-boot.ext` (`0x01000000`–`0x0109DD36`). A single-script `fatload` overwrites itself mid-execution. Meanwhile, Ophub's generic `loadaddr=0x44000000` (`1,088 MiB`) exceeds the physical **1 GiB DDR4 ceiling (`0x3FFFFFFF`)**, causing ARMv8 Synchronous Abort `esr 0x96000010`.

```mermaid
flowchart LR
    A["Stock U-Boot V811021<br/>(eMMC Sector 0)"] -->|"fatload usb 0 0x01080000"| B["aml_autoscript<br/>(72B IH_TYPE_SCRIPT @ 0x01080000)"]
    B -->|"fatload usb 0 0x02000000"| C["chain.scr Trampoline<br/>(32 MiB Safe Zone @ 0x02000000)"]
    C -->|"fatload usb 0 0x01000000<br/>go 0x01000000"| D["Mainline u-boot.ext<br/>(U-Boot 2020.07-dirty<br/>0x01000000..0x0109DD36)"]
    D -->|"boot_targets: usb0 first"| E["boot.scr & uEnv.txt<br/>(loadaddr @ 0x02000000)"]
    E -->|"booti 0x11000000 0x15000000 0x08008000"| F["Linux 6.12.117-ophub<br/>+ 50 MHz DDR52 DTB"]
```

| Address | Decimal | Allocation | Reason |
| :--- | ---: | :--- | :--- |
| `0x01000000`–`0x0109DD36` | `16.0–16.6 MiB` | `u-boot.ext` (`646,455 B`) | Mainline U-Boot 2020.07 payload |
| `0x01080000` | `16.5 MiB` | Stock `aml_autoscript` | **Collides with `u-boot.ext`** — must bounce via `chain.scr` |
| `0x02000000` | `32 MiB` | `chain.scr` / `uEnv.txt` buffer | Clear of `0x0109DD36` overlap |
| `0x08008000` | `128 MiB` | `fdt_addr_r` | Patched `meson-gxl-s805x-p241.dtb` |
| `0x11000000` | `272 MiB` | `kernel_addr_r` | Mainline Linux `zImage` / `Image` |
| `0x15000000` | `336 MiB` | `ramdisk_addr_r` | Initial ramdisk `uInitrd` |
| `0x20000000` | `512 MiB` | `fdt_high` ceiling | Prevents FDT relocation toward upper DRAM |
| **`0x40000000`** | **`1,024 MiB`** | **Physical DRAM end** | **`0x44000000` (`1,088 MiB`) triggers `esr 0x96000010`** |

*(Android 7.1.2 FUSE write-back caching was a fourth boot hurdle, fixed via explicit `sm unmount public:8,1` / Win32 `FlushFileBuffers`.)*

---

## Five AI-Assisted Bugs Caught by Direct Verification

| # | Defect / False Claim | Root Cause | Empirical Catch & Permanent Guardrail |
| :-: | :--- | :--- | :--- |
| **1** | **Silent `${var}` stripping** | Double-quoted `python -c` in PowerShell 5.1 expanded `${loadaddr}` / `${devnum}` to empty strings | Extracted compiled `.scr` text; moved to standalone `.cmd` files + `verify` subcommand |
| **2** | **Missing 8-byte script subheader** | Generated 64-byte `image_header_t` without Amlogic's `[len, 0]` subheader | Enforced 72-byte `IH_TYPE_SCRIPT` (`ih_type=6`) + dual CRC32 + unit tests |
| **3** | **`0x01080000` self-overwrite** | Single-script rewrites loaded `u-boot.ext` over the executing script | Built automated overlap & 1 GB ceiling linter into `uboot_script_builder.py` |
| **4** | **False "0 V USB VBUS" diagnosis** | Assumed dark RGB keyboard meant U-Boot cut 5 V rail | Passive HDD enclosure power LED lit immediately on **both `X2` and `X3`** |
| **5** | **Hallucinated `u-boot.ext` & `ih_type` values** | External AI claimed `U-Boot 2021.04 / Out: serial` and `IH_TYPE_SCRIPT = 4` | Raw byte audit proved `U-Boot 2020.07-dirty` + `stdout=vidconsole,serial`; `include/image.h` defines `IH_TYPE_SCRIPT = 6` (`4` is `MULTI`) |

Full write-up: [`docs/06-methodology-and-ai-workflow.md`](docs/06-methodology-and-ai-workflow.md).

---

## Documentation Index

| # | Monograph | What You'll Find |
| :-: | :--- | :--- |
| 01 | [Hardware & eMMC Layout](docs/01-hardware-and-emmc-layout.md) | Silicon BOM, 1 GB vs 2 GB RAM spoof proof, PCB headers (`X1`–`X12`, `S1`, `D12`), 14-partition eMMC table |
| 02 | [Android RE & OTA Protocol](docs/02-android-re-and-ota-protocol.md) | `ISystemControlService` tx 9/10, `ZTEUpgrade.apk` intent flow, `libzteupgrade_jni.so` `0x21430` BCB & `0x34b60` ZIP header, 9 `AppName`s |
| 03 | [U-Boot Internals & Linux Bring-Up](docs/03-uboot-internals-and-linux-bringup.md) | Live `V811021` env, 4 bootloader traps, `u-boot.ext` binary audit & patch, Linux 6.12 eMMC 50 MHz DTB fix |
| 04 | [Safe eMMC Installation Guide](docs/04-safe-emmc-installation-guide.md) | Trap-free Armbian Bookworm install sequence including the **mandatory 213 MiB zombie wipe** |
| 05 | [Lockout Post-Mortem & S1 Forensics](docs/05-lockout-postmortem-and-s1-forensics.md) | Timeline, `S1` hold-duration matrix, 5 V VBUS test, 50 ms Windows PnP USB Burning Mode audit, `X8` / MaskROM recovery |
| 06 | [Methodology & AI Workflow](docs/06-methodology-and-ai-workflow.md) | Empirical human+AI loop & lessons from all 5 caught engineering bugs |
| 07 | [Sanitized Telemetry Reference](docs/07-telemetry-sanitized.md) | Cleaned `getprop`, `/proc/cpuinfo`, `/proc/meminfo`, Stock U-Boot env, Armbian `lsblk`, anonymized endpoints |

---

## Zero-Dependency Toolkit (`tools/`) & Quick Start

All **7 CLI utilities** rely strictly on **Python 3.9+ standard library** (zero pip installs required; `Pillow` in `requirements.txt` is only optional for regenerating annotated images).

| Tool | Key Capabilities |
| :--- | :--- |
| [`uboot_script_builder.py`](tools/uboot_script_builder.py) | `build` / `verify` 72-byte `IH_TYPE_SCRIPT` (`ih_type=6`) images + `lint` for `>= 0x40000000` & `0x01080000` overlap |
| [`uboot_ext_patcher.py`](tools/uboot_ext_patcher.py) | `inspect` version/`stdout`/`boot_targets` offsets; length-preserving `usb0`-first byte swap (`patch`) |
| [`dtb_emmc_patcher.py`](tools/dtb_emmc_patcher.py) | Strip `mmc-hs200-1_8v;` and clamp `mmc@74000` to `<0x2faf080>` (50 MHz DDR52) via `patch-dts` or `patch-dtb` |
| [`zte_binder_env_dump.py`](tools/zte_binder_env_dump.py) | Live ADB Binder tx `9` dumper + offline UTF-16LE `Parcel` decoder (`--decode-stdin`) |
| [`zte_ota_zip_builder.py`](tools/zte_ota_zip_builder.py) | Build & validate ZTE USB OTA archives matching `USB_downHeader` (`0x34b60`: `comment_len > 0x5f`, `custom_len == 96`) |
| [`stb_dhcp_server.py`](tools/stb_dhcp_server.py) | Minimal RFC 2131 UDP 67/68 DHCP responder for direct-Ethernet headless bring-up |
| [`win_pnp_usb_watcher.py`](tools/win_pnp_usb_watcher.py) | 50 ms Windows `cfgmgr32.dll` PnP arrival monitor highlighting Amlogic MaskROM (`1B8E:C003`) |

```bash
# 1. Run all 7 offline unit-test suites (no STB hardware required)
python -m unittest discover -s tests -v

# 2. Build, lint & verify the 2-stage U-Boot scripts into /tmp
python tools/uboot_script_builder.py build boot/aml_autoscript.cmd /tmp/aml_autoscript --name aml_autoscript
python tools/uboot_script_builder.py lint boot/aml_autoscript.cmd --script-load-addr 0x01080000
python tools/uboot_script_builder.py verify /tmp/aml_autoscript

# 3. Inspect or patch a mainline u-boot.ext (bring your own Armbian image)
python tools/uboot_ext_patcher.py inspect path/to/u-boot.ext
python tools/uboot_ext_patcher.py patch path/to/u-boot.ext -o /tmp/u-boot.ext.patched

# 4. Patch S805X eMMC controller timing in DTS or binary DTB (patch-dtb requires dtc)
python tools/dtb_emmc_patcher.py patch-dts path/to/board.dts /tmp/board-50mhz.dts

# 5. Build & validate a conforming 96-byte ZTE USB_downHeader test ZIP
python tools/zte_ota_zip_builder.py build /tmp/update.zip --manifest boot/zteSTBVer.example.cfg
python tools/zte_ota_zip_builder.py verify /tmp/update.zip

# 6. Watch Windows PnP arrivals at 50 ms cadence while testing MaskROM / S1
python tools/win_pnp_usb_watcher.py --interval-ms 50 --duration 30
```

---

## Repository Structure

```text
zte-b760hs3-s805x-re/
├── README.md
├── AGENT_PROMPT.md                              # Copy-paste fail-closed prompt for AI agents (Claude/Codex/Antigravity)
├── LICENSE                                      # MIT License (original code & docs only)
├── .gitignore                                   # Blocks vendor binaries, *.scr, *.dtb, *.zip, secrets
├── requirements.txt                             # Stdlib-only runtime; optional Pillow for asset gen
├── docs/                                        # 7 empirically verified technical monographs
│   ├── 01-hardware-and-emmc-layout.md
│   ├── 02-android-re-and-ota-protocol.md
│   ├── 03-uboot-internals-and-linux-bringup.md
│   ├── 04-safe-emmc-installation-guide.md
│   ├── 05-lockout-postmortem-and-s1-forensics.md
│   ├── 06-methodology-and-ai-workflow.md
│   └── 07-telemetry-sanitized.md
├── boot/                                        # Clean source scripts, templates & DTS patch
│   ├── aml_autoscript.cmd                       # Stage 1 (0x01080000 -> chain.scr @ 0x02000000)
│   ├── chain.cmd                                # Stage 2 (0x02000000 -> u-boot.ext @ 0x01000000)
│   ├── boot.cmd                                 # Mainline U-Boot 1 GB-safe boot script
│   ├── uEnv.example.txt
│   ├── armbian_first_run.example.txt
│   ├── zteSTBVer.example.cfg
│   └── dts/meson-gxl-s805x-p241-emmc-50mhz.patch
├── tools/                                       # 7 zero-dependency Python 3 CLIs
├── tests/                                       # 7 deterministic offline unittest suites (38 tests)
└── assets/                                      # 10 annotated, web-optimized & PII-redacted images
```

---

## Verification Snapshot

Latest offline verification run prior to publication:
- **Unit Tests:** `38/38` passed across all `7` tool suites (`python -m unittest discover -s tests -v`).
- **CLI Smoke Tests:** Compiled, verified (`hcrc_ok=True`, `dcrc_ok=True`, `ih_type=6`), and linted `aml_autoscript.cmd`, `chain.cmd`, and `boot.cmd`; built and validated a test `update.zip` (`comment_len=96`, `sign_offset=0`, `custom_len=96`); verified `dtb_emmc_patcher.py` indentation preservation; verified `--help` across all `7` tools.
- **OPSEC & Binary Hygiene:** Automated recursive scan returned **`0` hits** for credentials, local paths, full MACs, STBID, CPU serial, PCB barcode, un-anonymized operator IPs, or vendor binary extensions (`.apk`, `.so`, `.dex`, `.bin`, `.img`, `.exe`, `.dll`, `.dat`, `.scr`, `.dtb`, `.zip`).
- **Visual & Link Integrity:** All `10` assets visually inspected post-redaction (including live Armbian `6.12.117-ophub` SSH proofs); all relative Markdown links and image embeds verified programmatically.

---

## Current Hardware Recovery Status

Empirical testing confirmed two boundaries on this specific unit after Android `/system` was overwritten without wiping the 213 MiB header:
1. Holding **`S1`** for `4–5 s` crosses Amlogic's `upgrade_key` (`sleep 3`) check and enters an active-HDMI black screen, but **does not flash USB** on either `X2` or `X3` (despite verified live 5 V VBUS).
2. A 50 ms Windows `cfgmgr32.dll` PnP probe over a male-to-male USB-A cable recorded **`0` arrivals** of `1B8E:C003`.

The remaining verified recovery paths (requiring hardware not on hand during the initial sprint) are documented in [`docs/05-lockout-postmortem-and-s1-forensics.md`](docs/05-lockout-postmortem-and-s1-forensics.md):
- **UART on `X8`** *(recommended; presumed 3.3 V — verify pinout and voltage with a multimeter first)* — interrupt Stock U-Boot at `115200 8N1` and erase the 213 MiB Android `boot` header via `store write boot` or fix `bootcmd`.
- **eMMC `CLK`/`D0` short to `GND`** — force S805X MaskROM (`1B8E:C003`) for recovery via Amlogic USB Burning Tool.

---

## Upstream & Related Work

- [ophub/amlogic-s9xxx-armbian](https://github.com/ophub/amlogic-s9xxx-armbian) — Community Amlogic TV-box Armbian fork that produced the `6.12.117-ophub` image used in this bring-up (see our device report in [Discussion #3846](https://github.com/ophub/amlogic-s9xxx-armbian/discussions/3846)).
- [armbian/build](https://github.com/armbian/build) — Official upstream Armbian build framework. *(Note: `ophub/amlogic-s9xxx-armbian` is an independent third-party fork and is not supported on the official Armbian forums — direct `-ophub` issues/questions to the `ophub` repository.)*
- [bilalmurtaza-ops/kasda-kw58283-bcm6318-re](https://github.com/bilalmurtaza-ops/kasda-kw58283-bcm6318-re) — Companion hardware reverse-engineering monograph, security audit, and hardened console for the Kasda KW58283 (Broadcom BCM6318) DSL gateway.

---

## License

MIT License — see [LICENSE](LICENSE). All vendor trademarks (`ZTE`, `Amlogic`, `PTCL`, `Samsung`, `SK Hynix`, `Realtek`) belong to their respective owners and are referenced solely for factual hardware identification.
