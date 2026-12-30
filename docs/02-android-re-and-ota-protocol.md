# 02 — Android 7.1.2 Reverse Engineering & ZTE OTA Protocol

This monograph documents the static and dynamic reverse engineering of ZTE's system services, native JNI upgrade library, and operator middleware stack on the `ZXV10 B760HS3` (`V74911354.0016`, `API 25`, `armeabi-v7a`).

---

## 1. Reading Stock U-Boot Environment Without UART (`ISystemControlService`)

Stock Android exposes Amlogic's `droidlogic.ISystemControlService` (`libsystemcontrolservice.so`) over Android Binder under the service name `system_control`.

- **Binder Dispatcher:** `BnISystemControlService::onTransact` at offset **`0x61dd`** (`size = 3,012 bytes`)
- **Virtual Function Table (VTable):** offset **`0xe59c`**
- **Transaction Code `9` (`getBootenv`):** **Readable from unprivileged ADB shell (`uid=2000`)**
- **Transaction Code `10` (`setBootenv`):** **Restricted to `uid == 1000` (`system`)** — calling from `uid=2000` fails with:
  ```text
  Permission Denial: can't use system control service pid=..., uid=2000
  ```

```bash
# Unprivileged read of any Stock U-Boot variable via Binder transaction 9:
adb shell "service call system_control 9 s16 ubootenv.var.bootcmd"
```

The response is a raw UTF-16LE Android `Parcel` dump. The companion CLI [`tools/zte_binder_env_dump.py`](../tools/zte_binder_env_dump.py) automates querying curated variables and decoding the UTF-16LE payload cleanly.

---

## 2. `ZTEUpgrade.apk` (`com.ztestb.upgrade`) Intent Architecture

Disassembly of `classes.dex` inside `ZTEUpgrade.apk` (which runs persistently under **`uid=1000` / `system`**) revealed the exact software entry point into recovery:

1. **`UpgradeService.onCreate()`** (Dalvik bytecode offset **`0x639cc`**) dynamically registers an `IntentFilter` on inner `BroadcastReceiver` class **`al`** for:
   - `ACTION_UPGRADE_REBOOT_SYSTEM` (string ID `391`)
   - `ACTION_USBINSTALL_TO_UPGRADE` (string ID `393`)
   - `ACTION_SETTING_TO_UPGRADE`
2. **`al.onReceive()`** (Dalvik bytecode offset **`0x68478`–`0x684b2`**):
   ```text
   0x68478: invoke Intent->getAction()
   0x68480: const-string 'ACTION_UPGRADE_REBOOT_SYSTEM'
   0x68484: invoke String->equals()
   0x68498: const-string 'UpgradeService: getAction UPGRADE_REBOOT_SYSTEM'
   0x6849c: invoke Log->d()
   0x684a2: const-string 'rebootCmd'
   0x684a6: invoke Intent->getStringExtra('rebootCmd')
   0x684b2: invoke UpgradeServiceJni->UpgradeReboot(rebootCmd)
   ```
3. **`UpgradeServiceJni.UpgradeReboot()`** calls into native `libzteupgrade_jni.so` at offset **`0x11244`**, comparing the string against `"reboot recovery"` (string offset `0x405b3`).

```mermaid
sequenceDiagram
    participant Shell as ADB Shell (uid=2000)
    participant Svc as UpgradeService (uid=1000)
    participant JNI as libzteupgrade_jni.so
    participant Misc as /dev/block/misc (BCB)
    participant UBoot as Stock U-Boot V811021

    Shell->>Svc: am broadcast -a ACTION_UPGRADE_REBOOT_SYSTEM --es rebootCmd "reboot recovery"
    Svc->>JNI: UpgradeReboot("reboot recovery") @ 0x11244
    JNI->>JNI: NUP_EnterRecovery @ 0x21430
    JNI->>Misc: Writes "boot-recovery\0" (offset 0x49081 command)
    JNI->>UBoot: System reboot
    UBoot->>UBoot: Reads BCB -> runs 'update' -> 'recovery_from_udisk'
```

---

## 3. Native Upgrade Library: `libzteupgrade_jni.so` (ARM Thumb)

### 3.1 Exact BCB Writer (`NUP_EnterRecovery` @ `0x21430`)

At file offset **`0x49081`**, `libzteupgrade_jni.so` embeds the exact shell command used to arm the Amlogic Bootloader Control Block (BCB):

```bash
echo boot-recovery > /tmp/misc;dd if=/tmp/misc of=/dev/block/misc;dd if=/dev/zero of=/dev/block/misc seek=13 count=1 bs=1
```

Because `len("boot-recovery") == 13`, the trailing `dd` replaces the newline at offset 13 with a null byte (`\0`), ensuring Stock U-Boot matches `"boot-recovery"` strictly.

### 3.2 USB Package Header Validation (`USB_downHeader` @ `0x34b60`–`0x34c02`)

