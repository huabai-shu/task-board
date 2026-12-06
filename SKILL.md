---
name: task-board
description: 本地任务看板的创建、查看、更新、导出与开机自启配置。当用户要记录/新增任务、查看任务清单或进度、更新任务进度、导出任务清单给同事、打开任务看板，或说"加个任务""记一下""任务清单""看板"时使用。支持任务名称、优先级、开始日期、完成进度、交付物，以及每天/每周/每月的周期任务。
agent_created: true
---

# 任务看板（task-board）

把任务信息结构化落盘到本地 JSON，并通过浏览器看板直观展示进度。纯 Python 标准库，零第三方依赖，数据可导出 CSV 给同事协助。**支持 macOS / Linux / Windows 三个系统。**

## 环境约定

- 命令示例中的 `python3`，在 Windows 上改为 `python`（或使用解释器的绝对路径）。
- 数据文件统一放在用户主目录：`~/.workbuddy/task-board/tasks.json`；Windows 对应 `%USERPROFILE%\.workbuddy\task-board\tasks.json`。文件不存在时自动创建空白清单。
- 时间按**系统本地时区**计算（自动跟随夏令时），周期任务的日 / 周 / 月以本地日历为准。

## 核心工作流

### 1. 填入任务信息（最常用）

当用户说「加个任务」「帮我记一下」「记录一个任务」或给出任务描述时，**从用户话语中提取字段，直接调用 `scripts/task_cli.py add`**，不要反问、不要手写 JSON。

```bash
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py add \
  --name "任务名称" \
  --priority P0 \
  --date YYYY-MM-DD \
  --progress 0 \
  --deliverable "交付物" \
  --recurrence weekly \
  --note "备注"
```

字段提取规则：

| 字段 | 参数 | 提取规则 |
|---|---|---|
| 任务名称 | `--name` | 必填。用户未明确给出时，从其描述中概括一个简短名称 |
| 优先级 | `--priority` | `P0` 紧急 / `P1` 重要 / `P2` 普通。用户说「紧急、急、最高」→ P0；「一般、普通、不着急」→ P2；未提及 → P1 |
| 开始日期 | `--date` | `YYYY-MM-DD`。未提及 → 今天 |
| 完成进度 | `--progress` | 0-100。未提及 → 0 |
| 交付物 | `--deliverable` | 用户说「产出、交付、给我、输出」时提取；未提及 → 留空 |
| 重复周期 | `--recurrence` | 「每天/日常」→ `daily`；「每周/周常」→ `weekly`；「每月/月度」→ `monthly`；未提及 → `none` |
| 备注 | `--note` | 补充说明、约束条件、边界要求 |

一次给出多个任务时，逐条调用 `add`，最后汇总一条确认消息（任务 ID + 名称）。

### 2. 查看任务

```bash
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py list              # 人类可读
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py list --json       # 结构化，便于解析
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py list --recurring  # 只看周期任务
```

### 3. 更新进度 / 标记完成

```bash
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py update T-YYYYMMDD-001 --progress 60
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py done T-YYYYMMDD-001
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py delete T-YYYYMMDD-001
```

用户未给任务 ID 时，先 `list --json` 按名称定位，再执行更新。删除操作需用户明确确认。

任务排序规则：**周期任务永远排在一次性任务前面**，组内再按优先级（P0→P1→P2）和开始日期排。看板与 `list` 命令都遵循此规则。

### 4. 导出给同事

```bash
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py export --format csv --output ~/Desktop/任务清单.csv
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py export --format md
python3 ~/.workbuddy/skills/task-board/scripts/task_cli.py export --format json
```

CSV 带 UTF-8 BOM，Excel 直接打开不乱码。

### 5. 打开看板

```bash
python3 ~/.workbuddy/skills/task-board/scripts/server.py
```

服务监听 `127.0.0.1:8765`，自动打开系统默认浏览器。若服务已在运行，会直接打开页面而不重复启动。页面默认简洁视图，右上角可切详细视图。

### 6. 配置开机自启（自动识别 macOS / Linux / Windows）

```bash
python3 ~/.workbuddy/skills/task-board/scripts/install.py             # 安装（按当前系统）
python3 ~/.workbuddy/skills/task-board/scripts/install.py --print     # 预览将生成的配置，不写入
python3 ~/.workbuddy/skills/task-board/scripts/install.py --uninstall # 卸载
python3 ~/.workbuddy/skills/task-board/scripts/install.py --platform win32 --print  # 强制按某平台预览
```

| 系统 | 机制 | 配置文件位置 |
|---|---|---|
| macOS | LaunchAgent | `~/Library/LaunchAgents/com.workbuddy.taskboard.plist` |
| Linux | systemd user | `~/.config/systemd/user/com.workbuddy.taskboard.service` |
| Windows | 启动文件夹 | `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\com.workbuddy.taskboard.vbs` |

安装后每次登录自动打开看板。立即生效命令：

- macOS：`launchctl load ~/Library/LaunchAgents/com.workbuddy.taskboard.plist`
- Linux：`systemctl --user daemon-reload && systemctl --user enable --now com.workbuddy.taskboard.service`
- Windows：安装时会用 `pythonw.exe` 立即启动一次，无控制台窗口

Linux 若未检测到 `systemctl`，配置仍会写入并打印手动启用命令；若使用 `file://` 双击打开页面，数据存在浏览器本地，不依赖服务。

## 周期任务机制

周期任务不生成重复实例，而是**单任务自动滚动**：进入新周期时，上期进度归档到 `history`（含 period / progress / rolled_at），本周期进度归零、开始日更新为周期起始日。`history` 保留最近 20 期。

| 周期 | 标识格式 | 重置时机 |
|---|---|---|
| `daily` | `YYYY-MM-DD` | 每天 |
| `weekly` | 本周一 `YYYY-MM-DD` | 每周一 |
| `monthly` | `YYYY-MM` | 每月 1 号 |

滚动逻辑在 `server.py` 的 `roll_recurring()`，读取和保存任务时都会触发。浏览器端 `file://` 模式有等价实现。

## 文件说明

- `scripts/task_cli.py` — 命令行入口：add / list / update / done / delete / export
- `scripts/server.py` — 本地 HTTP 服务与周期滚动逻辑
- `scripts/install.py` — 三平台开机自启安装 / 卸载（macOS / Linux / Windows）
- `assets/index.html` — 看板页面（简洁/详细双视图，支持勾选导出）

## 注意事项

- 所有脚本仅依赖 Python 标准库，Python 3.9+ 可用。
- 任务 ID 格式 `T-YYYYMMDD-NNN`，由 CLI 自动生成。
- 任务数据可由 CLI 和浏览器页面共同修改；两者都写入同一 JSON，避免同时批量操作。
- 导入他人数据：直接替换数据文件，字段结构参照 `list --json` 输出。
- Windows 上若中文输出乱码，在终端先执行 `chcp 65001`；推荐 Windows Terminal 或 PowerShell 7。
