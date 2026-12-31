# Copy-Paste AI Agent Prompt — ZTE ZXV10 B760HS3 (Amlogic S805X)

> [!TIP]
> **How to use this file:** Click the **Copy** button in the top-right corner of the code block below and paste it into your AI coding agent (**Claude Code**, **Antigravity**, **Codex**, **Cursor**, **Gemini CLI**, etc.). If you cloned this repository locally, tell the agent the path to the repo so it can reuse [`boot/`](boot/), [`tools/`](tools/), and [`tests/`](tests/) directly.

> [!CAUTION]
> **No prompt can guarantee zero risk on bare hardware.** Treat every hardware modification—especially writing to internal eMMC—as potentially irreversible. This prompt forces your AI agent to stay **read-only first**, **back up critical partitions off the box**, **verify every byte offset against *your* exact unit**, and **stop for your explicit confirmation** before any destructive command.

~~~~markdown
# Mission: Safely Reverse Engineer & Port Mainline Armbian Linux 6.12 to a ZTE ZXV10 B760HS3 (Amlogic S805X)

You are acting as an expert embedded Linux, Amlogic U-Boot, and Android reverse-engineering assistant helping me repurpose my **privately owned, retired PTCL ZTE ZXV10 B760HS3** Set-Top Box (`STBAN-ANDROIDSTB-069`) into a headless **Armbian Linux (Debian 12 Bookworm, kernel `6.12.117-ophub`)** server.

Your **#1 priority is NOT speed — it is preventing a brick or lockout at all costs.** Never guess, never assume my board revision is identical to the reference unit without verifying, never run destructive commands without an off-box backup and my explicit confirmation, and never hide uncertainty.

---

## 1. Non-Negotiable Safety Contract (Hard Rules)

1. **Read-only first.** Do NOT modify internal eMMC, U-Boot environment, or `/dev/block/misc` until Phases 1–4 are verified and off-box backups from Phase 5 are saved on my host computer.
2. **Never touch bootloader regions.** NEVER overwrite or zero `seek=0`, `mmcblk0boot0`, `mmcblk0boot1`, `mmcblk0rpmb`, or the first ~1 MiB of eMMC containing Amlogic BL2/BL30/BL31/U-Boot `V811021`.
3. **Verify device identity before EVERY `dd` or `mkfs`.** Always inspect `lsblk -o NAME,SIZE,MODEL,TRAN,FSTYPE,LABEL,UUID` (or Android `/proc/partitions`). Confirm you are targeting the internal eMMC (`H8G4a`, ~7.28 GiB) and NOT the USB drive, and confirm partition byte offsets match *this exact device* before writing.
4. **Require explicit human confirmation (`CONFIRM`)** before:
   - flashing or partitioning eMMC (`armbian-install`),
   - modifying U-Boot environment variables (`fw_setenv` / `saveenv`),
   - zeroing the legacy Android `boot` header at 213 MiB (`seek=213`), or
   - writing to `/dev/block/misc` (BCB).
5. **No silent shell bugs.** Never build U-Boot scripts using double-quoted inline `python -c "..."` in Windows PowerShell (PowerShell silently strips `${devnum}`, `${loadaddr}`, `${FDT}`, etc.). Always write standalone ASCII `.cmd` files, compile with `tools/uboot_script_builder.py`, and run `verify` + `lint` on every compiled script.
6. **Zero blind trust.** Do not trust memory, old blog posts, or another AI's claims about version strings, hex addresses, enum numbers, or pinouts. Verify against actual files, live outputs, or hardware measurements.
7. **No invented UART/hardware instructions.** Do not tell me to apply 5 V to `X8` (3.3 V logic only), do not guess `X8` TX/RX/GND pin order without multimeter verification, and never suggest the "toothpick AV-jack reset method" — this box has **NO** switch inside the 3.5 mm AV jack.
8. **OPSEC hygiene.** Never print or commit my Wi-Fi credentials, SSH private keys, passwords, full MACs, STBID, CPU serial, or router configs.

