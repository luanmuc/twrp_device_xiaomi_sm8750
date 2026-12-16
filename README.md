# TWRP for REDMI K80 Pro / POCO F7 Ultra（miro，SM8750）

**v0.7 — 基于 lingqiqi5211 的开源设备树 `twrp_device_xiaomi_sm8750_sm8850`（`twrp-16.0` 分支）rebase，吸收其他 Android 17 TWRP 适配点，并换入官方 Android 17 的 KeyMint / Gatekeeper blobs**

- 机型代号：`miro`（中国版 REDMI K80 Pro 24122RKC7C / 海外 POCO F7 Ultra）
- 平台：骁龙 8 至尊版（SM8750 / sun）
- 目标系统：国行 HyperOS 4 / **Android 17**（OS4.0.3.0 / OS4.0.4.0，FBEv2 + metadata 加密）
- 上游基线：`https://github.com/lingqiqi5211/twrp_device_xiaomi_sm8750_sm8850` branch `twrp-16.0`，commit `583bd15`（2026-10-27，tag `2026-11-29-06dee256`）
- 构建清单：`https://github.com/TWRP-Test/platform_manifest_twrp_aosp` branch `twrp-16.0`
- 产物：`out/target/product/sm8750/recovery.img`（104,857,600 B 分区上限；无内核，kernel_size=0）

## 和上游的关系

设备树代码（`BoardConfig.mk` / `device.mk` / `recovery/root/…` / `prebuilt/` / `vibrator_alias/`）
直接来自 lingqiqi5211 的 `twrp-16.0` 分支，**未改硬件栈**——这套树就是他 2026-09 和 2026-11
两个 miro 成品镜像的来源，miro 在 `platform/sku/miro.rc` 里是一等公民（NXP eSE / weaver、
variant-script 的 miro 分支都在）。本仓库在它之上只做了：

1. 把上游自带的 `TWRP 16 Builder` workflow 换成我们自己的
   `.github/workflows/build-twrp.yml`（同步 `TWRP-Test/platform_manifest_twrp_aosp` `twrp-16.0`，
   `YARP_PLATFORM=sm8750`，`lunch twrp_sm8750-bp2a-eng`，`mka recoveryimage`，产物上传 Artifact）。
2. 补充 Android 17 适配结论与验证记录（见 `ANDROID17-DIFF.md`）。
3. 保留 `scripts/collect-logs.sh` 排错脚本；上游原 README 保留为 `UPSTREAM-README.md`。
4. v0.6 吸收其他 Android 17 TWRP 的适配点：补 OS4 新增的 `mi_product` 逻辑分区（fstab / twrp.flags /
   `AB_OTA_PARTITIONS`）；给 `prepdecrypt.sh` 加 Android 17 KeyMint 守卫（合成版本号 99.87.36 / 2099-12-31
   或读不到真实 build.prop 时拒绝启动 KeyMint，避免 TA 返回 -62/-38）。详见 `ANDROID17-DIFF.md` 的 v0.6 节。
5. v0.7 把 `vendor/bin/hw/` 的 keymint-service-qti、gatekeeper-service-qti 与 `vendor/lib64/` 的
   `libqtikeymint.so`、`libkeymasterdeviceutils.so`、`libkeymasterutils.so` 换成官方 OS4.0.3.0 全量包
   里的 Android 17 原厂 blobs，并参照成熟同平台 A17 TWRP（dada）修补 ELF 依赖。详见 `ANDROID17-DIFF.md` 的 v0.7 节。

## 为什么认为它能用在 Android 17 上

对照官方 A17 包 `miro_images_OS4.0.3.0.XOMCNXM_20261106` 解包后的结果：

- `/data` 加密标志与 A16 完全一致，上游 fstab 的 `/data` 行已经带 A17 新增的
  `inlinecrypt_optimized`、`reservedsize=128M`、`sysfs_path=…`、`checkpoint=fs`；`TW_USE_FSCRYPT_POLICY := 2` 不变。
- A17 把 `rescue` 挂到 `/mnt/rescue`、`mi_ext` 先挂 `/mnt/vendor/mi_ext` 再 bind。TWRP 里
  `twrp.flags`/`recovery.fstab` 仍用 `rescue → /cache`、`mi_ext → /mi_ext` 是 TWRP 自己的规范化挂载点，
  块设备名（`rescue`）和逻辑分区名（`mi_ext`）没变，不需要跟着改。
- `BOARD_EXCLUDE_KERNEL_FROM_RECOVERY_IMAGE := true`，recovery.img 里没有内核；运行时用的是手机里
  原厂 6.6.118 内核（boot.img），所以树里 `prebuilt/kernel` 是 6.6.30 也不影响启动。
- KeyMint 为 AIDL `android.hardware.security.keymint` v3；上游树已自带 keymint-service-qti、gatekeeper、
  weaver（miro 走 NXP）、`prepdecrypt.sh` 版本属性对齐、`hal-launch.sh` + `/twrplib` 防 vendor 覆盖。
- super.img 有 9 个逻辑分区，含新增的 `mi_product`；上游 fstab 覆盖其余 8 个，`mi_product` 对 recovery 功能无影响。

当前状态：v0.6 已在 GitHub Actions 云端编译成功并做过静态校验；**v0.7 的官方 A17 blobs 改动尚未编译**。
所有版本都还没有真机验证。首次 `fastboot boot recovery.img` 成功进入后，先看界面能否挂载 /data、触摸/显示/USB 是否正常。

## 编译

### 方式一：GitHub Actions（推荐）

1. 把本目录推到一个 GitHub 仓库（需要你自己账号的仓库；本地已做 git 提交，未推送）
2. **Actions → Build TWRP (sm8750 / miro) → Run workflow**
3. 约 1.5–3 小时；产物在 run 页面的 **Artifacts**，解压得到 `recovery.img`

### 方式二：本地 Linux（≥8 核 / 16 GB RAM / 200 GB 磁盘 / Ubuntu 22.04+）

```bash
mkdir -p ~/twrp && cd ~/twrp
repo init -u https://github.com/TWRP-Test/platform_manifest_twrp_aosp -b twrp-16.0 --depth=1
repo sync -c -j$(nproc) --force-sync --no-clone-bundle --no-tags

mkdir -p device/xiaomi
cp -a /path/to/twrp-miro device/xiaomi/sm8750

export ALLOW_MISSING_DEPENDENCIES=true
export YARP_PLATFORM=sm8750
source build/envsetup.sh
lunch twrp_sm8750-bp2a-eng
mka recoveryimage -j$(nproc)
```

产物：`out/target/product/sm8750/recovery.img`（同一张图服务所有 SM8750 机型，sm8850 要另编）。

## 刷入与测试

> 前提：BL 已解锁。先备份数据，第一次务必先试 `fastboot boot`。

```bash
adb reboot bootloader
fastboot boot recovery.img      # 临时启动，不写分区
```

能进界面后，检查：触摸、显示、USB/adb、能否挂载 data（FBEv2 解密）。

上一步通过后再写分区：

```bash
fastboot flash recovery recovery.img
fastboot reboot recovery
```

进不去就长按电源键重启，手机不会变砖（没写分区）。救砖可刷官方 fastboot 线刷包或单独刷回原厂 recovery。

进 TWRP 后可运行 `scripts/collect-logs.sh`，把 `/tmp/recovery.log`、dmesg、getprop 等一次性拉下来。