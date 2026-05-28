# 🐟 渔夫日记 · Fisherman's Diary

> *"Track what you're really earning while you're 'working'."*
> *「记录你上班时真正赚到的每一分钱。」*

A lightweight Windows desktop widget that quantifies your **slacking income** — the money you earn while your keyboard and mouse are idle.

一款 Windows 桌面悬浮窗小工具，量化你的**鱼塘收入**——键盘鼠标停摆时，你仍然在赚的钱。

---

## 🎯 Use Cases · 使用场景

| Scenario · 场景 | How It Helps · 价值 |
|---|---|
| **上班鱼塘 · Slacking at work** | 实时展示「鱼塘收入」——你发呆、喝咖啡、刷手机时工资照拿，量化你的"带薪空闲时间" |
| **远程办公自控 · Remote work self-discipline** | 空闲检测提醒你多久没碰键盘了，帮你保持节奏感 |
| **自由职业计时 · Freelancer time billing** | 记录每日有效工作时长，辅助按小时计费的报价参考 |
| **鱼塘卷王竞赛 · Friendly competition** | 和同事比比谁的"鱼塘产值"更高，数据说话 |
| **效率审计 · Productivity audit** | 每日/每周报表揭示你的真实工作时间占比，自省利器 |

---

## 💎 Value Proposition · 核心价值

| 维度 | 价值 |
|------|------|
| **金钱量化** | 把"鱼塘时间"换算成"鱼塘收入"，让抽象的时间变成看得见的数字 |
| **被动追踪** | 零输入、零操作，开机后台静默运行，自动记录每一秒 |
| **隐私本地** | 所有数据存于 `%LOCALAPPDATA%\FishermanDiary\`，绝不上传 |
| **极简交互** | 280×470 悬浮窗，始终置顶，不干扰任何工作流 |
| **免安装** | 单一 EXE 文件，双击即用，无需 Python 环境 |
| **开机自启** | 支持一键添加开机启动，真正做到"零感知" |

---

## 📸 Screenshot · 截图

```
┌──────────────────────┐
│     🐟 渔夫日记  ☀ ─ ✕│
│  ████████████░░ 62%    │
│  ¥498 / ¥800           │
│  ┌──────────────────┐  │
│  │ 🐟 今日鱼塘收入  │  │
│  │  ¥186.00         │  │
│  │  01:51:36 带薪鱼塘│  │
│  └──────────────────┘  │
│  ⏱ 上班收入  ¥498.00 │
│  🖱 工作付出  ¥312.00 │
│  [ 📊 报表 ] [ ⚙ 设置 ] │
└──────────────────────┘
```

---

## 🚀 Quick Start · 快速开始

### Option A: Portable EXE · 便携版（推荐）

```bash
# Download FishermanDiary.exe and double-click
# 下载 FishermanDiary.exe，双击运行
```

### Option B: Run from Source · 源码运行

```bash
git clone https://github.com/YOUR_USERNAME/fisherman-diary.git
cd fisherman-diary
pip install pywebview
python fisherman.py
```

### Option C: Installer · 安装程序

```bash
# Run install.bat as Administrator
# 以管理员身份运行 install.bat
# → Copies to %APPDATA%\FishermanDiary
# → Creates desktop shortcut
# → Optional: add to startup
```

---

## ⚙️ Configuration · 参数设置

| Parameter · 参数 | Default · 默认值 | Description · 说明 |
|---|---|---|
| `hourly_rate` | ¥100/hour | Your hourly wage · 你的时薪 |
| `max_hours` | 8 hours | Daily work hour cap · 每日工作时长上限 |
| `idle_threshold` | 30 min | Idle detection timeout · 空闲判定阈值 |

> 💡 **Tip**: Set `hourly_rate` to your real hourly wage for accurate tracking. The "slack income" = `hourly_rate × idle_hours`.
> **提示**：将时薪设为你真实的时薪，鱼塘收入 = 时薪 × 空闲时长。

---

## 🧠 How It Works · 工作原理

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Windows    │────▶│ Idle seconds │────▶│ DataManager │
│  LastInput  │     │  (every sec) │     │  (JSON)     │
└─────────────┘     └──────────────┘     └─────────────┘
                                                 │
                    ┌──────────────┐              │
                    │  pywebview   │◀─────────────┘
                    │  (HTML/JS)   │
                    └──────────────┘
```

1. **Idle Detection** · 空闲检测：Windows `GetLastInputInfo` API 每秒轮询键盘/鼠标最后输入时间
2. **Dual Timer** · 双计时器：`work_seconds`（总上班时间）与 `active_seconds`（有效操作时间）并行计数
3. **Slack Income = (work_seconds - active_seconds) × hourly_rate / 3600** · 鱼塘收入公式
4. **Local JSON Storage** · 本地 JSON 存储：跨日自动归档历史，每周生成周报

---

## 🛠 Tech Stack · 技术栈

| Layer · 层 | Technology · 技术 |
|---|---|
| UI | HTML5 + CSS3 + vanilla JavaScript (pywebview) |
| Backend | Python 3 (single file, zero framework) |
| Desktop Bridge | [pywebview](https://github.com/r0x0r/pywebview) |
| Idle Detection | Windows `user32.dll` via `ctypes` |
| Packaging | PyInstaller → standalone `.exe` |
| Data Storage | Local JSON (`%LOCALAPPDATA%\FishermanDiary\data.json`) |

---

## 📂 Project Structure · 项目结构

```
渔夫日记/
├── fisherman.py          # Main application · 主程序（Python + HTML + CSS + JS 一体化）
├── FishermanDiary.exe    # Compiled executable · 编译后可执行文件
├── fisherman.bat         # Quick launcher · 快速启动脚本
├── install.bat           # Installer · 安装程序（复制到 AppData + 开机启动）
└── README.md             # You are here · 你在这里
```

> **Note**: `fisherman.py` is a self-contained single file — all UI (HTML/CSS/JS) is embedded as a Python string for zero-dependency distribution.
> **注意**：`fisherman.py` 是单文件应用——所有 UI 代码内嵌为 Python 字符串，实现零依赖分发。

---

## ✨ New in v2.0

| 特性 | 说明 |
|---|---|
| 🌗 **深色/浅色主题** | 一键切换，偏好持久保存 |
| 📥 **最小化按钮** | 标题栏支持最小化到任务栏 |
| ❌ **退出按钮** | 安全退出并自动保存数据 |
| 🛡 **原子写入** | 强制关闭不再损坏数据文件 |
| 📁 **便携数据** | 数据保存在 EXE 同目录 `data/` 下，U 盘即插即用 |

## 📊 Data Privacy · 数据隐私

- ✅ **100% offline** — no network requests, no telemetry
- ✅ **Local storage only** — all data in `{EXE_DIR}/data/data.json` (便携模式下)
- ✅ **Open source** — audit every line yourself
- ✅ **Portable** — copy the EXE anywhere, data stays with you

---

## 🔄 Version History · 版本记录

| Version | Date | Changes |
|---------|------|---------|
| v1.0 | 2026-05-23 | Initial release · 初始版本 |
| v2.1 | 2026-05-28 | 鱼塘改名 + 小鱼应用图标 + 30秒定期自动保存 |

---

## 📄 License

MIT License — feel free to use, modify, and share.

---

*Made with 🐟 by [Stan] · 用 🐟 制作*