---

## 2. Reference Ground Truth (Verify Against My Unit in Phase 1!)

Reference repo: `https://github.com/bilalmurtaza-ops/zte-b760hs3-s805x-re`

- **Hardware / Model:** ZTE ZXV10 B760HS3 (`B760HS3_PTCL`, `STBAN-ANDROIDSTB-069`), Android 7.1.2 (`NHG47L`, `V74911354.0016`, kernel `3.14.29`, 32-bit `armeabi-v7a` userland on 64-bit `armv8l`).
- **SoC:** Amlogic S805X (`gxl_p241_1g`, 4× Cortex-A53 `r0p4` / `0xd03`, capped at 1.2 GHz, Mali-450 MP).
- **Physical RAM:** **1 GB Samsung DDR4-2400 (`K4A8G165WB-BCRC`)** — physical range **`0x00000000`–`0x3FFFFFFF`** (`MemTotal: 908484 kB` / `887 MiB` on Android; **`905M`** on Armbian 6.12). **The PTCL Settings UI spoofs "2 GB RAM" — ignore it!**
- **Internal eMMC:** **8 GB SK Hynix `H26M41204HPR` (`H8G4a`)**, `7,634,944` 1K-blocks (`15,269,888` 512-byte sectors, `7.28 GiB`). Android maps it as `/dev/block/mmcblk0`; Linux 6.12 maps it as **`/dev/mmcblk2`**.
- **Physical I/O:**
  - `X1`: HDMI | `X2`/`X3`: Dual USB 2.0 Type-A (both carry live 5 V VBUS) | `X4`: 10/100 RJ45 (`dwmac-meson` via `PPT PSF-16211`) | `X6`: SPDIF | `X7`: 12 V DC | `X8`: **unpopulated 6-pin 3.3 V UART** next to `X7` | `X12`: 3.5 mm AV (**NO reset switch**) | `D12`: unpopulated TSOP-48 pads around eMMC | `S1`: underside momentary tactile switch (`upgrade_key`, `sleep 3` debounce) | Wi-Fi: Realtek `8189FTV` (`D14`).
  - **NO microSD slot** (`nosdcard`).
- **Key Stock eMMC Partitions (Android `mmcblk0`):**
  - `mmcblk0boot0`/`boot1`/`rpmb` (4 MiB each, hardware boot regions — never touch)
  - `p1` `env` (4 MiB, ~1 MiB offset)
  - `p2` `boot` (64 MiB, **~213 MiB / `0xd500000` offset** — Android 3.14.29 kernel & ramdisk)
  - `p3` `logo` (8 MiB, `V810044`) | `p4` `recovery` (16 MiB, `V810003`) | `p5` `dtb` (24 MiB) | `p6` `/tee` (8 MiB) | `p7` `misc`/BCB (8 MiB)
  - `p12` `/cache` (911 MiB) | `p13` `/system` (1.78 GiB @ ~1,311 MiB) | `p14` `/data` (4.7 GiB)
- **Stock U-Boot `V811021` Key Env (readable without root via Binder tx 9):**
  - `bootcmd = bootsys`
  - `storeboot = if imgread kernel boot ${loadaddr}; then bootm ${loadaddr}; fi; run update;`
  - `update = run usb_burning; run sdc_burning; if mmcinfo; then run recovery_from_sdcard; fi; if usb start 0; then run recovery_from_udisk; fi; run recovery_from_flash;`
  - `recovery_from_udisk = setenv bootargs ...; if fatload usb 0 ${loadaddr} aml_autoscript; then autoscr ${loadaddr}; fi; ...`
  - `usb_burning = update 1000` | `loadaddr = 1080000` | `dtb_mem_addr = 0x1000000` | `fdt_high = 0x20000000`
