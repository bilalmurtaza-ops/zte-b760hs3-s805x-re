# 03 — U-Boot Internals, Bootloader Traps & Mainline Linux 6.12 Bring-Up

This monograph documents the live Stock U-Boot `V811021` environment, the **four bootloader hurdles** overcome to boot **Armbian Bookworm Linux `6.12.117-ophub`**, the binary audit of mainline `u-boot.ext`, and the Device Tree patch that fixed Linux 6.12 eMMC initialization.

---

## 1. Live Stock U-Boot `V811021` Environment

Extracted via `ISystemControlService` Binder transaction `9` (full sanitized dump in [07-telemetry-sanitized.md](07-telemetry-sanitized.md)):

```text
bootcmd              = bootsys
storeboot            = if imgread kernel boot ${loadaddr}; then bootm ${loadaddr}; fi; run update;
update               = run usb_burning; run sdc_burning; if mmcinfo; then run recovery_from_sdcard; fi; if usb start 0; then run recovery_from_udisk; fi; run recovery_from_flash;
recovery_from_udisk  = setenv bootargs ${bootargs} aml_dt=${aml_dt} recovery_part={recovery_part} recovery_offset={recovery_offset}; if fatload usb 0 ${loadaddr} aml_autoscript; then autoscr ${loadaddr}; fi; if fatload usb 0 ${loadaddr} recovery.img; then if fatload usb 0 ${dtb_mem_addr} dtb.img; then echo udisk dtb.img loaded; fi; wipeisb; bootm ${loadaddr}; fi;
usb_burning          = update 1000
loadaddr             = 1080000
dtb_mem_addr         = 0x1000000
fdt_high             = 0x20000000
```

---

## 2. The Four Bootloader Hurdles Solved

### Hurdle 1 — The 72-Byte `IH_TYPE_SCRIPT` Header (`ih_type = 6`)

Amlogic's legacy `autoscr` parser requires a standard 64-byte big-endian `image_header_t` (`ih_magic = 0x27051956`, `ih_os = 5`, `ih_arch = 2`, **`ih_type = 6`**, `ih_comp = 0`) **plus an 8-byte script subheader** `[uint32_be script_length, uint32_be 0]` immediately preceding the ASCII script bytes. Both `ih_size` and `ih_dcrc` cover the subheader + script body.

Omitting those 8 bytes causes Stock U-Boot to silently reject or truncate the script. [`tools/uboot_script_builder.py`](../tools/uboot_script_builder.py) enforces this exact 72-byte structure and dual CRC32 validation.

### Hurdle 2 — The 1 GB Physical RAM Ceiling (`0x3FFFFFFF`)

Ophub's generic Amlogic templates target 2 GB+ boards with `loadaddr = 0x44000000` (1,088 MiB). Because the B760HS3 has **1 GB DDR4** (`0x00000000`–`0x3FFFFFFF`), touching `>= 0x40000000` triggers an immediate **ARMv8 Synchronous Abort** (`esr 0x96000010`).

#### Verified Safe 1 GB Memory Map

| Region | Address | Size / Range | Purpose |
| :--- | :--- | :--- | :--- |
| `u-boot.ext` | `0x01000000` | `646,455 B` (`0x01000000`–`0x0109DD36`) | Mainline U-Boot 2020.07 payload |
| Stock `loadaddr` | `0x01080000` | Overlaps `u-boot.ext`! | Where Stock U-Boot loads `aml_autoscript` |
| `chain.scr` / `loadaddr` | `0x02000000` | 32 MB mark | Stage-2 trampoline & `uEnv.txt` import buffer |
| `fdt_addr_r` | `0x08008000` | 128 MB mark | Device Tree Blob (`meson-gxl-s805x-p241.dtb`) |
| `kernel_addr_r` | `0x11000000` | 272 MB mark | Mainline Linux `zImage` / `Image` |
| `ramdisk_addr_r` | `0x15000000` | 336 MB mark | Initial ramdisk `uInitrd` |
| `fdt_high` ceiling | `0x20000000` | 512 MB mark | Upper cap preventing FDT relocation above 512 MB |

### Hurdle 3 — The `0x01080000` RAM Self-Overwrite Bug (2-Stage Trampoline)

Because `u-boot.ext` loads at `0x01000000` with length `646,455` bytes (`0x9DD37`), it spans **`0x01000000` through `0x0109DD36`**. Stock U-Boot executes `aml_autoscript` right inside that range at **`0x01080000`**.

