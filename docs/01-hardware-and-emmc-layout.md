# 01 — Hardware Teardown, Silicon BOM & eMMC Partition Layout

This monograph documents the physical PCB inspection, integrated circuit (IC) markings, RAM spoof verification, external connector map, and complete eMMC partition layout of the **PTCL ZTE ZXV10 B760HS3** (`STBAN-ANDROIDSTB-069`).

---

## 1. Complete Silicon Bill of Materials (BOM)

| Subsystem | Component / Marking | Specification | PCB Ref / Notes |
| :--- | :--- | :--- | :--- |
| **SoC** | **Amlogic S805X** (`gxl_p241_1g`) | Quad-Core ARM Cortex-A53 `r0p4` (`0xd03`), capped at **1.2 GHz**; Mali-450 MP GPU; `aes`, `pmull`, `sha1`, `sha2`, `crc32` | Under silver heatsink (center of front PCB) |
| **System RAM** | **Samsung `K4A8G165WB-BCRC`** | **8 Gb = 1 GB DDR4-2400** (PC4-19200), single 16-bit package; physical range `0x00000000`–`0x3FFFFFFF` | `D8` (immediately left of heatsink) |
| **eMMC Flash** | **SK Hynix `H26M41204HPR`** (`H8G4a`) | **8 GB eMMC 5.1**, `7,634,944` 1K-blocks (`7,818,182,656` bytes / `7.28 GiB` usable) | `D6`, nested inside unpopulated TSOP-48 pads `D12` |
| **Wi-Fi** | **Realtek `8189FTV`** | 2.4 GHz 802.11 b/g/n SDIO wireless transceiver | `D14` (rear PCB, soldered coaxial wire antenna) |
| **Ethernet Magnetics** | **PPT `PSF-16211`** (`19350`) | 10/100BASE-T isolation transformer module | `T1`, directly behind `X4` RJ45 jack |
| **PCB Revision** | `FCF-4 94V-0 E232205` / `71150 STBAN` | Dual-layer/multi-layer green soldermask, `170800` stencil marking | Front & rear silkscreen |

![Macro of SK Hynix eMMC and Samsung DDR4](../assets/pcb-emmc-ram-macro.jpg)

---

## 2. Proof of PTCL's "2 GB RAM" UI Spoof

The stock PTCL Settings interface advertises **2 GB RAM**, but three independent measurements prove the hardware physically has **1 GB**:

1. **Physical IC Marking:** Single `SEC 931 K4A8G165WB-BCRC` package = 8 gigabits = **1,024 MB** DDR4.
2. **Board Platform Identifier:** `ro.board.platform` / Android board string resolves to **`gxl_p241_1g`** (explicitly the 1 GB reference SKU).
3. **Kernel Memory Accounting:** `cat /proc/meminfo` reports **`MemTotal: 908484 kB`** (`887 MiB` after reserving GPU/VPU/OP-TEE carveouts), independently confirmed in **Device Info HW**:

![Device Info HW showing 887 MiB RAM](../assets/screen-ram-proof.jpg)