Attempting to feed a plain `update.zip` through ZTE's local USB upgrade dialog yields **`Fault code: 0004`** (*"The package is incomplete or illegal"*):

![ZTE OTA Fault code 0004](../assets/screen-ota-fault-0004.png)

Disassembling `USB_downHeader` explains the exact check:

```asm
0x34b68: subs  r3, r5, #1       ; r5 = buffer + filelen
0x34b6a: ldrb  r6, [r3]         ; byte at filelen - 1
0x34b6c: subs  r3, r5, #2
0x34b6e: ldrb  r3, [r3]         ; byte at filelen - 2
0x34b70: lsls  r6, r6, #8
0x34b74: adds  r6, r3, r6       ; r6 = uint16_le ZIP EOCD comment_length
0x34b94: cmp   r6, #0x5f        ; comment_length > 95 (0x5F)?
0x34b96: bhi   #0x34ba8         ; NO -> "Annotation length is error" (Fault code: 0004)
0x34ba8: subs  r3, r5, #5
0x34baa: ldrb  r4, [r3]
0x34bac: subs  r5, #6
0x34bae: ldrb  r3, [r5]
0x34bb0: lsls  r4, r4, #8
0x34bb4: adds  r4, r3, r4       ; r4 = uint16_le signOffset at (filelen - 6)
0x34bba: subs  r5, r6, r4       ; customLength = comment_length - signOffset
0x34bce: cmp   r5, #0x5f        ; customLength > 95?
0x34bd0: bhi   #0x34be6
0x34bec: cmp   r5, #0x60        ; customLength == 96 (0x60)?
0x34bf0: ldr   r2, [pc, #0x228] ; "Header only 96 byte,don't have extend bytes!\n"
0x34bfe: adds  r2, r5, #0       ; memcpy size = 96
0x34c00: adds  r1, r3, r6       ; source = buffer + (filelen - comment_length)
0x34c02: b     #0x34eb6         ; memcpy(header_dest, source, 96) -> 0 (OK)
```

Use [`tools/zte_ota_zip_builder.py`](../tools/zte_ota_zip_builder.py) to generate and validate conforming 96-byte ZIP comments offline. Note that passing `USB_downHeader` only advances to Stock Android Recovery's cryptographic signature verification (which rejects unsigned archives with **`error code is 10015`**):

![Android Recovery error 10015](../assets/screen-recovery-error-10015.jpg)

### 3.3 Recognized `AppName` Targets (`0x250ea`–`0x251b8`)

| # | `AppName` | String Offset | Role |
| :-: | :--- | :--- | :--- |
| 1 | `ota` | `0x43a1b` | Full OS OTA package |
| 2 | `incpackage` | `0x439b4` | Incremental OTA package |
| 3 | `incpack` | `0x41d34` | Incremental alias |
| 4 | `uboot` | `0x4226c` | U-Boot image |
| 5 | `bootloader0` | `0x42285` | Primary eMMC boot region |
| 6 | `bootloader1` | `0x422a4` | Secondary eMMC boot region |
| 7 | `recovery` | `0x405ba` | Recovery partition |
| 8 | `middleware` | `0x4d214` | IPTV middleware package |
| 9 | `middleware_app` | `0x42233` | IPTV middleware app layer |

---

## 4. Operator Middleware & Provisioning Stack (Anonymized)

| Component | Package / Library | Role |
| :--- | :--- | :--- |
| Home Launcher | `launcher_pka.apk` (`com.launcher.ptcl`) | PTCL UI shell, hidden setup menus, PIN checks |
| IPTV Client | `IPTV.apk` (`com.itv.android.iptv`) | Web EPG bridge to video pipeline |
| Media Player | `ZTEPlayer.apk` (`com.zte.zteplayer`) | Hardware multicast UDP/RTSP player |
| Remote Mgmt | `ZTEacsagent.apk` (`com.zte.acsagent`) | TR-069 CWMP operator diagnostics agent |
| Auth / Net / ADB | `AuthConfig.apk`, `ZTENetmanager.apk`, `ADBSetting.apk` | Provisioning, PPPoE/IPoE/DHCP orchestration, ADB toggle |
| DRM Native Libs | `libudrm2w2_Android.so`, `libunitenddrm.so` | Conditional access / content decryption |
| Config Provider | `content://stbconfig/authentication/` | Stores `MeBox`, `SPID=99`, `PPPoE testiptvdefault`, server endpoints |
| Endpoints (Anonymized) | `182.176.xxx.xxx:8080`, `182.184.xxx.xxx:80`, `10.28.xxx.xxx:8080` | IPTV EPG portal, version server, CAS/DRM, internal OTA server |

Persistence on stock Android was locked via standard properties:
`persist.service.adb.enable=1` and `persist.service.adb.tcp.port=5555`.
