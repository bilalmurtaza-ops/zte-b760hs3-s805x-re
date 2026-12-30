# 04 — Safe eMMC Installation Guide (Armbian Bookworm Linux 6.12)

This guide provides the **reproducible, trap-free workflow** for booting Armbian `6.12.117-ophub` from USB on a **ZTE ZXV10 B760HS3** and installing it permanently to internal eMMC **without hitting the 213 MB zombie Android lockout**.

> [!CAUTION]
> **Read before running `armbian-install`:** Never reboot immediately after `armbian-install -a no`. Follow **Step 5 (Mandatory 213 MB Wipe)** before powering off!

---

## 1. Prerequisites

- Working **ADB access** to stock Android 7.1.2 (for first software-triggered `reboot recovery` entry)
- **FAT32 USB flash drive** (8 GB recommended) plugged into `X2` (USB Port 0)
- **Direct Ethernet cable** from `X4` to host PC running [`tools/stb_dhcp_server.py`](../tools/stb_dhcp_server.py) (optional if your LAN already provides DHCP)
- Armbian Amlogic `s905x`/`s805x` Bookworm `6.12.117-ophub` image flashed to the USB drive
- Host tools: Python 3.9+, and `dtc` (device-tree-compiler) either on host or inside the booted Armbian image

---

## 2. Step 1 — Patch the Bootloader & Compile 2-Stage Scripts

From your repository checkout, compile the non-overlapping 2-stage scripts and verify their 72-byte `IH_TYPE_SCRIPT` headers and memory safety:

```bash
# Compile Stage 1 (runs at 0x01080000 -> loads chain.scr at 0x02000000)
python tools/uboot_script_builder.py build boot/aml_autoscript.cmd /mnt/usb/aml_autoscript --name aml_autoscript

# Compile Stage 2 trampoline (runs at 0x02000000 -> loads u-boot.ext at 0x01000000)
python tools/uboot_script_builder.py build boot/chain.cmd /mnt/usb/chain.scr --name chain.scr

# Compile mainline boot.scr (1 GB-safe memory map)
python tools/uboot_script_builder.py build boot/boot.cmd /mnt/usb/boot.scr --name boot.scr

# Lint for 1 GB RAM ceiling & 0x01080000 overlap
python tools/uboot_script_builder.py lint boot/aml_autoscript.cmd --script-load-addr 0x01080000
python tools/uboot_script_builder.py lint boot/boot.cmd --script-load-addr 0x08000000

# Optional: inspect & patch u-boot.ext to prefer usb0 before mmc0..mmc2
python tools/uboot_ext_patcher.py inspect /mnt/usb/u-boot.ext
python tools/uboot_ext_patcher.py patch /mnt/usb/u-boot.ext --in-place
```

Copy [`boot/uEnv.example.txt`](../boot/uEnv.example.txt) to `/mnt/usb/uEnv.txt` and replace `<YOUR_ROOTFS_UUID>` with the UUID of the USB drive's ext4 partition.

Flush write buffers completely before unplugging the USB drive (`sync` on Linux, `FlushFileBuffers` / Safely Remove on Windows, or `sm unmount public:8,1` on Android).

---

## 3. Step 2 — Enter Recovery & Boot Armbian Over USB

1. Connect Ethernet (`X4`) to your host laptop and start the local DHCP server if needed:
   ```bash
   python tools/stb_dhcp_server.py --interface-ip 169.254.18.117 --client-ip 169.254.18.50
   ```
2. Trigger recovery from live ADB (`ZTEUpgrade.apk` runs as `uid=1000`):
   ```bash
   adb connect <STB_IP>:5555
   adb shell "am broadcast -a ACTION_UPGRADE_REBOOT_SYSTEM -p com.ztestb.upgrade --es rebootCmd 'reboot recovery'"
   ```
3. Stock U-Boot reads `boot-recovery\0` from `/dev/block/misc`, invokes `run update` → `recovery_from_udisk`, executes `aml_autoscript` → `chain.scr` → `u-boot.ext` → `boot.scr`, and boots Armbian Linux `6.12.117-ophub`.
4. SSH into the box once it leases an address.

---

## 4. Step 3 — Patch the eMMC Device Tree to 50 MHz DDR52

Inside the booted Armbian session (or offline on your host):

```bash
# Decompile, patch mmc@74000, and recompile
python3 tools/dtb_emmc_patcher.py patch-dtb \
    /boot/dtb/amlogic/meson-gxl-s805x-p241.dtb \
    /boot/dtb/amlogic/meson-gxl-s805x-p241.dtb
```

Reboot once back into USB Armbian and verify `/dev/mmcblk2` enumerates without `error -5`:

```bash
dmesg | grep -iE 'mmc2|h8g4a'
lsblk -f /dev/mmcblk2
```

Expected: `MMC H8G4a` (`7.28 GiB`) detected cleanly.

---

## 5. Step 4 — Install Armbian to Internal eMMC

Run Ophub's installer with the `p241` profile (`BLANK1="700"` protects BL2/BL30/U-Boot):

```bash
armbian-install -a no
```

Verify the resulting partitions:
- `/dev/mmcblk2p1` — ~512 MiB FAT32 (`BOOT_EMMC`) containing the patched DTB, `uEnv.txt`, `zImage`, `uInitrd`, and `boot.scr`
- `/dev/mmcblk2p2` — ~6.1–6.5 GiB ext4 (`ROOTFS_EMMC`) containing the Debian 12 rootfs and updated `/etc/fstab`

---

## 6. Step 5 — **MANDATORY** Pre-Reboot Zombie Android Wipe

> [!WARNING]
> **DO NOT SKIP THIS STEP.** Skipping it causes the exact lockout documented in [05-lockout-postmortem-and-s1-forensics.md](05-lockout-postmortem-and-s1-forensics.md).

Because `armbian-install -a no` leaves sectors `0`–`700 MB` untouched, the legacy Android `boot` partition remains intact at **213 MB (`0xd500000`)**. Erase its header and confirm standalone eMMC autoscript files exist before rebooting:

```bash
# 1. Zero the first 16 MB of Android's legacy 'boot' partition at 213 MB (0xd500000)
#    This guarantees Stock U-Boot 'imgread kernel boot' fails and falls through to 'run update'
dd if=/dev/zero of=/dev/mmcblk2 bs=1M seek=213 count=16 conv=fsync

# 2. Verify emmc_autoscript and u-boot.emmc exist on mmcblk2p1
mkdir -p /mnt/emmc_boot
mount /dev/mmcblk2p1 /mnt/emmc_boot
ls -la /mnt/emmc_boot/emmc_autoscript /mnt/emmc_boot/u-boot.emmc /mnt/emmc_boot/uEnv.txt
sync
umount /mnt/emmc_boot

# 3. (Recommended) Verify or update U-Boot env if fw_setenv is configured for p1 env
#    so cold boots execute emmc_autoscript directly without needing fallback paths.
```

> [!TIP]
> **Before unplugging power:** double-check `dd` targeted `/dev/mmcblk2` at **`seek=213`**, NOT `seek=0` (which would wipe the Amlogic bootloader)! Double-check with `lsblk` that `/dev/mmcblk2` is indeed the internal eMMC (`H8G4a`).
