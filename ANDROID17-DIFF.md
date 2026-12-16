# Android 17（OS4.0.3.0.XOMCNXM）与 A16 设备树的差异核对

数据来源：官方 fastboot 包 `miro_images_OS4.0.3.0.XOMCNXM_20261106` 内的
`vendor_boot.img` → ramdisk → `first_stage_ramdisk/fstab.qcom`；
以及 `super.img` → LP 元数据 → vendor 逻辑分区（EROFS）→ `/etc/vintf/manifest`。
vendor_boot 构建指纹：`miro:15/OS4.0.2.1.XOMCN`，页大小 4096，header v4，LZ4 legacy 压缩，ramdisk 80 MB / 421 个内核模块。

## 结论先行

**加密方案没变，这是最关键的结论。** `/data` 仍是 FBEv2：

```
fileencryption=aes-256-xts:aes-256-cts:v2+inlinecrypt_optimized+wrappedkey_v0
keydirectory=/metadata/vold/metadata_encryption
metadata_encryption=aes-256-xts:wrappedkey_v0
```

与 A16 相比只多了 `inlinecrypt_optimized` 标志，算法族、wrappedkey 版本、metadata 密钥位置全部一致。
也就是说设备树里 `TW_INCLUDE_FBE` + `TW_USE_FSCRYPT_POLICY := 2` + `BOARD_USES_QCOM_FBE_DECRYPTION`
这套配置在 Android 17 上依然成立，之前担心的"底包代差导致解不开 data"大概率不会发生。

## 需要改的地方

| 项目 | A16 设备树写法 | A17 实际 | 处理 |
|---|---|---|---|
| rescue 分区挂载点 | `/cache → rescue` | `/mnt/rescue` | fstab 已改 |
| `/data` 文件系统 | 只有 f2fs | f2fs + 小米私有 `mifs` 双条目 | 保留 f2fs，忽略 mifs |
| `mi_ext` 挂载 | `/mi_ext` 直挂 | 先挂 `/mnt/vendor/mi_ext` 再 bind 到 `/mi_ext` | fstab 已按 bind 逻辑改 |
| 新增分区 | 无 | `vm-bootsys`、`vm-persist`、`spunvm`、`qmcs`、`logfs`、`modemfirmware` | TWRP 不需要，未加入 |
| 固件分区 | 有 | `modem → /vendor/firmware_mnt`、`dsp`、`bluetooth`、`qmcs` 仍在 | 保持不挂载 |

## 分区与槽位

`boot`、`init_boot`、`vendor_boot`、`dtbo`、`recovery` 全部 `slotselect`，确认是虚拟 A/B + 独立 recovery 分区，
与设备树里 `BOARD_USES_RECOVERY_AS_BOOT := false` + `BOARD_RECOVERYIMAGE_PARTITION_SIZE := 104857600` 一致。

## super.img / vendor 分区已解出（KeyMint 结论）

`images/super.img` 是 Android sparse 格式（11.81 GB），用自写 sparse 读取器解出 LP 元数据：
`metadata_max_size 65536`、3 个槽位、block 4096；9 个 extent 全部是 **EROFS**，对应 9 个 a 槽逻辑分区
（`odm/product/system/system_dlkm/system_ext/vendor/vendor_dlkm/mi_product/mi_ext`），b 槽 extent 为空。

vendor 分区（817,725,440 B）实测：

- **KeyMint 是 AIDL 版 `android.hardware.security.keymint`，version 3**（不是 HIDL keymaster）。
  声明在 `vendor/etc/vintf/manifest/android.hardware.security.keymint-service-qti.xml`：
  `IKeyMintDevice/default`、`IRemotelyProvisionedComponent/default` 均为 v3，另有
  `android.hardware.security.secureclock.ISecureClock/default` 和 `sharedsecret.ISharedSecret/default`（AIDL）。