If `aml_autoscript` runs `fatload usb 0 0x01000000 u-boot.ext; go 0x01000000`, the `fatload` overwrites the running script before `go 0x01000000` is parsed!

**Verified Fix — 2-Stage Trampoline:**
1. [`boot/aml_autoscript.cmd`](../boot/aml_autoscript.cmd) executes at `0x01080000`, loads `chain.scr` to **`0x02000000`**, and calls `autoscr 0x02000000`.
2. [`boot/chain.cmd`](../boot/chain.cmd) executes safely at `0x02000000` (far above `0x0109DD36`), loads `u-boot.ext` to `0x01000000`, and executes `go 0x01000000`.

### Hurdle 4 — Android 7.1.2 FUSE Write-Back Trap

Writing boot scripts to a USB drive mounted through Android's FUSE storage daemon left stale/zero-byte sectors if unplugged too quickly. Explicitly running `sm unmount public:8,1` (on Android) or calling Win32 `FlushFileBuffers` (on Windows) resolved silent corruption.

---

## 3. Binary Audit of Mainline `u-boot.ext`

Direct inspection of the 646,455-byte `u-boot.ext` (`u-boot-s905x-s912.bin` derivative, verified with [`tools/uboot_ext_patcher.py`](../tools/uboot_ext_patcher.py)) confirms:

| Field | File Offset | Observed ASCII String |
| :--- | :--- | :--- |
| Version | `0x790a1` (`495777`) | `U-Boot 2020.07-dirty (Mar 12 2023 - 16:08:54 -0400) armbian-gxl` |
| Console | `0x6a6b1` (`435889`) | `stdout=vidconsole,serial` |
| Boot order | `0x6ad34` (`437556`) | `boot_targets=romusb mmc0 mmc1 mmc2 usb0 pxe dhcp ` |

To prioritize USB booting without recompiling U-Boot, an equal-length 19-byte swap at offset **`0x6ad48` (`437576`)** replaces `mmc0 mmc1 mmc2 usb0` with **`usb0 mmc0 mmc1 mmc2`**.

---

## 4. Mainline Linux 6.12 eMMC Fix (HS200 → 50 MHz DDR52)

When Armbian Bookworm `6.12.117-ophub` first booted from USB, the SK Hynix `H8G4a` eMMC failed to initialize:

```text
mmc2: tuning execution failed: -5
mmc2: error -5 whilst initialising MMC card
```

**Root Cause:** Stock `meson-gxl-s805x-p241.dtb` requests `mmc-hs200-1_8v` at **200 MHz** (`<0xbebc200>`) on the `mmc@74000` controller. On this ZTE board revision's signal integrity / SK Hynix eMMC pairing, HS200 phase tuning fails under mainline `meson-gx-mmc`.

**Verified Fix:** Remove `mmc-hs200-1_8v;` and clamp `max-frequency` to **`<0x2faf080>` (50 MHz DDR52)** inside `mmc@74000`:

```diff
--- a/meson-gxl-s805x-p241.dts
+++ b/meson-gxl-s805x-p241.dts
@@ -1,6 +1,5 @@
 mmc@74000 {
-    max-frequency = <0xbebc200>;
-    mmc-hs200-1_8v;
+    max-frequency = <0x2faf080>;
     mmc-ddr-1_8v;
 };
```

See the patch file [`boot/dts/meson-gxl-s805x-p241-emmc-50mhz.patch`](../boot/dts/meson-gxl-s805x-p241-emmc-50mhz.patch) and automated tool [`tools/dtb_emmc_patcher.py`](../tools/dtb_emmc_patcher.py). Immediately after rebooting with the patched DTB, `/dev/mmcblk2` (`MMC H8G4a`, `7.28 GiB`) came online cleanly and `armbian-install -a no` succeeded.

### Live Mainline Linux 6.12 SSH Verification

Once booted into Armbian OS `v26.11.0` (`6.12.117-ophub`, Debian 12 Bookworm) over the isolated direct-Ethernet link (`192.168.137.93`), SSH access confirmed all 4 Cortex-A53 cores online, **`148M/905M` idle RAM** (`53°C` under the passive heatsink), hardware RNG (`/dev/hwrng`), `NetworkManager`, `chronyd`, `vnstatd`, `watchdog`, and `sshd` running normally:

| SSH Login Banner | Live `htop` Snapshot |
| :---: | :---: |
| ![Armbian OS v26.11.0 SSH banner](../assets/screen-armbian-ssh-banner.png) | ![htop on Armbian Linux 6.12](../assets/screen-armbian-htop.png) |
