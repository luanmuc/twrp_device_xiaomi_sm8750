#!/usr/bin/env bash
# 在电脑上运行：手机进入 TWRP 后，一键收集排错日志
# 用法：./scripts/collect-logs.sh [输出目录]

set -u
OUT="${1:-./logs-$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$OUT"

echo "==> 设备状态"
adb devices
adb shell getprop > "$OUT/getprop.log" 2>/dev/null || echo "adb 未连接，跳过 getprop"

echo "==> recovery 日志"
adb pull /tmp/recovery.log "$OUT/recovery.log" 2>/dev/null || echo "未取到 /tmp/recovery.log"

echo "==> 内核日志"
adb shell dmesg > "$OUT/dmesg.log" 2>/dev/null || echo "未取到 dmesg"

echo "==> pstore 崩溃残留"
adb shell "ls /sys/fs/pstore/" > "$OUT/pstore-list.txt" 2>/dev/null
for f in console-ramoops0 console-ramoops dmesg-ramoops-0; do
    adb pull "/sys/fs/pstore/$f" "$OUT/$f" 2>/dev/null && echo "  已取 $f"
done

echo "==> 挂载与分区"
adb shell "mount" > "$OUT/mount.log" 2>/dev/null
adb shell "ls -l /dev/block/bootdevice/by-name/" > "$OUT/by-name.log" 2>/dev/null
adb shell "cat /proc/cmdline" > "$OUT/cmdline.log" 2>/dev/null

echo
echo "完成，日志在：$OUT"
ls -lh "$OUT"
echo
echo "把整个目录打包发回来：tar czf logs.tgz $OUT"