- 服务定义 `vendor/etc/init/android.hardware.security.keymint-service-qti.rc`：
  service 名 `vendor.keymint-qti`，可执行文件 `/vendor/bin/hw/android.hardware.security.keymint-service-qti`，
  `class early_hal`；gatekeeper 也是 AIDL（`android.hardware.gatekeeper-service-qti.rc`）。
- `vendor/build.prop`：`ro.vendor.build.version.release=15`、`sdk=35`、`incremental=OS4.0.2.1.XOMCN`、
  `build.date=Wed Nov 4 00:05:03 CST 2026` —— vendor 分区沿用 Android 15 基线（vendor 冻结，属正常）。
- `system` 分区 `system/build.prop`：`ro.build.version.release=17`、`sdk=37`、
  `incremental=17OS4.0.261106.181832371.QCPECN.S`、`build.date=Fri Nov 6 18:24:10 CST 2026`、
  `security_patch=2026-10-01` —— 与包名 OS4.0.3.0 / 20261106 吻合，确认整包是 Android 17。

对设备树的影响：**不需要新增 BOARD 变量**。标准 TWRP 的 `TW_INCLUDE_CRYPTO := true` 会自动把
`libkeymint_support`、`libkeymint`、`android.hardware.security.keymint-V1-ndk_platform.so`、
`android.system.keystore2-V1-ndk_platform.so`、`android.security.maintenance-ndk_platform.so`、`keystore2`
等 AIDL keymint 组件编进 recovery（见 `Android.mk` / `prebuilt/Android.mk` 的 FBE 段）。
ASRP 原树里的 `AERA_DEFAULT_KEYMASTER_VERSION := 4.0` 是它们自改 recovery 的变量，TWRP 14.1 没有对应项，改写时已丢弃。
我们 `recovery/root/vendor/lib64/` 里已有原厂 `android.hardware.security.keymint-V1-ndk.so`。

## 还没核实的

- ~~**KeyMint 服务二进制的拉起方式**~~：已在 v0.4 解决，见文末「A16 成品镜像解包对比」。
- **模块依赖顺序**：A17 vendor_boot 内有 421 个模块，但 recovery 需要的那批（触摸 `focaltech_touch.ko`、
  面板 `panel_event_notifier.ko`、Wi-Fi `qca_cld3_peach_v2.ko`）仍来自 vendor_dlkm，需在真机挂载后核对。

## 对编译的意义

fstab 差异已经在 v0.2 设备树里更新，KeyMint 核实后其余配置无需改动。

---

## A16 成品镜像解包对比（v0.4 的依据）

来源：SourceForge `recovery-for-xiaomi-devices/files/miro/`，同作者 lingqiqi5211 的两个 104,857,600 B 镜像：
`twrp-3.7.1_16-miro-lingqiqi5211.img`（2026-09-15）和 `yarp-4.0.0_16-miro-lingqiqi5211.img`（2026-11-29）。
另有一个旧的 `twrp-3.7.1_16_A15-miro-Kyuofox.img`。

`twrp-3.7.1_16-miro-lingqiqi5211.img` 解包结果：Android boot header v4、kernel_size 0、
ramdisk 55,702,100 B（LZ4 legacy）→ cpio 1237 条 / 127 MB。
`prop.default`：`twrp_sm8750-eng`、`recovery 99.87.36`、SDK 36、构建 2026-09-12 —— 是多机型共用的 sm8750 通用构建。

它比 ASRP 树（也就比我们 v0.3）多出来的关键东西：

