# 04 — Safe eMMC Installation Guide (Armbian Bookworm Linux 6.12)

This guide provides the **reproducible, trap-free workflow** for booting Armbian `6.12.117-ophub` from USB on a **ZTE ZXV10 B760HS3** and installing it permanently to internal eMMC **without hitting the 213 MB zombie Android lockout**.

> [!CAUTION]
> **Read before running `armbian-install`:** Never reboot immediately after `armbian-install -a no`. Follow **Step 5 (Off-Box Backup & Safe 213 MiB Wipe)** below — and **verify how Stock U-Boot will reach `emmc_autoscript` before wiping `seek=213`!** For an AI-assisted copy-paste workflow with mandatory safety gates, see [`AGENT_PROMPT.md`](../AGENT_PROMPT.md).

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
   # Windows (Admin PowerShell/CMD):
   python tools/stb_dhcp_server.py --interface-ip 169.254.18.117 --client-ip 169.254.18.50

   # Linux (multi-homed host with Wi-Fi + Ethernet — always pass --iface <eth_dev>!):
   sudo python3 tools/stb_dhcp_server.py --iface eth0 --interface-ip 169.254.18.117 --client-ip 169.254.18.50
   ```
   *(Omitting `--iface` on a Linux laptop connected to Wi-Fi can cause `255.255.255.255` DHCP replies to route out your Wi-Fi default gateway instead of the STB Ethernet link.)*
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

## 6. Step 5 — Off-Box Backup & Safe Pre-Reboot Zombie Android Wipe

> [!WARNING]
> **DO NOT SKIP THE BACKUP OR HANDOFF CHECK.** Skipping the 213 MiB wipe causes the exact lockout documented in [05-lockout-postmortem-and-s1-forensics.md](05-lockout-postmortem-and-s1-forensics.md). Conversely, wiping `seek=213` *without* a verified boot handoff can drop Stock U-Boot `run update` straight into `recovery_from_flash`!

Because `armbian-install -a no` leaves sectors `0`–`700 MiB` untouched, the legacy Android `boot` partition remains intact at **213 MiB (`0xd500000`)**. Before erasing it:

```bash
# 0. Save an off-box backup of the preserved 0..700 MiB Android/bootloader region FIRST
#    (copy emmc_0_700m.img.gz + sha256sum to your host PC over scp!)
dd if=/dev/mmcblk2 bs=1M count=700 status=progress | gzip -1 > /tmp/emmc_0_700m.img.gz
sha256sum /tmp/emmc_0_700m.img.gz

# 1. Verify emmc_autoscript and u-boot.emmc exist on mmcblk2p1
mkdir -p /mnt/emmc_boot
mount /dev/mmcblk2p1 /mnt/emmc_boot
ls -la /mnt/emmc_boot/emmc_autoscript /mnt/emmc_boot/u-boot.emmc /mnt/emmc_boot/uEnv.txt
sync
umount /mnt/emmc_boot

# 2. IMPORTANT: Stock U-Boot's default `run update` checks `recovery_from_udisk` (usb 0 aml_autoscript),
#    and, in the variables we dumped, nothing references `emmc_autoscript` (verify `recovery_from_sdcard` / `start_autoscript` on your unit). Before zeroing seek=213, ensure EITHER:
#      (a) `bootcmd` in Stock U-Boot env is updated via a verified `/etc/fw_env.config` to run `emmc_autoscript`, OR
#      (b) Your tested FAT32 USB stick with `aml_autoscript` remains connected in Port X2 as cold-boot rescue.

# 3. ONLY after steps 0-2 are verified, zero the first 16 MiB of Android's legacy 'boot' partition at 213 MiB
dd if=/dev/zero of=/dev/mmcblk2 bs=1M seek=213 count=16 conv=fsync
sync
```

> [!TIP]
> **Before unplugging power:** double-check `lsblk` confirms `/dev/mmcblk2` is the internal eMMC (`H8G4a`), and confirm `dd` used **`seek=213`**, **NEVER `seek=0`** (which would destroy the Amlogic bootloader)!