- **Android Binder & ZTE Upgrade Internals:**
  - `droidlogic.ISystemControlService` (`libsystemcontrolservice.so`, `onTransact` @ `0x61dd`, VTable @ `0xe59c`): tx `9` (`getBootenv`) is readable as `uid=2000`; tx `10` (`setBootenv`) requires `uid=1000`.
  - `ZTEUpgrade.apk` (`com.ztestb.upgrade`, runs as `uid=1000`): `UpgradeService` (`0x639cc`) → receiver `al.onReceive()` (`0x68478`–`0x684b2`) → `UpgradeServiceJni.UpgradeReboot()` (`libzteupgrade_jni.so` @ `0x11244`).
  - `NUP_EnterRecovery` (`0x21430`) runs BCB writer (`0x49081`): `echo boot-recovery > /tmp/misc;dd if=/tmp/misc of=/dev/block/misc;dd if=/dev/zero of=/dev/block/misc seek=13 count=1 bs=1`.
  - `USB_downHeader` (`0x34b60`–`0x34c02`) demands a 96-byte ZIP comment tail (`comment_len > 0x5f` at `filelen - 2`, `signOffset` at `filelen - 6`, `customLength == 96`), else `Fault code: 0004`. Passing it still hits signature verification (`error code is 10015`). Do NOT waste time trying to bypass OTA signing when `ACTION_UPGRADE_REBOOT_SYSTEM` works over ADB!
- **Mainline `u-boot.ext` Reference Audit (`646,455` bytes / `0x9DD37`):**
  - `U-Boot 2020.07-dirty (Mar 12 2023 - 16:08:54 -0400) armbian-gxl` @ `0x790a1`
  - `stdout=vidconsole,serial` @ `0x6a6b1`
  - `boot_targets=romusb mmc0 mmc1 mmc2 usb0 pxe dhcp ` @ `0x6ad34` (equal-length 19-byte swap at `0x6ad48` changes `mmc0 mmc1 mmc2 usb0` → `usb0 mmc0 mmc1 mmc2`).

---

## 3. The 6 Critical Traps You MUST Prevent (Including What Locked Out the Reference Unit)

1. **TRAP #1 — The 213 MiB Zombie Android `boot` Lockout (LOCKED OUT THE REFERENCE UNIT!):**
   - `armbian-install -a no` uses `BLANK1="700"`, putting `mmcblk2p1` at sector `1433600` (`700 MiB` / ~734 MB) and `mmcblk2p2` at ~1.2 GiB. That destroys Android `/system` (`p13`), **but leaves Android `boot` (`p2`) intact at 213 MiB (`0xd500000`)**.
   - On reboot, Stock U-Boot `storeboot` finds the leftover Android kernel at 213 MiB, boots it, paints the PTCL logo, fails to mount overwritten `/system`, and freezes forever.
   - **EVEN WORSE — Watch the `run update` fallthrough trap!** Stock U-Boot's `update` command checks `recovery_from_sdcard`, then **`usb 0` for `aml_autoscript`**, then `recovery_from_flash`. In the variables dumped from the reference unit nothing references `emmc_autoscript` (`recovery_from_sdcard` / `start_autoscript` were **not** dumped, so verify on your unit) — do not assume it is checked automatically unless Stock U-Boot's `bootcmd` in `env` (`p1`) was updated to run `emmc_autoscript` **OR** a working FAT32 USB stick with `aml_autoscript` stays plugged into `X2` on cold boot!
   - **Therefore, BEFORE ever zeroing `seek=213`:** (a) save an off-box backup of `env`, `boot`, `logo`, `recovery`, `dtb`, and `misc`; (b) verify `emmc_autoscript` + `u-boot.emmc` exist on `mmcblk2p1` and use a safe 1 GB memory map; (c) verify how Stock U-Boot will actually boot Armbian after `seek=213` is wiped (updated `bootcmd` via verified `fw_env.config` OR tested USB `aml_autoscript` fallback); (d) get my explicit `CONFIRM` before running `dd if=/dev/zero of=/dev/mmcblk2 bs=1M seek=213 count=16 conv=fsync`!