| 项目 | 成品里的做法 | 我们 v0.3 的状态 |
|---|---|---|
| keymint HAL 二进制 | `vendor/bin/hw/android.hardware.security.keymint-service-qti`（202,577 B，自编译） | **缺**（ASRP 树就没带） |
| gatekeeper HAL | `vendor/bin/hw/android.hardware.gatekeeper-service-qti` | **缺** |
| keymint 相关库 | keymint-V3-ndk、rkp-V3-ndk、secureclock-V1-ndk、sharedsecret-V1-ndk、weaver-V2-ndk、libqtikeymint、libqtikeymaster4、libkeymasterutils、libkeymasterdeviceutils、hw/libqtigatekeeper 等 | **缺**（只有 keymint-V1-ndk） |
| init 启动链 | 显式 `start vendor.qseecomd`；等 `vendor.sys.listeners.registered` 再 `start vendor.gatekeeper_default`；keymint 由 `prepdecrypt.sh` 用 `setprop ctl.start vendor.keymint-qti` 晚启动 | `class hal` 的服务在标准 TWRP 下**根本不会启动**（TWRP init.rc 只 `class_start default`）；qseecomd/gatekeeper 也没人 start |
| vendor 分区覆盖问题 | `/twrplib` 在运行时 bind 住 ramdisk 的 libs/bin，`hal-launch.sh` 从那里起 HAL（真实 vendor 分区挂上后会盖掉 ramdisk 的 `/vendor`、`/odm`） | 未处理 |
| 版本属性 | `prepdecrypt.sh` 挂 system/vendor 读真实 `ro.build.version.release` / `security_patch` 再启动 keymint | 未处理（BoardConfig 用 99.87.36 / 2099-12-31 顶） |
| fstab | 仍是 A16 写法：`/cache → rescue`、`/mi_ext` 直接挂 | 已按 A17 改成 `/mnt/rescue`、`/mnt/vendor/mi_ext` |

v0.4 已做的改动：从 A17 `super.img` 的 vendor 分区抽出原厂
`android.hardware.security.keymint-service-qti`（85,200 B）与 `android.hardware.gatekeeper-service-qti`（51,264 B），
用 `readelf -d` 递归求依赖闭包，补了 21 个库（`android.hardware.security.keymint-V3-ndk.so`、`rkp-V3-ndk.so`、
`secureclock-V1-ndk.so`、`sharedsecret-V1-ndk.so`、`libqtikeymint.so`、`libkeymasterutils.so`、
`libkeymasterdeviceutils.so`、`libqtigatekeeper.so` 等）到 `recovery/root/vendor/lib64/`；
`init.recovery.qcom.rc` 里加了 `on fs … start vendor.qseecomd`、`on boot class_start hal`、
`on property:vendor.sys.listeners.registered=true start vendor.gatekeeper_default`，keymint 服务改为
`user system / group system drmrpc`。

**还没搬的**（成品里最"重"的三块，需要真机 log 才能调）：
`hal-launch.sh` + `/twrplib` 的 vendor 覆盖规避、`prepdecrypt.sh` 的版本属性对齐、以及 weaver/strongbox 的 SKU 分支逻辑。
如果 v0.4 能进 TWRP 但解密失败，下一步就是照成品把这三块补上。

---

## v0.5：rebase 到 lingqiqi5211 开源设备树（2026-12-16）

确认 A16/A17 两个成品镜像对应的源码是公开的：
`https://github.com/lingqiqi5211/twrp_device_xiaomi_sm8750_sm8850`，`twrp-16.0` 分支，
commit `583bd15`（2026-10-27），tag `2026-09-12-8573ca9` / `2026-11-29-06dee256` 与两个成品构建日期对得上；
配套 fork 有 `android_bootable_recovery`、`android_build_soong`、`android_vendor_twrp`，
清单是 `TWRP-Test/platform_manifest_twrp_aosp` 的 `twrp-16.0` 分支（manifest 里已把 recovery、build、soong 等替换为
TWRP-Test 的 android_* fork，即 lingqiqi5211 这套代码）。构建步骤：设备树放 `device/xiaomi/sm8750`，
`YARP_PLATFORM=sm8750`，`lunch twrp_sm8750-bp2a-eng`，`mka recoveryimage`。

v0.5 直接把整棵树换成这份 `twrp-16.0`（690 个文件），其中已经带有 miro 的 SKU 配置
（`platform/sku/miro.rc` + `platform/sm8750/overlay/` 292 个文件）、NXP eSE weaver 服务与库、
`hal-launch.sh` + `/twrplib`、`prepdecrypt.sh`、完整 keymint V3 库/VINTF manifest。
与 v0.4 的 A17 结论逐条对账：

