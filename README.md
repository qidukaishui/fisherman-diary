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
| **极简交互** | 320×490 悬浮窗，始终置顶，不干扰任何工作流 |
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
# Download FishermanDiary_v2.6.exe and double-click
# 下载 FishermanDiary_v2.6.exe，双击运行
```

### Option B: Run from Source · 源码运行

```bash
git clone https://github.com/qidukaishui/fisherman-diary.git
cd fisherman-diary
pip install pywebview
python fisherman_v2.6.py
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
| `theme` | dark | UI theme: dark / light · 深色/浅色主题 |
| `auto_start` | on | Launch at Windows startup · 开机自启 |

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
├── fisherman_v2.6.py       # Latest source (v2.6) · 最新源码
├── fisherman.py            # v2.5 source · v2.5 源码
├── FishermanDiary_v2.6.exe # v2.6 executable · v2.6 可执行文件
├── FishermanDiary.exe      # v2.5 executable · v2.5 可执行文件
├── goldfish.ico            # App icon (v2.6) · 小金鱼图标
├── fish.ico                # App icon (v2.1) · 旧版小鱼图标
├── fisherman.bat           # Quick launcher · 快速启动脚本
├── install.bat             # Installer · 安装程序（复制到 AppData + 开机启动）
├── tests/                  # Unit tests · 单元测试
├── RELEASE_NOTES.md        # Release notes · 发布说明
└── README.md               # You are here · 你在这里
```

> **Note**: `fisherman_v2.6.py` is a self-contained single file — all UI (HTML/CSS/JS) is embedded as a Python string for zero-dependency distribution.
> **注意**：`fisherman_v2.6.py` 是单文件应用——所有 UI 代码内嵌为 Python 字符串，实现零依赖分发。

---

## ✨ What's New in v2.5

| 特性 | 说明 |
|---|---|
| 🖥 **加宽窗口** | 320×490 悬浮窗，报表更舒展，字体更整齐 |
| 🎨 **字体优化** | 明细数据统一网格布局，数字对齐，告别大小不一 |
| 🚀 **开机自启** | 设置面板一键添加/移除 Windows 开机启动 |
| 📊 **多维报表** | 当周/当月/近7日明细——工作时长、付出工时、离开次数、鱼塘金额 |
| 📈 **离开统计** | 智能状态机检测离开次数与离开时长，分别独立统计 |
| 🌗 **深色/浅色主题** | 一键切换，偏好持久保存 |
| 📥 **最小化** | 标题栏最小化到任务栏，图标为小鱼 logo |
| ❌ **安全退出** | 退出按钮自动保存，原子写入防数据损坏 |
| 📁 **便携数据** | 数据保存在 EXE 同目录 `data/` 下，即拷即用 |

## 🚀 What's New in v2.6

| 特性 | 说明 |
|---|---|
| 🛠 **报表修复** | 报表改为全窗口覆盖式布局，修复一周以上数据时关闭按钮/明细行被裁切的问题 |
| 📋 **明细优化** | 近7日明细表头固定、内容区滚动、单行显示；星期显示中文，今日高亮修正时区问题 |
| 🚶 **离开上墙** | 主界面新增「离开 N 次」徽标，离开情况一眼可见 |
| 🎨 **UI 打磨** | 当周/当月并排卡片、自启开关控件、标题栏与间距全面优化（双主题保留） |
| 🐠 **小金鱼图标** | 全新金色小鱼图标，任务栏/Alt+Tab 一眼认出 |
| 🗂 **数据兼容** | 自动兼容 v1.0 旧数据（无离开次数字段） |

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
| v2.0 | 2026-05-24 | 深色/浅色主题、最小化/退出按钮、原子写入、便携数据、定期自动保存 |
| v2.1 | 2026-05-25 | 摸鱼→鱼塘改名 + 小鱼应用图标 |
| v2.2 | 2026-05-25 | 离开次数统计（状态机检测） |
| v2.2.1 | 2026-05-25 | 浅色主题对比度修复 |
| v2.3 | 2026-05-26 | 报表重构：当周/当月/近7日统计 |
| v2.3.1 | 2026-05-26 | 周/月精简 + 近7日逐日明细 |
| v2.3.2 | 2026-05-26 | 明细居中 + 有数据的最近7天 |
| v2.4 | 2026-05-27 | 开机自启动开关 |
| **v2.5** | **2026-05-28** | **窗口加宽 + 字体网格对齐优化** |
| **v2.6** | **2026-07-19** | **报表显示异常修复 + 主界面离开次数 + UI 全面优化 + 小金鱼图标** |

---

## 📄 License

MIT License — feel free to use, modify, and share.

---

*Made with 🐟 by [Stan] · 用 🐟 制作*