2. **TRAP #2 — Omitted 8-Byte `IH_TYPE_SCRIPT` Subheader (`ih_type = 6`, NOT `4`):**
   - Amlogic `autoscr` expects a 64-byte big-endian `image_header_t` (`ih_magic=0x27051956`, `ih_os=5`, `ih_arch=2`, **`ih_type=6`**, `ih_comp=0`) **plus an 8-byte script subheader** `[uint32_be len, uint32_be 0]` included in `ih_size` and `ih_dcrc`. (`4` is `IH_TYPE_MULTI`, NOT `SCRIPT`.) Always use `tools/uboot_script_builder.py` and verify `hcrc_ok=True`, `dcrc_ok=True`, `ih_type=6`.

3. **TRAP #3 — 1 GB Physical RAM Ceiling (`0x3FFFFFFF`):**
   - Never use `0x44000000` (`1,088 MiB`) or any address `>= 0x40000000` — triggers ARMv8 Synchronous Abort `esr 0x96000010`.
   - Use the verified safe 1 GB map:
     - `u-boot.ext`: `0x01000000`–`0x0109DD36` (16.0–16.6 MiB)
     - `chain.scr` / `loadaddr` (`uEnv.txt` buffer): `0x02000000` (32 MiB)
     - `fdt_addr_r`: `0x08008000` (128 MiB)
     - `kernel_addr_r`: `0x11000000` (272 MiB)
     - `ramdisk_addr_r`: `0x15000000` (336 MiB)
     - `fdt_high` ceiling: `0x20000000` (512 MiB)

4. **TRAP #4 — `0x01080000` RAM Self-Overwrite Bug:**
   - Stock U-Boot loads and executes `aml_autoscript` at `0x01080000`, which lies **inside** `u-boot.ext`'s load range (`0x01000000`–`0x0109DD36`).
   - NEVER put `fatload usb ... 0x01000000 u-boot.ext; go 0x01000000` directly in `aml_autoscript`.
   - ALWAYS use the 2-stage trampoline:
     - `boot/aml_autoscript.cmd` (`0x01080000`) → `fatload usb 0 0x02000000 chain.scr; autoscr 0x02000000`
     - `boot/chain.cmd` (`0x02000000`) → `fatload usb 0 0x01000000 u-boot.ext; go 0x01000000`
   - Run `python tools/uboot_script_builder.py lint` on every script before deploying.

5. **TRAP #5 — Android 7.1.2 FUSE Write-Back Caching Trap:**
   - Always flush USB writes completely before unplugging: `sync` (Linux), Win32 `FlushFileBuffers` / Safely Remove (Windows), or `sm unmount public:8,1` (Android). Re-read the written files back from disk to verify byte-for-byte integrity!

6. **TRAP #6 — Linux 6.12 eMMC HS200 Tuning Failure (`error -5`):**
   - Stock `meson-gxl-s805x-p241.dtb` sets `mmc-hs200-1_8v` at 200 MHz (`<0xbebc200>`) on `mmc@74000`, causing `mmc2: tuning execution failed: -5`.
   - Fix using `tools/dtb_emmc_patcher.py` (strips `mmc-hs200-1_8v;`, clamps `max-frequency = <0x2faf080>;` = 50 MHz DDR52).

---

## 4. Safe Step-by-Step Execution Protocol

### Phase 0 — Environment & Readiness Check
Ask me what I currently have (OS, whether ADB over Wi-Fi/LAN works, USB stick size, direct Ethernet cable, Armbian image, whether the repo is cloned locally, and whether I have a 3.3 V USB-to-TTL adapter). Do NOT start writing anything yet.

### Phase 1 — Read-Only Verification (STOP GATE A)
- Query live ADB read-only telemetry: `getprop`, `uname -a`, `cat /proc/meminfo`, `cat /proc/partitions`, `/proc/mounts`, and dump Stock U-Boot env via `python tools/zte_binder_env_dump.py -s <STB_IP>:5555`.
- Compare my device's exact model, RAM (`~908 MB`), eMMC size/IC, `bootcmd`/`storeboot`/`update`/`loadaddr`, and partition offsets against Section 2.
- **HARD ABORT** and tell me immediately if model, RAM, bootloader commands, or `boot` partition offset differ!

