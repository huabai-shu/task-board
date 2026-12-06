#!/usr/bin/env python3
"""
任务看板开机自启管理 —— 同时支持 macOS / Linux / Windows。

  macOS   LaunchAgent   ~/Library/LaunchAgents/<label>.plist
  Linux   systemd user  ~/.config/systemd/user/<label>.service
  Windows 启动文件夹     %APPDATA%/Microsoft/Windows/Start Menu/Programs/Startup/<label>.vbs

用法：
  python3 install.py                  安装并按当前平台启用
  python3 install.py --print          只打印将生成的配置，不写入
  python3 install.py --uninstall      卸载
  python3 install.py --platform linux 强制按指定平台生成（darwin / linux / win32）
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

LABEL = "com.workbuddy.taskboard"
SCRIPT_DIR = Path(__file__).resolve().parent
SCRIPT = SCRIPT_DIR / "server.py"
DATA_DIR = Path.home() / ".workbuddy" / "task-board"
LOG = DATA_DIR / "server.log"

PLATFORMS = {
    "darwin": "macOS / LaunchAgent",
    "linux": "Linux / systemd user",
    "win32": "Windows / Startup folder",
}


def fix_stdio() -> None:
    """Windows 控制台默认 GBK，强制 UTF-8 避免中文与 emoji 输出报错。"""
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def python_exe() -> str:
    return str(Path(sys.executable).resolve())


def run_cmd(program: str, *args: str) -> tuple[int, str]:
    try:
        result = subprocess.run([program, *args], capture_output=True, text=True, timeout=15)
        return result.returncode, (result.stdout + result.stderr).strip()
    except FileNotFoundError:
        return 127, f"找不到命令 {program}"
    except subprocess.TimeoutExpired:
        return 124, "命令超时"
    except OSError as exc:
        return 1, str(exc)


# ---------------------------------------------------------------- macOS

def darwin_target() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def darwin_content() -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{python_exe()}</string>
    <string>{SCRIPT}</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <false/>
  <key>StandardOutPath</key>
  <string>{LOG}</string>
  <key>StandardErrorPath</key>
  <string>{LOG}</string>
</dict>
</plist>
"""


def darwin_apply(target: Path, install: bool) -> None:
    if install:
        run_cmd("launchctl", "unload", str(target))
        code, msg = run_cmd("launchctl", "load", str(target))
        if code == 0:
            print("[ok] launchctl 已加载，下次登录自动打开看板")
        else:
            print(f"[warn] launchctl 返回 {code}：{msg}（可在终端重试 launchctl load {target}）")
    else:
        code, msg = run_cmd("launchctl", "unload", str(target))
        print(f"[ok] launchctl 已卸载" if code == 0 else f"[warn] launchctl 卸载返回 {code}：{msg}")


# ---------------------------------------------------------------- Linux

def linux_target() -> Path:
    return Path.home() / ".config" / "systemd" / "user" / f"{LABEL}.service"


def linux_content() -> str:
    # 不写 StandardOutput/append: —— 老版本 systemd 不认，默认进 journal 最稳
    return f"""[Unit]
Description=Task Board local dashboard
After=graphical-session.target

[Service]
Type=simple
ExecStart="{python_exe()}" "{SCRIPT}"
Restart=no

[Install]
WantedBy=default.target
"""


def linux_apply(target: Path, install: bool) -> None:
    if shutil.which("systemctl") is None:
        if install:
            print("[warn] 未检测到 systemctl，配置已写入但未自动启用。手动启用：")
            print(f"       systemctl --user daemon-reload && systemctl --user enable --now {LABEL}.service")
        return
    if install:
        run_cmd("systemctl", "--user", "daemon-reload")
        code, msg = run_cmd("systemctl", "--user", "enable", "--now", f"{LABEL}.service")
        print("[ok] systemd 服务已启用，下次登录自动打开看板" if code == 0 else f"[warn] systemctl 返回 {code}：{msg}")
    else:
        run_cmd("systemctl", "--user", "disable", "--now", f"{LABEL}.service")
        run_cmd("systemctl", "--user", "daemon-reload")
        print("[ok] systemd 服务已禁用")


# --------------------------------------------------------------- Windows

def windows_target() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / f"{LABEL}.vbs"


def windows_launcher() -> Path:
    """优先用 pythonw.exe，避免开机弹出黑色控制台窗口。"""
    exe = Path(sys.executable).resolve()
    pythonw = exe.with_name("pythonw.exe")
    return pythonw if pythonw.exists() else exe


def windows_content() -> str:
    def vbs_string(text: str) -> str:
        return '"' + text.replace('"', '""') + '"'

    command = f'"{windows_launcher()}" "{SCRIPT}"'
    line = f'CreateObject("Wscript.Shell").Run {vbs_string(command)}, 0, False'
    return f"' {LABEL} - 任务看板开机自启\n{line}\n"


def windows_apply(target: Path, install: bool) -> None:
    if not install:
        return
    launcher = windows_launcher()
    if launcher.name.lower() != "pythonw.exe":
        print("[info] 未找到 pythonw.exe，本次不立即启动（下次登录会启动）")
        return
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(
            [str(launcher), str(SCRIPT)],
            creationflags=flags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=str(SCRIPT_DIR),
        )
        print("[ok] 看板已立即启动，下次登录也会自动启动")
    except OSError as exc:
        print(f"[warn] 立即启动失败：{exc}（下次登录会启动）")


HANDLERS = {
    "darwin": (darwin_target, darwin_content, darwin_apply),
    "linux": (linux_target, linux_content, linux_apply),
    "win32": (windows_target, windows_content, windows_apply),
}


def main() -> None:
    fix_stdio()
    parser = argparse.ArgumentParser(description="任务看板开机自启管理（macOS / Linux / Windows）")
    parser.add_argument("--print", action="store_true", help="只打印将生成的配置，不写入")
    parser.add_argument("--uninstall", action="store_true", help="卸载开机自启")
    parser.add_argument("--platform", choices=sorted(PLATFORMS), default=sys.platform,
                        help="强制指定平台，默认自动检测")
    args = parser.parse_args()

    platform = args.platform
    if platform not in HANDLERS:
        print(f"[error] 不支持的平台：{platform}", file=sys.stderr)
        sys.exit(1)
    if not SCRIPT.exists():
        print(f"[error] 找不到 {SCRIPT}", file=sys.stderr)
        sys.exit(1)

    target_fn, content_fn, apply_fn = HANDLERS[platform]
    target = target_fn()

    if args.print:
        print(f"# 平台：{PLATFORMS[platform]}")
        print(f"# 目标文件：{target}")
        print(content_fn())
        return

    if args.uninstall:
        if not target.exists():
            print(f"[info] 未安装：{target}")
            return
        apply_fn(target, install=False)
        target.unlink()
        print(f"[ok] 已卸载：{target}")
        return

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    existed = target.exists()
    target.write_text(content_fn(), encoding="utf-8")
    print(f"[ok] {'已更新' if existed else '已写入'}：{target}")
    apply_fn(target, install=True)


if __name__ == "__main__":
    main()
