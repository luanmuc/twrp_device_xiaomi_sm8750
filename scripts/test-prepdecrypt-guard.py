#!/usr/bin/env python3
"""本机 mock 测试 prepdecrypt.sh 里的 Android 17 KeyMint 守卫（不依赖真机）。

用法：python3 scripts/test-prepdecrypt-guard.py
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "recovery/root/platform/sm8750/overlay/system/bin/prepdecrypt.sh"


def extract_function(text: str, name: str) -> str:
    start = text.index(name + "() {")
    i = text.index("{", start)
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[start : j + 1]
    raise ValueError("unterminated function")


CASES = [
    # release, system_patch, vendor_patch, boot_patch, reset_fails, allowed, expected_boot
    ("17", "2026-10-01", "2026-10-01", "2099-12-31", False, True, "2026-10-01"),
    ("17", "2026-11-01", "2026-10-01", "2026-10-01", False, True, "2026-10-01"),
    ("99.87.36", "2099-12-31", "2099-12-31", "2099-12-31", False, False, None),
    ("17", "2099-12-31", "2026-10-01", "2099-12-31", False, False, None),
    ("17", "2026-10-01", "", "2099-12-31", False, False, None),
    ("17", "2026-10-01", "2026-10-01", "2099-12-31", True, False, None),
]


def main() -> int:
    func = extract_function(SCRIPT.read_text(), "start_crypto_services")
    failed = 0
    for release, sp, vp, bp, reset_fails, allowed, exp_boot in CASES:
        script = """
getprop() {
 case "$1" in
  ro.build.version.release) printf '%s' "$OS_RELEASE" ;;
  ro.build.version.security_patch) printf '%s' "$SYSTEM_PATCH" ;;
  ro.vendor.build.security_patch) printf '%s' "$VENDOR_PATCH" ;;
  ro.bootimage.build.version.security_patch) printf '%s' "$BOOT_PATCH" ;;
 esac
}
setprop() { printf 'SETPROP %s %s\\n' "$1" "$2"; }
resetprop() {
 printf 'RESETPROP %s %s\\n' "$1" "$2"
 [ "$RESET_FAILS" = 1 ] && return 1
 BOOT_PATCH="$2"
}
log_print() { printf 'LOG %s %s\\n' "$1" "$2"; }
wait_for_service() { return 0; }
setprop_bin=resetprop
""" + func + "\nstart_crypto_services\n"
        env = {
            "OS_RELEASE": release,
            "SYSTEM_PATCH": sp,
            "VENDOR_PATCH": vp,
            "BOOT_PATCH": bp,
            "RESET_FAILS": "1" if reset_fails else "0",
        }
        p = subprocess.run(["/bin/sh"], input=script, env=env, capture_output=True, text=True)
        launched = "SETPROP ctl.start vendor.keymint-qti" in p.stdout
        ok = launched == allowed and (p.returncode == 0) == allowed
        if allowed and exp_boot:
            ok = ok and (f"RESETPROP ro.bootimage.build.version.security_patch {exp_boot}" in p.stdout)
        print("PASS" if ok else "FAIL", release, sp, vp, "resetfail" if reset_fails else "", "->", launched, p.returncode)
        if not ok:
            failed += 1
            print(p.stdout, p.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())