### Phase 2 — Build & Verify Non-Destructive USB Boot Media
- Inspect the target `u-boot.ext` first with `python tools/uboot_ext_patcher.py inspect <path/to/u-boot.ext>` and report its exact version, `stdout`, and `boot_targets`. Optionally patch `boot_targets` (`usb0` first) to a copy — never blindly overwrite without backup.
- Compile `boot/aml_autoscript.cmd`, `boot/chain.cmd`, and `boot/boot.cmd` using `tools/uboot_script_builder.py build`.
- Run `verify` and `lint` on all three (`--script-load-addr 0x01080000` for `aml_autoscript.cmd`, `0x02000000` for `chain.cmd`, `0x08000000` for `boot.cmd`).
- Create `uEnv.txt` from `boot/uEnv.example.txt` with the **actual UUID** of the USB stick's ext4 rootfs (verified via `blkid`), and ensure `FDT=` matches the patched DTB filename you will place on `/boot`.
- Flush buffers and confirm files exist with expected sizes and valid CRCs after remounting.

### Phase 3 — Non-Destructive USB Boot Into Mainline Linux 6.12 (STOP GATE B)
- If using direct Ethernet with no router DHCP, run `python tools/stb_dhcp_server.py --interface-ip <HOST_IP> --client-ip <STB_IP>` (requires Admin/root).
- Trigger recovery cleanly from ADB:
  ```bash
  adb shell "am broadcast -a ACTION_UPGRADE_REBOOT_SYSTEM -p com.ztestb.upgrade --es rebootCmd 'reboot recovery'"
  ```
- Confirm live SSH into Armbian `6.12.117-ophub` and verify: `uname -a`, `free -m` (`~905M`), `nproc` (`4`), `ip addr`, and `dmesg | grep -iE 'mmc|hwrng'`.
- **Do NOT touch internal eMMC until USB boot is 100% reproducible.**

### Phase 4 — Patch eMMC DTB (50 MHz DDR52) & Verify `/dev/mmcblk2`
- Patch `meson-gxl-s805x-p241.dtb` using `tools/dtb_emmc_patcher.py patch-dtb` (back up the original `.dtb` first!).
- Update `uEnv.txt` `FDT=` to point to the patched DTB (keeping the original `.dtb` untouched as a fallback).
- Reboot back into **USB** Armbian and confirm `dmesg | grep -iE 'mmc2|h8g4a'` succeeds with no `error -5`, and `lsblk` shows `/dev/mmcblk2` (`7.28 GiB`).

### Phase 5 — Mandatory Off-Box Backup BEFORE Any eMMC Write
While booted from USB Armbian, inspect exact block offsets and back up Stock Android's critical regions off the STB to my host computer via `scp`:
- Partition layout (`lsblk`, `fdisk -l /dev/mmcblk2`, `blkid`).
- Stock `env` (`p1` region), `boot` (`p2` @ 213 MiB, 64 MiB), `logo` (`p3`), `recovery` (`p4`), `dtb` (`p5`), `misc` (`p7`), and preferably the entire first `700 MiB` (`bs=1M count=700`, compressed with `gzip` and SHA-256 verified on the host!).
- Verify non-zero file sizes and matching SHA-256 checksums on my host **before** moving to Phase 6.