> [!IMPORTANT]
> **Porting Consequence:** Any bootloader script that assumes a 2 GB memory map (such as Ophub's default `loadaddr=0x44000000` at 1,088 MiB) immediately triggers an **ARMv8 Synchronous Abort** because physical DRAM ends at `0x3FFFFFFF` (1,024 MiB). See [03-uboot-internals-and-linux-bringup.md](03-uboot-internals-and-linux-bringup.md).

---

## 3. Connector, Header & Test-Point Map

| Ref | Side | Interface / Function | Verified Observations |
| :--- | :--- | :--- | :--- |
| **`X1`** | Front (bottom edge) | HDMI Output | Active digital output (`1080p` / `720p`) |
| **`X2`** | Front (right edge, top) | USB 2.0 Type-A (`Port 0`) | **Live 5 V VBUS confirmed** via HDD enclosure power LED |
| **`X3`** | Front (right edge, bottom) | USB 2.0 Type-A (`Port 1`) | **Live 5 V VBUS confirmed** via HDD enclosure power LED |
| **`X4`** | Front (bottom edge) | 10/100 RJ45 Ethernet | Driven by `dwmac-meson` MAC via `PPT PSF-16211` |
| **`X6`** | Front (bottom edge) | Optical SPDIF Out | Digital audio output |
| **`X7`** | Front (bottom edge) | 12 V DC Barrel Jack | Primary power input |
| **`X8`** | Front (near `X7`) | **6-Pin Header (presumed UART)** | **Unpopulated** 2×3 through-hole pads labeled `1` and `2` (verify GND/TX/RX/VCC with a multimeter before soldering) |
| **`X12`** | Front (bottom edge) | 3.5 mm Analog AV Jack | **NO internal reset switch** — toothpick recovery does NOT exist |
| **`D12`** | Front (around eMMC) | Unpopulated TSOP-48 Pads | Dual-footprint design for raw NAND SKU (unpopulated on eMMC boards) |
| **`S1`** | Rear (top-left corner) | Momentary Tactile Switch | Behaves like an Amlogic `upgrade_key` (inferred from hold-time behaviour) (cold-boot hold behavior analyzed in [05-lockout-postmortem-and-s1-forensics.md](05-lockout-postmortem-and-s1-forensics.md)) |
| **`VT1`/`VT2`** | Rear (top edge) | Front LED & IR Drive | Associated with front-panel status LED (green) and IR receiver |
| — | — | microSD Card Slot | **Absent** (`nosdcard` board configuration) |

| Unpopulated UART Header `X8` | Underside Recovery Switch `S1` |
| :---: | :---: |
| ![Macro of X8 UART header](../assets/pcb-uart-x8-macro.jpg) | ![Macro of S1 tactile switch](../assets/pcb-s1-switch-macro.jpg) |

---

## 4. Internal eMMC Partition Layout (Stock Android 7.1.2)

Extracted live from `/proc/partitions` and `/proc/mounts` on Stock Android (`mmcblk0`; mainline Linux 6.12 enumerates the same eMMC as `/dev/mmcblk2` due to MMC controller probe order):

| Device Node | Major:Minor | Size (KB) | Approx. Offset | Mount / FS | Purpose & Boot Notes |
| :--- | :--- | ---: | :--- | :--- | :--- |
| `mmcblk0boot0` | `179:32` | 4,096 | Hardware region | Raw | Amlogic BL2 / BL30 boot stage |
| `mmcblk0boot1` | `179:64` | 4,096 | Hardware region | Raw | Amlogic BL31 / U-Boot backup stage |
| `mmcblk0rpmb` | `179:96` | 4,096 | Hardware region | RPMB | Replay Protected Memory Block (secure keys) |
| `mmcblk0p1` | `179:1` | 4,096 | ~1 MB | Raw (`env`) | Stock U-Boot environment variables |
| `mmcblk0p2` | `179:2` | 65,536 | **~213 MB (`0xd500000`)** | Raw (`boot`) | **Android 3.14.29 kernel & ramdisk** — source of the post-flash zombie boot trap |
| `mmcblk0p3` | `179:3` | 8,192 | ~279 MB | Raw (`logo`) | Boot splash image (`V810044`, "PTCL Smart TV") |
| `mmcblk0p4` | `179:4` | 16,384 | ~287 MB | Raw (`recovery`) | Recovery kernel & ramdisk (`V810003`) |
| `mmcblk0p5` | `179:5` | 24,576 | ~303 MB | Raw (`dtb`) | Stock Amlogic Device Tree Blob |
| `mmcblk0p6` | `179:6` | 8,192 | ~327 MB | `/tee` (`ext4`) | ARM TrustZone OP-TEE secure OS |
| `mmcblk0p7` | `179:7` | 8,192 | ~335 MB | Raw (`misc`/`crypt`) | Bootloader Control Block (BCB: `boot-recovery\0`) |
| `mmcblk0p8` | `179:8` | 32,768 | ~343 MB | Raw | Reserved parameter storage |
| `mmcblk0p9` | `179:9` | 4,096 | ~376 MB | Raw | Factory calibration / serial storage |
| `mmcblk0p10` | `179:10` | 4,096 | ~380 MB | Raw | Metadata |
| `mmcblk0p11` | `179:11` | 16,384 | ~384 MB | Raw (`drm`) | Conditional Access / DRM key storage |
| `mmcblk0p12` | `179:12` | 911,360 | ~400 MB | `/cache` (`ext4`) | Android cache & OTA staging |
| `mmcblk0p13` | `179:13` | 1,781,760 | ~1,311 MB | `/system` (`ext4`) | Android 7.1.2 system image (overwritten by `armbian-install`) |
| `mmcblk0p14` | `179:14` | 4,704,256 | ~3,093 MB | `/data` (`ext4`) | User data & installed APKs |
| `zram0` | `253:0` | 512,000 | RAM | Swap | Compressed RAM swap (500 MB) |

> [!TIP]
> Notice why `armbian-install -a no` (`BLANK1="700"`) collided with Stock U-Boot: Armbian places `mmcblk2p1` starting at **734 MB** (`sector 1433600`) and `mmcblk2p2` starting around **1.2 GB**, which destroys Android `/system` (`p13`) while leaving **`mmcblk0p2` (`boot` @ 213 MB)**, **`p3` (`logo` @ 279 MB)**, and **`p4` (`recovery` @ 287 MB)** completely untouched!
