# ZTE ZXV10 B760HS3 (Amlogic S805X) — Hardware Reverse Engineering & Mainline Linux 6.12 Bring-Up

[![SoC](https://img.shields.io/badge/SoC-Amlogic_S805X_(gxl__p241__1g)-0ea5e9?style=flat-square)](docs/01-hardware-and-emmc-layout.md)
[![Target](https://img.shields.io/badge/Hardware-ZTE_ZXV10_B760HS3-10b981?style=flat-square)](docs/01-hardware-and-emmc-layout.md)
[![Kernel](https://img.shields.io/badge/Mainline_Linux-6.12.117--ophub-f59e0b?style=flat-square)](docs/03-uboot-internals-and-linux-bringup.md)
[![License](https://img.shields.io/badge/License-MIT-slate?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/Tools-Python_3.9%2B_Stdlib_Only-3b82f6?style=flat-square)](tools/)

A peer-reviewable hardware reverse-engineering monograph, bootloader analysis, mainline Armbian Linux 6.12 porting guide, lockout post-mortem, and zero-dependency Python 3 toolkit for the **PTCL ZTE ZXV10 B760HS3** Set-Top Box (`STBAN-ANDROIDSTB-069`).

> [!NOTE]
> **Ethical & Educational Scope:** This research was conducted on a privately owned, retired consumer set-top box for e-waste reduction and hardware repurposing (converting retired IPTV hardware into a local Debian 12 home server). No proprietary vendor firmware, APKs, shared libraries, private keys, or personal identifiers are published in this repository. All unique device serials, MAC suffixes, barcodes, credentials, and operator server last octets have been redacted or anonymized.

---

## Executive Summary

Starting from a locked operator Android 7.1.2 IPTV box with **no microSD slot**, **no AV-jack reset switch**, and **no UART adapter**, this project:

1. **Mapped the physical PCB and silicon**, proving the board ships with **1 GB Samsung DDR4-2400 (`K4A8G165WB-BCRC`, `887 MiB` usable)** despite the PTCL Settings UI spoofing **"2 GB RAM"**.
2. **Reverse engineered ZTE's Android Binder and OTA stack** (`libsystemcontrolservice.so`, `ZTEUpgrade.apk`, `libzteupgrade_jni.so`), recovering the live Stock U-Boot `V811021` environment without UART and documenting the exact **96-byte custom ZIP comment parser** (`USB_downHeader` @ `0x34b60`) behind `Fault code: 0004`.
3. **Solved four bootloader traps** to boot mainline **Armbian Bookworm Linux `6.12.117-ophub`** via a 2-stage RAM trampoline (`0x01080000` → `0x02000000` → `0x01000000`) within the strict **1 GB RAM ceiling** (`0x00000000`–`0x3FFFFFFF`).
4. **Fixed Linux 6.12 eMMC bring-up** (`mmc2: tuning execution failed: -5`) by patching `meson-gxl-s805x-p241.dtb` to strip `mmc-hs200-1_8v` and clamp `mmc@74000` from 200 MHz to **50 MHz DDR52**.
5. **Documented the post-`armbian-install` lockout post-mortem**, identifying the preserved **213 MB zombie Android `boot` partition** trap and providing the exact pre-reboot wipe sequence so future porters avoid bricking.

> [!WARNING]
> **Installing to internal eMMC?** Do **NOT** reboot immediately after `armbian-install -a no`. Because `BLANK1="700"` leaves the legacy Android `boot` partition intact at **213 MB (`0xd500000`)**, Stock U-Boot `storeboot` will boot a broken zombie Android kernel instead of Armbian. Read [Safe eMMC Installation Guide](docs/04-safe-emmc-installation-guide.md) and [Lockout Post-Mortem & S1 Forensics](docs/05-lockout-postmortem-and-s1-forensics.md) first.

---

## Hardware Truth vs. Marketing Claims

| Parameter | Vendor UI / Common Assumption | Empirically Verified Ground Truth | Evidence |
| :--- | :--- | :--- | :--- |
| **SoC** | Generic "Quad-Core" | **Amlogic S805X** (`gxl_p241_1g`, Cortex-A53 `r0p4` @ 1.2 GHz) | [01-hardware-and-emmc-layout.md](docs/01-hardware-and-emmc-layout.md) |
| **RAM** | **"2 GB" (Spoofed UI string)** | **1 GB Samsung DDR4-2400 (`K4A8G165WB-BCRC`)** — `908,484 kB` (`887 MiB`) visible | [RAM Proof](assets/screen-ram-proof.jpg) / [Macro](assets/pcb-emmc-ram-macro.jpg) |
| **eMMC Flash** | "8 GB" | **SK Hynix `H26M41204HPR` (`H8G4a`)**, 8 GB eMMC 5.1 (`7,634,944` 1K blocks) | [Macro](assets/pcb-emmc-ram-macro.jpg) |
| **microSD Slot** | Assumed present (like S905X boxes) | **None** (`nosdcard`) | [Front PCB](assets/pcb-front-annotated.jpg) |
| **AV-Jack Reset Switch** | Assumed "toothpick" button in `X12` | **None** — `X12` contains no tactile switch; recovery switch is underside **`S1`** | [S1 Macro](assets/pcb-s1-switch-macro.jpg) |
| **UART Header** | Unknown | Unpopulated 6-pin header **`X8`** adjacent to 12V jack `X7` (3.3 V logic) | [UART Macro](assets/pcb-uart-x8-macro.jpg) |
| **Execution Mode** | 64-bit OS assumed | 32-bit `armeabi-v7a` Android 7.1.2 userland on 64-bit `armv8l` CPU | [07-telemetry-sanitized.md](docs/07-telemetry-sanitized.md) |
| **Mainline eMMC** | Plug-and-play HS200 | Fails (`error -5`) until DTB strips `mmc-hs200-1_8v` and clamps to **50 MHz DDR52** | [03-uboot-internals-and-linux-bringup.md](docs/03-uboot-internals-and-linux-bringup.md) |

---

## Annotated PCB Overview

| Front PCB (Component Side) | Rear PCB (Solder Side, Barcode Redacted) |
| :---: | :---: |
| ![ZTE ZXV10 B760HS3 Front PCB Annotated](assets/pcb-front-annotated.jpg) | ![ZTE ZXV10 B760HS3 Rear PCB Annotated](assets/pcb-back-annotated.jpg) |

---

## Verified Mainline Boot Chain Architecture

To bypass Stock U-Boot `V811021`'s `0x01080000` self-overwrite bug and stay strictly below the **1 GB physical RAM ceiling (`0x3FFFFFFF`)**, the boot sequence uses a non-overlapping **2-stage RAM trampoline**:

```mermaid
flowchart LR
    A["Stock U-Boot V811021<br/>(eMMC Sector 0)"] -->|"fatload usb 0 0x01080000"| B["aml_autoscript<br/>(72B IH_TYPE_SCRIPT @ 0x01080000)"]
    B -->|"fatload usb 0 0x02000000"| C["chain.scr Trampoline<br/>(32 MB Safe Zone @ 0x02000000)"]
    C -->|"fatload usb 0 0x01000000<br/>go 0x01000000"| D["Mainline u-boot.ext<br/>(U-Boot 2020.07-dirty<br/>0x01000000..0x0109DD37)"]
    D -->|"boot_targets: usb0 first"| E["boot.scr & uEnv.txt<br/>(loadaddr @ 0x02000000)"]
    E -->|"booti 0x11000000 0x15000000 0x08008000"| F["Linux 6.12.117-ophub<br/>+ 50 MHz DDR52 DTB"]
```

---

## Documentation Index

| # | Monograph | Focus |
| :-: | :--- | :--- |
| 01 | [Hardware & eMMC Layout](docs/01-hardware-and-emmc-layout.md) | Silicon BOM, 1 GB vs 2 GB RAM spoof proof, PCB headers (`X1`–`X12`, `S1`, `D12`), 14-partition eMMC table |
| 02 | [Android RE & OTA Protocol](docs/02-android-re-and-ota-protocol.md) | `ISystemControlService` Binder tx 9/10, `ZTEUpgrade.apk` intent flow, `libzteupgrade_jni.so` `0x21430` BCB writer & `0x34b60` 96-byte ZIP comment parser |
| 03 | [U-Boot Internals & Linux Bring-Up](docs/03-uboot-internals-and-linux-bringup.md) | Live `V811021` env dump, 4 bootloader traps solved, `u-boot.ext` `boot_targets` binary patch, Linux 6.12 eMMC 50 MHz DTB fix |
| 04 | [Safe eMMC Installation Guide](docs/04-safe-emmc-installation-guide.md) | Reproducible Armbian Bookworm eMMC install including the **mandatory 213 MB Android `boot` wipe** |
| 05 | [Lockout Post-Mortem & S1 Forensics](docs/05-lockout-postmortem-and-s1-forensics.md) | Root cause of the post-flash lockout, `S1` hold-timing matrix, 5 V VBUS verification, 50 ms Windows PnP USB audit, hardware recovery paths |
| 06 | [Methodology & AI-Assisted RE Workflow](docs/06-methodology-and-ai-workflow.md) | Empirical human-in-the-loop workflow + **5 concrete AI-generated engineering bugs** caught via direct binary/hardware verification |
| 07 | [Sanitized Telemetry Reference](docs/07-telemetry-sanitized.md) | Cleaned `getprop`, `/proc/cpuinfo`, `/proc/meminfo`, partition layout, Stock U-Boot env, and Armbian `lsblk` snapshots |

---

## Toolkit (`tools/`) — Zero-Dependency Python 3 CLIs

All 7 tools use **Python 3.9+ standard library only** and contain zero hardcoded local paths or credentials:

| Tool | Purpose |
| :--- | :--- |
| [`uboot_script_builder.py`](tools/uboot_script_builder.py) | Build, verify, and inspect 72-byte `IH_TYPE_SCRIPT` (`ih_type=6`) images with a **1 GB RAM ceiling & `0x01080000` self-overwrite linter** |
| [`uboot_ext_patcher.py`](tools/uboot_ext_patcher.py) | Inspect `u-boot.ext` metadata (`version`, `stdout`, `boot_targets`) and perform length-preserving `usb0`-first byte swaps |
| [`dtb_emmc_patcher.py`](tools/dtb_emmc_patcher.py) | Remove `mmc-hs200-1_8v;` and clamp `mmc@74000` `max-frequency` to `<0x2faf080>` (50 MHz DDR52) in DTS or DTB (via `dtc`) |
| [`zte_binder_env_dump.py`](tools/zte_binder_env_dump.py) | Decode Android Binder UTF-16LE `Parcel` hex responses and dump Stock U-Boot env vars via ADB (`service call system_control 9`) |
| [`zte_ota_zip_builder.py`](tools/zte_ota_zip_builder.py) | Build and verify ZTE USB OTA packages matching `USB_downHeader` (`0x34b60`): `comment_len > 0x5f`, `customLength == 96` |
| [`stb_dhcp_server.py`](tools/stb_dhcp_server.py) | Minimal RFC 2131 UDP 67/68 DHCP responder for direct-Ethernet headless Armbian bring-up |
| [`win_pnp_usb_watcher.py`](tools/win_pnp_usb_watcher.py) | 50 ms Windows `cfgmgr32.dll` PnP device-arrival monitor for catching transient Amlogic USB Burning Mode (`1B8E:C003`) |

---

## Boot Sources & Device Tree Patch (`boot/`)

- [`boot/aml_autoscript.cmd`](boot/aml_autoscript.cmd) — Stage-1 Stock U-Boot script (`0x01080000` → `chain.scr @ 0x02000000`)
- [`boot/chain.cmd`](boot/chain.cmd) — Stage-2 trampoline (`0x02000000` → `u-boot.ext @ 0x01000000`)
- [`boot/boot.cmd`](boot/boot.cmd) — Mainline U-Boot 2020.07 script using the 1 GB-safe memory map
- [`boot/uEnv.example.txt`](boot/uEnv.example.txt) — Sanitized Armbian `uEnv.txt` template
- [`boot/armbian_first_run.example.txt`](boot/armbian_first_run.example.txt) — Sanitized headless first-boot provisioning template
- [`boot/zteSTBVer.example.cfg`](boot/zteSTBVer.example.cfg) — Documented ZTE USB OTA manifest template
- [`boot/dts/meson-gxl-s805x-p241-emmc-50mhz.patch`](boot/dts/meson-gxl-s805x-p241-emmc-50mhz.patch) — Unified DTS diff fixing Linux 6.12 eMMC HS200 `error -5`

---

## Quick Start & Verification

```bash
# Run all 5 offline unit-test suites (no STB hardware required)
python -m unittest discover -s tests -v

# Compile and lint the 2-stage U-Boot scripts into a temporary build folder
python tools/uboot_script_builder.py build boot/aml_autoscript.cmd /tmp/aml_autoscript --name aml_autoscript
python tools/uboot_script_builder.py lint boot/aml_autoscript.cmd --script-load-addr 0x01080000
python tools/uboot_script_builder.py verify /tmp/aml_autoscript

# Inspect a mainline u-boot.ext binary (bring your own Armbian image)
python tools/uboot_ext_patcher.py inspect path/to/u-boot.ext
```

---

## Related Work

- [bilalmurtaza-ops/kasda-kw58283-bcm6318-re](https://github.com/bilalmurtaza-ops/kasda-kw58283-bcm6318-re) — Companion hardware reverse-engineering monograph on the Kasda KW58283 (Broadcom BCM6318) DSL gateway.

---

## License

MIT License — see [LICENSE](LICENSE). All vendor trademarks (`ZTE`, `Amlogic`, `PTCL`, `Samsung`, `SK Hynix`, `Realtek`) belong to their respective owners and are used solely for factual hardware identification.