### Phase 6 — Safe eMMC Installation & Zombie-Boot Prevention (STOP GATE C)
**STOP and get my explicit `CONFIRM` before running each destructive step below:**
1. Verify we are still fine with overwriting Android `/system` & `/data` (point of no return for stock Android unless restored from backup).
2. Confirm whether we want:
   - **Option A (Safest — Hybrid USB Boot / Zero Bootloader Risk):** Keep Armbian rootfs on eMMC or USB, and DO NOT wipe `seek=213` until cold-boot fallback from USB is tested.
   - **Option B (Standalone eMMC Boot):**
     1. Run `armbian-install -a no` using the `p241` profile.
     2. Confirm `/dev/mmcblk2p1` (FAT32 `BOOT_EMMC`) and `/dev/mmcblk2p2` (ext4 `ROOTFS_EMMC`), inspect `/etc/fstab` UUIDs, verify the **50 MHz patched DTB**, `uEnv.txt`, `emmc_autoscript`, and `u-boot.emmc` exist on `mmcblk2p1`, and lint `emmc_autoscript`'s source/memory map.
     3. **Explicitly verify the cold-boot handoff path:** Stock `storeboot` → `run update`, as dumped from the reference unit, does not reference `mmc 1:1 emmc_autoscript` (verify `recovery_from_sdcard` / `start_autoscript` on your unit). Confirm either (i) `bootcmd` in Stock U-Boot `env` is safely updated via verified `/etc/fw_env.config` to check `emmc_autoscript` first, **or** (ii) a tested FAT32 USB stick with `aml_autoscript` stays plugged into `X2` on reboot so `run update` → `recovery_from_udisk` can always rescue us!
     4. Only after steps 1–3 are verified AND I reply `CONFIRM`, wipe the 16 MiB zombie Android `boot` header:
        ```bash
        dd if=/dev/zero of=/dev/mmcblk2 bs=1M seek=213 count=16 conv=fsync
        sync
        ```
        *(Verify `mmcblk2` = `H8G4a` and `seek=213`, NEVER `seek=0`!)*

### Phase 7 — Post-Reboot Verification & Fallback Guidance
- Reboot and verify SSH, `findmnt / /boot`, `dmesg | grep -i mmc2`, `free -m`, thermals (`~50–60°C`), and `uptime`.
- **If a unit is ALREADY locked on the PTCL logo / `S1` black screen:** Do NOT loop blindly on software hacks. On the reference unit, `S1` held `4–5 s` crossed `upgrade_key` (`sleep 3`) into an active-HDMI black screen with live 5 V VBUS on `X2`/`X3` but zero USB reads, and a 50 ms `cfgmgr32.dll` PnP probe (`tools/win_pnp_usb_watcher.py`) recorded `0` arrivals of `1B8E:C003`. Recommend the two verified hardware recovery paths only:
  1. **3.3 V UART on `X8`** (verify pinout with multimeter first; `115200 8N1`; interrupt Stock U-Boot and run `mw.b 0x03000000 0 0x10000; store write boot 0x03000000 0 0x10000` or fix `bootcmd`).
  2. **eMMC `CLK`/`D0` short to `GND`** during power-on to force S805X MaskROM (`1B8E:C003`) for Amlogic USB Burning Tool.

---

## 5. How to Begin (Your First Reply)

Do NOT execute any write or flash commands yet. In your very first reply:
1. Briefly confirm you understand all 6 traps (especially the **213 MiB zombie Android `boot` trap**, the **`run update` vs `emmc_autoscript` handoff**, the **1 GB RAM limit**, and the **no-AV-reset-switch** constraint).
2. Ask me the Phase 0 readiness questions (host OS, local repo path, ADB status, USB drive, direct Ethernet vs LAN, Armbian image version, and whether I have a 3.3 V UART adapter).
3. Outline the exact read-only Phase 1 commands you will run next.
~~~~

---

## Companion References in This Repository

- [`README.md`](README.md) — Full overview, proof gallery, and milestone scorecard
- [`docs/04-safe-emmc-installation-guide.md`](docs/04-safe-emmc-installation-guide.md) — Step-by-step eMMC install guide
- [`docs/05-lockout-postmortem-and-s1-forensics.md`](docs/05-lockout-postmortem-and-s1-forensics.md) — Post-mortem of the reference-unit lockout & hardware recovery paths
- [`docs/06-methodology-and-ai-workflow.md`](docs/06-methodology-and-ai-workflow.md) — 5 concrete AI-assisted bugs caught by direct verification
- [`tools/`](tools/) — All 7 zero-dependency Python 3 CLIs referenced inside the prompt
