# 07 — Sanitized Telemetry Reference

All snippets below are curated directly from live STB captures with **all personal credentials, full MAC suffixes, STBID, CPU serial, local paths, and operator server last octets redacted**.

---

## 1. Android System Identity (`getprop` & About Screen)

```text
ro.product.manufacturer      = ZTE Corporation
ro.product.brand             = ZTE
ro.product.model             = B760HS3
ro.product.device            = B760HS3_PTCL
ro.board.platform            = gxl_p241_1g
ro.build.version.release     = 7.1.2
ro.build.version.sdk         = 25
ro.build.id                  = NHG47L
ro.build.fingerprint         = ZTE/B760HS3_PTCL/B760HS3_PTCL:7.1.2/NHG47L/V74911354.0016:user/release-keys
ro.build.version.security_patch = 2018-07-01
ro.opengles.version          = 131072 (OpenGL ES 2.0)
hardware.version             = STBAN-ANDROIDSTB-069
uboot.version                = V811021
recovery.version             = V810003 (2019-07-03)
logo.version                 = V810044 (2018-09-11)
config.version               = V20190508
middleware.version           = V19900215.0556 (code: 2150556)
selinux.mode                 = Enforcing
ethernet.mac                 = AC:00:D0:XX:XX:XX (ZTE OUI)
wifi.mac                     = AC:00:D0:XX:XX:XX (ZTE OUI)
```

---

## 2. Kernel & CPU Summary (`uname -a` / `/proc/cpuinfo` / `/proc/meminfo`)

```text
Kernel  : Linux 3.14.29 #1 SMP PREEMPT Tue Mar 3 10:09:30 CST 2020 armv8l
Compiler: Linaro GCC 4.9-2014.09 (crosstool-NG linaro-1.13.1-4.9-2014.09)
CPU     : 4x ARM Cortex-A53 (r0p4, part 0xd03), 100 - 1200 MHz, governor=interactive
ABI     : armeabi-v7a (32-bit userland on 64-bit armv8l hardware)
Features: fp asimd evtstrm aes pmull sha1 sha2 crc32 wp half thumb fastmult vfp edsp neon vfpv3 tlsi vfpv4 idiva idivt
MemTotal: 908484 kB (~887 MiB visible to kernel; 1 GB physical K4A8G165WB-BCRC)
Swap    : zram0 512000 kB (500 MB)
```

---

## 3. Stock U-Boot `V811021` Environment (Binder tx `9`)

```text
bootcmd              = bootsys
storeboot            = if imgread kernel boot ${loadaddr}; then bootm ${loadaddr}; fi; run update;
update               = run usb_burning; run sdc_burning; if mmcinfo; then run recovery_from_sdcard; fi; if usb start 0; then run recovery_from_udisk; fi; run recovery_from_flash;
recovery_from_udisk  = setenv bootargs ${bootargs} aml_dt=${aml_dt} recovery_part={recovery_part} recovery_offset={recovery_offset}; if fatload usb 0 ${loadaddr} aml_autoscript; then autoscr ${loadaddr}; fi; if fatload usb 0 ${loadaddr} recovery.img; then if fatload usb 0 ${dtb_mem_addr} dtb.img; then echo udisk dtb.img loaded; fi; wipeisb; bootm ${loadaddr}; fi;
start_usb_autoscript = for usbdev in 0 1 2 3; do if fatload usb ${usbdev} 1020000 s905_autoscript; then autoscr 1020000; fi; done
usb_burning          = update 1000
loadaddr             = 1080000
dtb_mem_addr         = 0x1000000
fdt_high             = 0x20000000
```

---

## 4. Armbian Bookworm `6.12.117-ophub` Post-Install eMMC Layout

Captured over SSH immediately after `armbian-install -a no` with the patched 50 MHz DDR52 DTB:

```text
Disk /dev/mmcblk2: 7.28 GiB, 7818182656 bytes, 15269888 sectors
Disklabel type: dos

Device         Boot   Start      End  Sectors  Size Id Type
/dev/mmcblk2p1 *    1433600  2482175  1048576  512M  c W95 FAT32 (LBA)   LABEL="BOOT_EMMC"
/dev/mmcblk2p2      2482176 15269887 12787712  6.1G 83 Linux             LABEL="ROOTFS_EMMC"

Note: mmcblk2p1 starts at sector 1433600 (~734 MB / 700 MiB), leaving sectors 0..700 MiB
      (including Android's legacy 'boot' partition at ~213 MB) intact unless explicitly zeroed.
```

---

## 5. Anonymized Operator Network Reference

| Service | Anonymized Endpoint | Port |
| :--- | :--- | :--- |
| IPTV EPG Portal | `http://182.176.xxx.xxx:8080/iptvepg/platform/index.jsp` | `8080` |
| Version Server | `http://182.176.xxx.xxx:8080/B760HS3IPTV/` | `8080` |
| CAS / DRM Server | `182.184.xxx.xxx` | `80` |
| Internal OTA Server | `http://10.28.xxx.xxx:8080/otaupdate/update` | `8080` |
| `content://stbconfig/authentication/` | `MeBox`, `Vendor=ZTE`, `SPID=99`, `PPPoE=testiptvdefault` | — |
