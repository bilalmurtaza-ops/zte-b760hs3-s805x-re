# 05 — Lockout Post-Mortem & `S1` / USB Forensics

After Armbian Bookworm `6.12.117-ophub` successfully flashed to `/dev/mmcblk2`, the first reboot without the 213 MB wipe triggered a persistent lockout. This post-mortem documents the exact root cause, every non-destructive recovery experiment conducted (without soldering or a USB-to-TTL adapter), and the verified hardware recovery paths remaining.

---

## 1. Root Cause Timeline: The 213 MB Zombie Android Trap

```mermaid
sequenceDiagram
    participant BL as Stock U-Boot V811021 (Sector 0)
    participant EMMC as SK Hynix eMMC (mmcblk2)
    participant And as Zombie Android Kernel (213 MB)
    participant Disp as HDMI Monitor

    Note over EMMC: armbian-install -a no used BLANK1=700<br/>mmcblk2p1 starts @ 734 MB, p2 @ ~1.2 GB<br/>Android /system destroyed; boot @ 213 MB INTACT
    BL->>BL: bootcmd = bootsys -> storeboot
    BL->>EMMC: imgread kernel boot (offset 213 MB / 0xd500000)
    EMMC-->>BL: Valid ANDROID! header found!
    BL->>And: bootm (launches Android 3.14.29)
    And->>Disp: Displays "PTCL Smart TV" logo (V810044)
    And->>EMMC: Attempts mount /system (p13)
    Note over And,EMMC: /system was overwritten by Armbian ext4!
    And-->>Disp: Hangs indefinitely on PTCL logo
```

Because `storeboot` is defined as:

```text
if imgread kernel boot ${loadaddr}; then bootm ${loadaddr}; fi; run update;
```

Stock U-Boot **never reaches `run update`** or `emmc_autoscript` as long as a valid Android kernel image remains at 213 MB. Leaving power unplugged for several hours cleared transient recovery/AO state and repeatedly brought the box straight back to the exact same PTCL Smart TV logo.

---

## 2. Empirical `S1` Recovery Switch Timing Matrix

With no AV-jack reset switch (`X12` is empty) and no microSD slot, the underside momentary tactile switch **`S1`** was mapped across controlled cold-boot tests:

| Test Condition | USB Attached | Hold Duration | Observed Screen | LED | Interpretation |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Normal cold boot | None | `0 s` | **PTCL Smart TV logo** (frozen) | Solid Green | `storeboot` → zombie Android `boot` @ 213 MB |
| Press `S1` while stuck on logo | None | Any | Unchanged (logo) | Solid Green | `S1` is only sampled by U-Boot during early boot |
| Cold boot holding `S1` | None | `1–2 s` | **PTCL Smart TV logo** (frozen) | Solid Green | Below Amlogic `upgrade_key` `sleep 3` threshold |
| Cold boot holding `S1` | None | **`4–5 s`** | **Active-HDMI black screen** (no "No Signal") | Solid Green | Crosses `upgrade_key` threshold → enters `run update` / `recovery_from_flash` |
| Cold boot holding `S1` | FAT32 USB (`X2` or `X3`) | `4–8 s` | **Active-HDMI black screen** | Solid Green | **Zero USB activity LED flashes** on either port |

> [!NOTE]
> The exact `1–2 s` vs `4–5 s` threshold strongly matches Amlogic's standard `upgrade_key` routine (`sleep 3` debounce check).

---

## 3. Verifying 5 V USB VBUS Power (Disproving the Dead-Rail Hypothesis)

An RGB keyboard plugged into `X2` and `X3` never lit up during black-screen boot tests, which initially raised a false hypothesis that a VBUS power MOSFET was held OFF.

**Controlled Test:** Connecting a passive **USB HDD enclosure** (whose power LED is wired directly to 5 V VBUS without requiring USB HID enumeration) proved **both `X2` and `X3` receive live 5 V power** during boot. The RGB keyboard remained dark simply because its LED controller waits for OS-level USB enumeration.

**Implication:** The issue during `S1` black-screen boots is **not** missing 5 V USB power — it is that Stock U-Boot's `S1` handler does not successfully enumerate/read `aml_autoscript` from USB before falling through to `run recovery_from_flash` (which hangs on the broken recovery/cache state).

---

## 4. Male-to-Male USB-A Burning Mode Audit (50 ms Windows PnP Probe)

To test whether holding `S1` enters Amlogic USB Burning Mode (`VID_1B8E&PID_C003`, triggered by `usb_burning = update 1000` in Stock U-Boot), the board was connected to a Windows host over a male-to-male USB-A cable while running [`tools/win_pnp_usb_watcher.py`](../tools/win_pnp_usb_watcher.py), which polls Windows `cfgmgr32.dll` (`CM_Get_Device_ID_ListW`) every **50 ms**:

- **Observed Result:** Windows briefly displayed a busy cursor spin on insertion, indicating electrical attach or hub reset activity, **but zero PnP device arrivals** (`0` instances of `VID_1B8E`, `PID_C003`, or unknown USB descriptors) occurred across repeated `S1` cold-boot holds.
- **Assessment:** Without confirming cable data-line continuity (`D+`/`D-` — some charge-only/non-standard A-to-A cables drop data) or shorting eMMC to force SoC MaskROM, software-only USB Burning Mode was not reachable on this cable/board combination.

---

## 5. Non-Destructive Limits & Hardware Recovery Roadmap

Once the Android userland (`/system`) is gone and `S1` yields neither USB script execution nor MaskROM enumeration, **no purely software/no-solder recovery vector remains**. Two proven hardware recovery paths exist:

| Recovery Path | Hardware Needed | Exact Action Once Connected |
| :--- | :--- | :--- |
| **1. 3.3 V UART Serial Console (`X8`)** *(Safest & Cleanest)* | USB-to-TTL adapter (3.3 V logic only — never 5 V!) | Identify `GND`, `TX`, `RX` on unpopulated 6-pin header **`X8`** (next to 12 V jack `X7`) with a multimeter; solder 3 pins; open `115200 8N1`; interrupt Stock U-Boot on power-on; run `mw.b 0x03000000 0 0x10000; store write boot 0x03000000 0 0x10000` or `setenv bootcmd ...; saveenv`. |
| **2. eMMC CLK/D0 Short (MaskROM Force)** | Fine tweezers + USB-A male-to-male data cable + Amlogic USB Burning Tool | Briefly short eMMC `CLK` or `D0` to `GND` during 12 V power-on so S805X MaskROM fails to read BL2 and unconditionally enumerates as **`1B8E:C003`**, verified via [`tools/win_pnp_usb_watcher.py`](../tools/win_pnp_usb_watcher.py). |

> [!CAUTION]
> **ESD & Short-Circuit Warning:** Always remove loose casing screws and place a bare PCB on dry cardboard or wood before applying 12 V power. Never touch 5 V or 12 V rails when probing `X8` UART pads.
