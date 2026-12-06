#!/usr/bin/env python3
"""
task-board 本地服务 —— 纯 Python 标准库，零第三方依赖。

接口：
  GET  /              看板页面
  GET  /api/tasks     读取任务数据
  PUT  /api/tasks     保存任务数据（整体覆盖，原子写入）
  GET  /api/health    健康检查

只绑定 127.0.0.1，不对外网暴露。
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import webbrowser
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
SKILL_DIR = BASE_DIR.parent

def find_index_file() -> Path:
    """兼容两种目录布局：skill 版 assets/index.html 与扁平版同级 index.html。"""
    candidates = [
        SKILL_DIR / "assets" / "index.html",
        BASE_DIR / "assets" / "index.html",
        BASE_DIR / "index.html",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]

INDEX_FILE = find_index_file()
DEFAULT_DATA_FILE = Path.home() / ".task-board" / "tasks.json"

def fix_stdio() -> None:
    """Windows 控制台默认 GBK，强制 UTF-8 避免中文与 emoji 输出报错。"""
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def local_now() -> datetime:
    """使用系统本地时区，自动跟随夏令时。"""
    return datetime.now().astimezone()


def now_iso() -> str:
    return local_now().isoformat(timespec="seconds")


def period_info(recurrence: str, today: date) -> tuple[str, str]:
    """根据周期类型返回 (周期标识, 周期起始日)。"""
    if recurrence == "daily":
        return today.isoformat(), today.isoformat()
    if recurrence == "weekly":
        start = today - timedelta(days=today.weekday())
        return start.isoformat(), start.isoformat()
    if recurrence == "monthly":
        start = today.replace(day=1)
        return today.strftime("%Y-%m"), start.isoformat()
    return "", ""


def roll_recurring(data: dict) -> bool:
    """
    周期任务滚动：进入新周期时，把上期进度归档到 history，
    本周期进度归零、开始日更新为当前周期起始日。
    返回是否有变更（有变更则调用方写回文件）。
    """
    today = local_now().date()
    changed = False
    for task in data.get("tasks", []):
        rec = task.get("recurrence", "none")
        if not rec or rec == "none":
            continue
        key, start = period_info(rec, today)
        if not key:
            continue
        if not task.get("period"):
            task["period"] = key
            changed = True
        elif task["period"] != key:
            history = task.setdefault("history", [])
            history.append({
                "period": task["period"],
                "progress": task.get("progress", 0),
                "rolled_at": now_iso(),
            })
            task["history"] = history[-20:]  # 只保留最近 20 期
            task["progress"] = 0
            task["period"] = key
            task["start_date"] = start
            changed = True
    return changed


def empty_data() -> dict:
    """首次启动时的空数据结构，不预置任何任务。"""
    return {"updated_at": now_iso(), "tasks": []}


def load_data(path: Path) -> dict:
    if not path.exists():
        data = empty_data()
        save_data(path, data)
        return data
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
            raise ValueError("数据结构缺少 tasks 数组")
        if roll_recurring(data):
            save_data(path, data)
        return data
    except Exception as exc:
        print(f"[warn] 读取 {path} 失败：{exc}，本次使用空数据", file=sys.stderr)
        return {"updated_at": now_iso(), "tasks": []}


def save_data(path: Path, data: dict) -> None:
    """先写临时文件再原子替换，避免中途崩溃损坏数据。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class BoardHandler(BaseHTTPRequestHandler):
    server_version = "TaskBoard/1.0"
    data_file: Path = DEFAULT_DATA_FILE

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            if not INDEX_FILE.exists():
                self._send_json(500, {"ok": False, "error": "缺少 index.html"})
                return
            self._send_bytes(200, INDEX_FILE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/tasks":
            self._send_json(200, {"ok": True, "data": load_data(self.data_file)})
        elif path == "/api/health":
            self._send_json(200, {"ok": True, "time": now_iso()})
        else:
            self._send_json(404, {"ok": False, "error": "Not Found"})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if path != "/api/tasks":
            self._send_json(404, {"ok": False, "error": "Not Found"})
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            tasks = payload.get("tasks")
            if not isinstance(tasks, list):
                raise ValueError("tasks 必须是数组")
            data = {"updated_at": now_iso(), "tasks": tasks}
            roll_recurring(data)
            save_data(self.data_file, data)
            self._send_json(200, {
                "ok": True,
                "updated_at": data["updated_at"],
                "tasks": data["tasks"],
            })
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": str(exc)})

    def log_message(self, fmt: str, *args) -> None:
        # 静默访问日志，避免日志文件无限增长
        pass


def port_in_use(host: str, port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def main() -> None:
    fix_stdio()
    parser = argparse.ArgumentParser(description="任务看板本地服务")
    parser.add_argument("--port", type=int, default=8765, help="监听端口，默认 8765")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_FILE, help="任务数据 JSON 路径")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}/"
    if port_in_use(args.host, args.port):
        print(f"[info] 服务已在运行：{url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    BoardHandler.data_file = args.data.resolve()
    load_data(BoardHandler.data_file)
    httpd = ThreadingHTTPServer((args.host, args.port), BoardHandler)
    print(f"[info] 任务看板已启动：{url}")
    print(f"[info] 数据文件：{BoardHandler.data_file}")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[info] 已停止")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