| 项目 | v0.4 结论 | 在 lq_tree 里 |
|---|---|---|
| `/data` 加密参数 | A17 与 A16 同，只是多 `inlinecrypt_optimized` | **树里的 fstab 已经带 `inlinecrypt_optimized`、`reservedsize=128M`、`sysfs_path=…`、`checkpoint=fs`**，不用改 |
| rescue 挂载点 | A17 原厂是 `/mnt/rescue` | TWRP 自己的 `twrp.flags`/`recovery.fstab` 仍用 `rescue → /cache`（TWRP 规范化挂载点，块设备名 `rescue` 没变）|
| mi_ext | A17 原厂先挂 `/mnt/vendor/mi_ext` 再 bind | TWRP 直接 `mi_ext → /mi_ext`（逻辑分区名没变，TWRP 自己挂）|
| 内核 | 我们树里 6.6.77（A16），手机 6.6.118（A17） | **recovery.img 不含内核**（`BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE := true`，成品实测 boot header `kernel_size=0`），运行时用手机原厂 boot.img 的 6.6.118 内核；树里 `prebuilt/kernel` 是 6.6.30 只是编译占位（GKI android15-8 KMI）|
| KeyMint / gatekeeper | AIDL KeyMint v3 | 树内已有 keymint-service-qti(自编译 202,577 B)、gatekeeper、`android.hardware.security.keymint-V3-ndk` 等整套 |

剩下的风险：树内打的 vendor/odm blob 是 A16 时期萃取（keymint 自编译、`libqtikeymint.so` 等与 A17 vendor 分区原厂 blob
哈希不同，如 A17 原厂 `keymint-service-qti` 为 85,200 B）。若真机上 keymint/gatekeeper 起不来或解密失败，
下一步就用 A17 `super.img` vendor 分区的原厂 blob 替换对应文件再编。

已改动的文件：`.github/workflows/build-twrp.yml`（改为 TWRP-Test manifest + `twrp_sm8750-bp2a-eng`）、
`README.md`；`UPSTREAM-README.md` 保留上游原说明。至 v0.5 仍未编译、未上机验证。

---

## v0.6：吸收其他 Android 17 TWRP 参考（2026-12-16）

参考 GitHub 上其他设备的 Android 17（API 37）TWRP 作品后补的改动（官方 TWRP-Test 只有 `twrp-16.0`
分支，所有 Android 17 作品都是 twrp-16.0 源码 + 适配 A17 的设备树，和本仓库一致）：

| 来源 | 借鉴的点 | 我们怎么改 |
|---|---|---|
| `huanghaha33-alt/twrp-dada-android17-generic`（小米 15 dada，SM8750，Android 17） | OS4 新动态分区 `mi_product`；KeyMint 属性守卫 | 见下 1、2 |
| `antocorvo3000/twrp-xiaomi-17-series`（小米 17 系列，SM8850，A17） | vold `Decrypt_User_Synth_Pass` 的 AES-GCM 补丁、不启动 StrongBox | 已核对 TWRP-Test `android_system_vold` `twrp-16.0` 的 `Decrypt.cpp`：tag 切分/校验与 LSKF 零填充修复**已经包含**，无需再打补丁；StrongBox 本树 `weaver-vendor.sh` 也本来就不启动 |
| `fotlim/TWRP-device_xiaomi_sm8475_thor` `docs/DECRYPT-A17.md`（小米 12S Ultra，A17） | 解密失败 `-62 KEY_REQUIRES_UPGRADE`/`-38 INVALID_ARGUMENT` 根因是 `ro.build.version.release` 不是设备真实版本（TA 对比 keyblob 的 TAG_OS_VERSION） | 本树通过 `prepdecrypt.setpatch true` 在运行时挂 system/vendor 读真实 `build.prop` 并用 resetprop 覆写；v0.6 再加守卫：属性不像真实 A17 值就拒绝启动 KeyMint |
| `north1952/twrp_device_xiaomi_byron`（小米 17 Max，SM8850，A17） | 用设备自己 A17 boot.img 的 kernel/dtb；fstab 按原厂取 | 我们 `BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE := true`，内核本来就用手机原厂 6.6.118，不用改 |

