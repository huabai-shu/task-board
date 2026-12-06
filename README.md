# Task Board

一个本地任务看板：把任务信息结构化存到 JSON，用浏览器直观展示进度，支持每天 / 每周 / 每月的周期任务，可导出 CSV 给同事协作。

**纯 Python 标准库，零第三方依赖；macOS / Linux / Windows 三个系统都能用。**

## 特性

- 任务字段：名称、优先级（P0/P1/P2）、开始日期、完成进度、交付物、备注
- 周期任务：每天 / 每周 / 每月自动滚动，上期进度归档到历史，看板不堆积旧实例
- 双视图：默认简洁视图，一键切详细视图（完整筛选、统计卡、备注）
- 导出：CSV（UTF-8 BOM，Excel 直接打开）、Markdown、JSON
- 本地服务只绑 `127.0.0.1`，数据落盘不联网
- 可作为 WorkBuddy skill 使用：一句话就能把任务写进清单

## 快速开始

### 1. 安装

把本目录放到 WorkBuddy 的用户级 skill 目录：

```bash
# macOS / Linux
mkdir -p ~/.workbuddy/skills
cp -R task-board ~/.workbuddy/skills/

# Windows（PowerShell）
New-Item -ItemType Directory -Force "$HOME\.workbuddy\skills" | Out-Null
Copy-Item -Recurse task-board "$HOME\.workbuddy\skills\"
```

不作为 skill 用也没问题——直接双击 `assets/index.html` 即可，此时数据存在浏览器本地存储里。

### 2. 打开看板

```bash
python3 scripts/server.py          # Windows 用 python
```

服务监听 `http://127.0.0.1:8765/`，自动打开系统默认浏览器。若服务已在运行，会直接打开页面而不重复启动。

### 3. 配置开机自启（可选）

```bash
python3 scripts/install.py             # 安装，自动识别当前系统
python3 scripts/install.py --print     # 预览配置，不写入
python3 scripts/install.py --uninstall # 卸载
```

| 系统 | 机制 | 配置文件位置 |
|---|---|---|
| macOS | LaunchAgent | `~/Library/LaunchAgents/com.workbuddy.taskboard.plist` |
| Linux | systemd user | `~/.config/systemd/user/com.workbuddy.taskboard.service` |
| Windows | 启动文件夹 VBS | `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\com.workbuddy.taskboard.vbs` |

用 `--platform darwin` / `linux` / `win32` 可强制按指定平台生成配置，方便排查。

## 命令行

```bash
python3 scripts/task_cli.py add --name "任务名称" --priority P0 \
  --date 2026-01-01 --deliverable "交付物" --recurrence weekly --note "备注"

python3 scripts/task_cli.py list                 # 人类可读
python3 scripts/task_cli.py list --json          # 结构化输出
python3 scripts/task_cli.py list --recurring     # 只看周期任务

python3 scripts/task_cli.py update T-YYYYMMDD-001 --progress 60
python3 scripts/task_cli.py done T-YYYYMMDD-001
python3 scripts/task_cli.py delete T-YYYYMMDD-001

python3 scripts/task_cli.py export --format csv --output ./任务清单.csv
python3 scripts/task_cli.py export --format md
python3 scripts/task_cli.py export --format json
```

字段缺省规则：优先级未指定 → P1；日期未指定 → 今天；进度未指定 → 0；周期未指定 → 一次性。

排序规则：**周期任务永远排在一次性任务前面**，组内按 P0 → P1 → P2、再按开始日期。

## 作为 WorkBuddy skill 使用

装好后，在对话里直接说人话即可，不用手动填表：

> 加个任务：下周一前完成季度复盘，P0，交付物是复盘报告

> 记一下：每天检查服务状态

> 把季度复盘进度改成 60%

> 导出 CSV 给同事

skill 会从自然语言里提取字段，调用命令行写入，并回一条带任务 ID 的确认。

## 数据

数据文件：`~/.workbuddy/task-board/tasks.json`（Windows 为 `%USERPROFILE%\.workbuddy\task-board\tasks.json`）。文件不存在时自动创建空白清单，不预置任何示例任务。

```json
{
  "updated_at": "2026-01-01T09:00:00+08:00",
  "tasks": [
    {
      "id": "T-20260101-001",
      "name": "任务名称",
      "priority": "P0",
      "start_date": "2026-01-01",
      "progress": 30,
      "deliverable": "交付物",
      "note": "备注",
      "recurrence": "weekly",
      "period": "2025-12-29",
      "history": []
    }
  ]
}
```

时间按**系统本地时区**计算（自动跟随夏令时），周期任务的日 / 周 / 月以本地日历为准。CLI 与浏览器页面共用同一个 JSON，写入采用临时文件 + 原子替换，避免中途崩溃损坏数据。

## 周期任务机制

周期任务不复制出新实例，而是单任务自动滚动：进入新周期时，上期进度归档到 `history`，本周期进度归零、开始日更新为周期起始日。`history` 保留最近 20 期。

| 周期 | 标识格式 | 重置时机 |
|---|---|---|
| `daily` | `YYYY-MM-DD` | 每天 |
| `weekly` | 本周一 `YYYY-MM-DD` | 每周一 |
| `monthly` | `YYYY-MM` | 每月 1 号 |

## 目录结构

```
task-board/
├── SKILL.md              # WorkBuddy skill 说明
├── README.md
├── LICENSE               # MIT
├── scripts/
│   ├── server.py         # 本地 HTTP 服务与周期滚动逻辑
│   ├── task_cli.py       # 命令行入口
│   └── install.py        # 三平台开机自启管理
└── assets/
    └── index.html        # 看板页面（双击也能用）
```

要求 Python 3.9+，无需 pip 安装任何包。

## 许可证

MIT — 见 [LICENSE](LICENSE)。
