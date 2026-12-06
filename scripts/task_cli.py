#!/usr/bin/env python3
"""
任务看板命令行入口 —— 供 AI / 脚本结构化写入、查询、导出任务。

直接读写 ~/.workbuddy/task-board/tasks.json，不依赖浏览器服务是否运行。
所有命令默认输出人类可读文本，加 --json 输出机器可解析的 JSON。

示例：
  task_cli.py add --name "任务名称" --priority P0 --deliverable "交付物" --recurrence weekly
  task_cli.py list --json
  task_cli.py update T-YYYYMMDD-001 --progress 80
  task_cli.py done T-YYYYMMDD-001
  task_cli.py delete T-YYYYMMDD-001
  task_cli.py export --format csv --output ~/Desktop/任务清单.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import (DEFAULT_DATA_FILE, fix_stdio, load_data, local_now, period_info,  # noqa: E402
                    roll_recurring, save_data)  # noqa: E402

REC_LABELS = {"daily": "每天", "weekly": "每周", "monthly": "每月"}
PRIORITIES = ("P0", "P1", "P2")


def today_str() -> str:
    return local_now().date().isoformat()


def next_id(tasks: list[dict]) -> str:
    prefix = f"T-{local_now().strftime('%Y%m%d')}-"
    nums = [int(t["id"].split("-")[-1]) for t in tasks
            if isinstance(t.get("id"), str) and t["id"].startswith(prefix) and t["id"].split("-")[-1].isdigit()]
    return f"{prefix}{max(nums, default=0) + 1:03d}"


def find_task(tasks: list[dict], task_id: str) -> dict | None:
    return next((t for t in tasks if t.get("id") == task_id), None)


def print_task(t: dict) -> None:
    rec = REC_LABELS.get(t.get("recurrence", "none"), "一次性")
    print(f"  {t['id']}  [{t.get('priority','P2')}]  {t.get('name','')}")
    print(f"     进度 {t.get('progress',0)}%  |  {rec}  |  周期 {t.get('period','—')}  |  开始 {t.get('start_date','—')}")
    print(f"     交付物：{t.get('deliverable','—')}")


def cmd_add(args: argparse.Namespace) -> None:
    if args.progress < 0 or args.progress > 100:
        print("错误：progress 必须在 0-100 之间", file=sys.stderr)
        sys.exit(1)
    if args.recurrence != "none" and args.recurrence not in REC_LABELS:
        print("错误：recurrence 只能是 daily / weekly / monthly / none", file=sys.stderr)
        sys.exit(1)
    data = load_data(DEFAULT_DATA_FILE)
    task = {
        "id": next_id(data["tasks"]),
        "name": args.name,
        "priority": args.priority,
        "start_date": args.date or today_str(),
        "progress": args.progress,
        "deliverable": args.deliverable,
        "note": args.note,
        "recurrence": args.recurrence,
        "period": "",
        "history": [],
    }
    if args.recurrence == "none":
        task.pop("recurrence")
        task.pop("period")
        task.pop("history")
    data["tasks"].append(task)
    roll_recurring(data)
    save_data(DEFAULT_DATA_FILE, data)
    if args.json:
        print(json.dumps({"ok": True, "task": task}, ensure_ascii=False))
    else:
        print(f"✅ 已添加：{task['id']}")
        print_task(task)


def cmd_list(args: argparse.Namespace) -> None:
    data = load_data(DEFAULT_DATA_FILE)
    rank = {"P0": 0, "P1": 1, "P2": 2}
    tasks = sorted(data["tasks"], key=lambda t: (
        0 if t.get("recurrence", "none") != "none" else 1,  # 周期任务优先
        rank.get(t.get("priority", "P2"), 9),
        t.get("start_date", ""),
    ))
    if args.priority:
        tasks = [t for t in tasks if t.get("priority") == args.priority]
    if args.recurring:
        tasks = [t for t in tasks if t.get("recurrence", "none") != "none"]
    if args.json:
        print(json.dumps({"ok": True, "count": len(tasks), "tasks": tasks}, ensure_ascii=False, indent=2))
        return
    print(f"共 {len(tasks)} 项任务：")
    for t in tasks:
        print_task(t)


def cmd_update(args: argparse.Namespace) -> None:
    data = load_data(DEFAULT_DATA_FILE)
    task = find_task(data["tasks"], args.id)
    if not task:
        print(f"错误：找不到任务 {args.id}", file=sys.stderr)
        sys.exit(1)
    changes = {}
    for key in ("name", "priority", "date", "progress", "deliverable", "note", "recurrence"):
        val = getattr(args, key)
        if val is None:
            continue
        field = "start_date" if key == "date" else key
        if key == "progress" and (val < 0 or val > 100):
            print("错误：progress 必须在 0-100 之间", file=sys.stderr)
            sys.exit(1)
        if key == "recurrence" and val != "none" and val not in REC_LABELS:
            print("错误：recurrence 只能是 daily / weekly / monthly / none", file=sys.stderr)
            sys.exit(1)
        changes[field] = val
        task[field] = val
    if "recurrence" in changes and changes["recurrence"] == "none":
        task.pop("recurrence", None)
        task.pop("period", None)
        task.pop("history", None)
    if "recurrence" in changes and changes["recurrence"] != "none":
        task.setdefault("period", "")
        task.setdefault("history", [])
    roll_recurring(data)
    save_data(DEFAULT_DATA_FILE, data)
    if args.json:
        print(json.dumps({"ok": True, "task": task}, ensure_ascii=False))
    else:
        print(f"✅ 已更新 {args.id}：{', '.join(changes) if changes else '无变更'}")
        print_task(task)


def cmd_done(args: argparse.Namespace) -> None:
    data = load_data(DEFAULT_DATA_FILE)
    task = find_task(data["tasks"], args.id)
    if not task:
        print(f"错误：找不到任务 {args.id}", file=sys.stderr)
        sys.exit(1)
    task["progress"] = 100
    save_data(DEFAULT_DATA_FILE, data)
    if args.json:
        print(json.dumps({"ok": True, "task": task}, ensure_ascii=False))
    else:
        print(f"✅ 已完成 {args.id}")
        print_task(task)


def cmd_delete(args: argparse.Namespace) -> None:
    data = load_data(DEFAULT_DATA_FILE)
    before = len(data["tasks"])
    data["tasks"] = [t for t in data["tasks"] if t.get("id") != args.id]
    if len(data["tasks"]) == before:
        print(f"错误：找不到任务 {args.id}", file=sys.stderr)
        sys.exit(1)
    save_data(DEFAULT_DATA_FILE, data)
    print(json.dumps({"ok": True, "deleted": args.id}, ensure_ascii=False) if args.json else f"🗑️ 已删除 {args.id}")


def cmd_export(args: argparse.Namespace) -> None:
    data = load_data(DEFAULT_DATA_FILE)
    tasks = data["tasks"]
    out = Path(args.output).expanduser() if args.output else None
    if args.format == "json":
        text = json.dumps(data, ensure_ascii=False, indent=2)
        suffix = ".json"
    elif args.format == "md":
        lines = ["| 任务名称 | 优先级 | 开始日期 | 进度 | 重复周期 | 交付物 |", "|---|---|---|---|---|---|"]
        for t in tasks:
            lines.append(f"| {t.get('name','')} | {t.get('priority','P2')} | {t.get('start_date','—')} | "
                         f"{t.get('progress',0)}% | {REC_LABELS.get(t.get('recurrence','none'),'一次性')} | {t.get('deliverable','—')} |")
        text = "\n".join(lines)
        suffix = ".md"
    else:
        import io
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["任务名称", "优先级", "开始日期", "完成进度", "交付物", "备注", "重复周期", "当前周期"])
        for t in tasks:
            writer.writerow([t.get("name", ""), t.get("priority", "P2"), t.get("start_date", ""),
                             f"{t.get('progress',0)}%", t.get("deliverable", ""), t.get("note", ""),
                             REC_LABELS.get(t.get("recurrence", "none"), "一次性"), t.get("period", "")])
        text = "\ufeff" + buf.getvalue()  # BOM 兼容 Excel
        suffix = ".csv"
    if out:
        if out.suffix == "":
            out = out.with_suffix(suffix)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"✅ 已导出 {len(tasks)} 项任务到 {out}")
    else:
        print(text)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="任务看板命令行入口")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="新增任务")
    a.add_argument("--name", required=True, help="任务名称")
    a.add_argument("--priority", choices=PRIORITIES, default="P1")
    a.add_argument("--date", help="开始日期 YYYY-MM-DD，默认今天")
    a.add_argument("--progress", type=int, default=0, help="0-100，默认 0")
    a.add_argument("--deliverable", default="", help="交付物")
    a.add_argument("--note", default="", help="备注")
    a.add_argument("--recurrence", choices=["none", "daily", "weekly", "monthly"], default="none", help="重复周期")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_add)

    l = sub.add_parser("list", help="列出任务")
    l.add_argument("--priority", choices=PRIORITIES)
    l.add_argument("--recurring", action="store_true", help="只看周期任务")
    l.add_argument("--json", action="store_true")
    l.set_defaults(func=cmd_list)

    u = sub.add_parser("update", help="更新任务字段")
    u.add_argument("id", help="任务 ID，如 T-YYYYMMDD-001")
    u.add_argument("--name")
    u.add_argument("--priority", choices=PRIORITIES)
    u.add_argument("--date", dest="date", help="开始日期 YYYY-MM-DD")
    u.add_argument("--progress", type=int)
    u.add_argument("--deliverable")
    u.add_argument("--note")
    u.add_argument("--recurrence", choices=["none", "daily", "weekly", "monthly"])
    u.add_argument("--json", action="store_true")
    u.set_defaults(func=cmd_update)

    d = sub.add_parser("done", help="标记任务完成（进度 100%）")
    d.add_argument("id")
    d.add_argument("--json", action="store_true")
    d.set_defaults(func=cmd_done)

    x = sub.add_parser("delete", help="删除任务")
    x.add_argument("id")
    x.add_argument("--json", action="store_true")
    x.set_defaults(func=cmd_delete)

    e = sub.add_parser("export", help="导出任务清单")
    e.add_argument("--format", choices=["csv", "md", "json"], default="csv")
    e.add_argument("--output", help="输出文件路径，不填则打印到终端")
    e.set_defaults(func=cmd_export)
    return p


if __name__ == "__main__":
    fix_stdio()
    args = build_parser().parse_args()
    args.func(args)