v0.6 改动：

1. `recovery.fstab`：加 `mi_product → /mi_product`（erofs/ext4 两行）；`twrp.flags`：加 `/mi_product` 逻辑分区；
   `BoardConfig.mk`：`AB_OTA_PARTITIONS += recovery mi_ext mi_product`。
2. `recovery/root/platform/sm8750/overlay/system/bin/prepdecrypt.sh`：
   `start_crypto_services()` 加 Android 17 守卫——检查 `ro.build.version.release` 是 14–25 的纯数字（拒绝
   99.87.36 合成值）、system/vendor security_patch 是 20xx-0x-01 / 20xx-1x-01 格式（拒绝 2099-12-31），
   并把 `ro.bootimage.build.version.security_patch` 对齐到合法值（resetprop 失败也拒绝）；校验不过时
   `twrp.crypto.blocked=1`、`crypto.ready=0` 且不启动 `vendor.keymint-qti`；`finish_error()` 不再兜底启动 KeyMint。
   已用 mock getprop/resetprop 测试 6 个场景（合法 17、空 vendor patch、2099 合成值、99.87.36 等）全部通过。
---

## 2026-12-16 三方复核：官方 A17 线刷包 / 最新成品 / 成熟 A17 TWRP / 我们 v0.6

### `/data` 解密链结论

- **加密参数一致**：官方 `vendor_boot` 的 `/data` 行与我们 `recovery.fstab` 的关键字段逐项一致：
  `fileencryption=aes-256-xts:aes-256-cts:v2+inlinecrypt_optimized+wrappedkey_v0`、
  `keydirectory=/metadata/vold/metadata_encryption`、
  `metadata_encryption=aes-256-xts:wrappedkey_v0`、`quota,reservedsize=128M,sysfs_path=...,checkpoint=fs`。
- 官方 f2fs 行比我们多 `compress_mode=user,compress_cache,atgc,age_extent_cache` 及 `check` 挂载选项；
  另有同设备的 `mifs` 备选行。TWRP 只保留 f2fs 是常规做法，不改变解密参数；若真机 userdata 被格式化为 mifs 才会成为问题。
- 最新成品 `YARP-4.0.0-...-20261129.img` 的 gatekeeper / secure_element 触发器显式加了
  `property:twrp.storage.ready=1`；我们的 `qseecomd` 本身只在 `twrp.storage.ready=1` 启动，
  gatekeeper 又等 `vendor.sys.listeners.registered=true`，secure_element 还等同一条件，因此现有链路是间接门控，并非缺失启动条件。
- 成品最新版的 `prepdecrypt.sh` 没有属性守卫且 `finish_error()` 仍会启动 KeyMint；我们 v0.6 的守卫与成熟
  dada (A17, SM8750) 的核心逻辑一致且更宽容（release 14–25 对 17 也能通过），不会把合成 99.87.36 / 2099-12-31 传给 TA。
  通过后启动 KeyMint 的顺序与成品/dada 相同。
- 小米 17 系列提到的 vold AES-256-GCM 补丁，在 TWRP-Test `twrp-16.0` 的 `Decrypt.cpp` 中已包含，无需重复打。

### 唯一实质性差异：vendor KeyMint/Gatekeeper 预编译文件仍是 A16 时期版本

官方 A17 包的 vendor 文件与当前设备树 overlay：

