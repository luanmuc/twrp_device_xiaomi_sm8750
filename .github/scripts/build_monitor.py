#!/usr/bin/env python3
"""Stream build log tail and resource usage into a GitHub check run.

This lets us see the exact compiler command and memory/disk state even if the
GitHub-hosted runner dies before uploading its normal job log.
"""
import datetime
import json
import os
import subprocess
import sys
import urllib.request


API = "https://api.github.com"


def iso_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def github_request(method, path, payload=None):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        raise RuntimeError("missing GITHUB_TOKEN or GITHUB_REPOSITORY")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "twrp-miro-build-monitor",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8", "replace")
        return json.loads(body) if body else {}


def run_command(cmd, timeout=15):
    try:
        p = subprocess.run(cmd, text=True, capture_output=True, timeout=timeout)
        return (p.stdout + p.stderr).strip()
    except Exception as exc:  # pragma: no cover - best effort diagnostics
        return f"<command failed: {exc}>"


def collect_text(log_path):
    parts = []
    try:
        with open(log_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 140000))
            raw = f.read().decode("utf-8", "replace")
        lines = raw.splitlines()[-240:]
        parts.append("=== build.log tail (last %d lines) ===" % len(lines))
        parts.append("\n".join(lines))
        err_lines = [ln for ln in lines if any(k in ln for k in ("FAILED:", "error:", "fatal error:", "ninja: build stopped", "No space left", "Killed"))]
        if err_lines:
            parts.append("\n=== recent error-like lines ===")
            parts.append("\n".join(err_lines[-40:]))
    except Exception as exc:
        parts.append(f"build log not readable yet: {exc}")

    parts.append("\n=== resources ===")
    parts.append("time: " + iso_now())
    parts.append(run_command(["free", "-h"]))
    parts.append(run_command(["bash", "-lc", "swapon --show 2>/dev/null || true"]))
    workspace = os.environ.get("GITHUB_WORKSPACE", ".")
    parts.append(run_command(["df", "-h", workspace, "/", "/mnt"]))
    parts.append(run_command(["bash", "-lc", "ps -eo pid,ppid,rss,pcpu,stat,comm --sort=-rss | head -n 18"]))
    du_out = run_command(
        ["du", "-x", "-h", "--max-depth=2", "/home/runner/work", "/home/runner/actions-runner", "/tmp", "/var/log", "/var/cache"],
        timeout=15,
    )
    parts.append("\n".join(du_out.splitlines()[-25:]))
    text = "\n".join(parts)
    return text[-64000:]


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: build_monitor.py create|update|finish ...")
    action = sys.argv[1]
    repo = os.environ["GITHUB_REPOSITORY"]

    if action == "create":
        log_path = sys.argv[2] if len(sys.argv) > 2 else "out/build.log"
        payload = {
            "name": "TWRP 编译实时日志",
            "head_sha": os.environ["GITHUB_SHA"],
            "status": "in_progress",
            "started_at": iso_now(),
            "output": {
                "title": "准备编译",
                "summary": "每 30 秒刷新 build.log 尾部、内存/swap、磁盘与高内存进程。",
                "text": collect_text(log_path),
            },
        }
        res = github_request("POST", f"/repos/{repo}/check-runs", payload)
        print(res["id"])

    elif action == "update":
        check_id = sys.argv[2]
        log_path = sys.argv[3]
        payload = {
            "status": "in_progress",
            "output": {
                "title": "编译进行中",
                "summary": "实时日志尾部与资源快照（内存/swap/磁盘/进程）。",
                "text": collect_text(log_path),
            },
        }
        github_request("PATCH", f"/repos/{repo}/check-runs/{check_id}", payload)

    elif action == "finish":
        check_id = sys.argv[2]
        log_path = sys.argv[3]
        conclusion = sys.argv[4] if len(sys.argv) > 4 else "failure"
        if conclusion not in ("success", "failure", "neutral", "cancelled"):
            conclusion = "neutral"
        title = "编译成功" if conclusion == "success" else "编译失败"
        payload = {
            "status": "completed",
            "conclusion": conclusion,
            "completed_at": iso_now(),
            "output": {
                "title": title,
                "summary": "构建结束，以下是最后一份日志尾部与资源快照。",
                "text": collect_text(log_path),
            },
        }
        github_request("PATCH", f"/repos/{repo}/check-runs/{check_id}", payload)

    else:
        raise SystemExit(f"unknown action: {action}")


if __name__ == "__main__":
    main()