| 文件 | 官方 A17 | 我们 v0.6 |
|---|---:|---:|
| `vendor/bin/hw/android.hardware.security.keymint-service-qti` | 85,200 B | 202,577 B（自编译） |
| `vendor/bin/hw/android.hardware.gatekeeper-service-qti` | 51,264 B | 66,377 B |
| `vendor/lib64/libqtikeymint.so` | 307,056 B | 290,616 B |
| `vendor/lib64/libkeymasterdeviceutils.so` | 84,552 B | 51,728 B |
| `vendor/lib64/libkeymasterutils.so` | 269,064 B | 349,409 B |

- 相同的：keymint-V3/rkp-V3/secureclock-V1/sharedsecret-V1/gatekeeper-V1 NDK 库、`libkeymaster_messages.so`、
  `libqtigatekeeper.so`。
- 成熟 `twrp-dada-android17-generic`（同 SM8750/A17）从官方 A17 全量包抽取官方 blobs，并做 ELF 修补：
  KeyMint `replace_needed libbinder_ndk.so -> libbinder_ndk-sdk35.so`、KeyMint/Gatekeeper `add_needed libcxx.so`，
  `libkeymasterutils.so` `add_needed libcrypto-sdk35.so`；`libqtigatekeeper/libqtikeymint` 直接用官方文件。
- 这一差异是剩余最大不确定性：若真机上 KeyMint 起不来或 TA 拒绝解包 wrapped key，下一步应换成官方 A17 blobs
  （本地已有 `/home/user/work/rom/vendor_pick/` 缓存）并按 dada 方式修 NEEDED，重编 v0.7；属于静态无法证明的部分。

### 仍需真机才能确认的项目

KeyMint 与 TEE/TA 的实际协商、FBEv2 wrappedkey 解包、metadata 解密、f2fs 挂载和锁屏密码校验，云主机无法执行。
在真机 `fastboot boot` 临时启动前不要格式化 data，先保留 `/tmp/recovery.log`。

---

## v0.7：换入官方 Android 17 KeyMint / Gatekeeper blobs（本地提交，待重编）

依据 2026-12-16 三方复核，采用本地已缓存的官方 OS4.0.3.0.XOMCNXM 全量包
`/home/user/work/rom/vendor_pick/` 原厂文件替换 v0.6 里 A16 时期的预编译 blobs，
并按成熟 `twrp-dada-android17-generic` 的 `config/blobs.json` 做同样的 ELF NEEDED 修补：

| 树内文件 | 来源与处理 | 修补后大小 | patched sha256 |
|---|---|---:|---|
| `vendor/bin/hw/android.hardware.gatekeeper-service-qti` | 官方 A17 + `add-needed libcxx.so` | 66,376 B | `4864c8386a56…` |
| `vendor/bin/hw/android.hardware.security.keymint-service-qti` | 官方 A17 + `replace-needed libbinder_ndk.so libbinder_ndk-sdk35.so` + `add-needed libcxx.so` | 203,008 B | `94b7b57fd998…` |
| `vendor/lib64/libqtikeymint.so` | 官方 A17 原样 | 307,056 B | `7291774d6b91…` |
| `vendor/lib64/libkeymasterdeviceutils.so` | 官方 A17 原样 | 84,552 B | `9c46e6677993…` |
| `vendor/lib64/libkeymasterutils.so` | 官方 A17 + `add-needed libcrypto-sdk35.so` | 349,528 B | `647a07ca1a0b…` |

验证：五个 ELF 均为 AArch64；修补后的 DT_NEEDED 集合与 v0.6 原有预编译文件逐项一致；
其余 NDK 库（keymint-V3/rkp-V3/secureclock-V1/sharedsecret-V1/gatekeeper-V1、`libkeymaster_messages.so`、
`libqtigatekeeper.so`）官方哈希与树内已有文件完全一致，无需替换。官方 `vendor/lib64` 的
`android.hardware.keymaster@4.0/4.1.so`、libbase/libcrypto/libcutils/libhidlbase/libutils 由本镜像
`/system/lib64` 版本提供；dada 的 blob 清单同样不替换这些库，且无需新增依赖闭包。
