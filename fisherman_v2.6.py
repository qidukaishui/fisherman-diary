#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渔夫日记 Fisherman's Diary v2.6 - Windows 鱼塘收入追踪器

v2.6 更新内容:
- 修复报表弹窗超出窗口: 改为全窗口覆盖式布局, 关闭按钮/明细行不再被裁切
- 近7日明细: 表头固定、内容区内滚动、每行单行显示, 数据再多也不破版
- 修复星期显示(周一~周日, 原为数字)和"今天"高亮的 UTC 时区问题
- 主界面新增「离开次数」显示
- 整体 UI 优化: 深色/浅色双主题保留, 布局、间距、控件全面打磨
- 完整保留 v2.5 特性: 离开次数统计 / 双主题 / 开机自启配置 / 当周当月汇总 /
  窗口最小化与退出按钮 / 便携数据目录 / 原子写入保存
"""

import atexit
import ctypes
import json
import os
import subprocess
import sys
import threading
from ctypes import wintypes
from datetime import date, timedelta

try:
    import webview
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pywebview", "--quiet"])
    import webview

APP_NAME = "FishermanDiary"
VERSION = "2.6"
DEFAULTS = {"hourly_rate": 100, "max_hours": 8, "idle_threshold": 30}
WEEKDAYS_CN = "一二三四五六日"


def _get_app_dir():
    """获取程序所在目录（兼容 PyInstaller 打包）"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _get_data_dir():
    """数据目录: 环境变量覆盖 > 程序同目录 data/(可写) > LOCALAPPDATA 回退"""
    env = os.environ.get("FISHERMAN_DATA_DIR")
    if env:
        os.makedirs(env, exist_ok=True)
        return env
    local = os.path.join(_get_app_dir(), "data")
    try:
        os.makedirs(local, exist_ok=True)
        probe = os.path.join(local, ".writetest")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        return local
    except OSError:
        pass
    fallback = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
    os.makedirs(fallback, exist_ok=True)
    return fallback


DATA_DIR = _get_data_dir()
DATA_FILE = os.path.join(DATA_DIR, "data.json")


# ── Idle Detection ──
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def get_idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        t = ctypes.windll.kernel32.GetTickCount()
        ms = t - lii.dwTime
        if ms < 0:
            ms += 0x100000000
        return ms / 1000.0
    return 0.0


# ── Data Manager ──
class DataManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.settings = dict(DEFAULTS)
        self.today_date = date.today().isoformat()
        self.work_sec = 0
        self.active_sec = 0
        self.departure_count = 0
        self._was_away = False
        self.history = {}
        os.makedirs(DATA_DIR, exist_ok=True)
        self._load()
        atexit.register(self._atexit_save)

    def _load(self):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
        self.settings = {**DEFAULTS, **data.get("settings", {})}
        # 兼容旧版历史数据(无 departure_count 字段)
        self.history = {}
        for d, v in data.get("history", {}).items():
            self.history[d] = {
                "work_seconds": v.get("work_seconds", 0),
                "active_seconds": v.get("active_seconds", 0),
                "departure_count": v.get("departure_count", 0),
            }
        saved = data.get("today_date", "")
        today = date.today().isoformat()
        if saved == today:
            self.today_date = today
            self.work_sec = data.get("work_seconds", 0)
            self.active_sec = data.get("active_seconds", 0)
            self.departure_count = data.get("departure_count", 0)
        else:
            if saved and data.get("work_seconds", 0) > 0:
                self.history[saved] = {
                    "work_seconds": data.get("work_seconds", 0),
                    "active_seconds": data.get("active_seconds", 0),
                    "departure_count": data.get("departure_count", 0),
                }
            self.today_date = today
            self.work_sec = 0
            self.active_sec = 0
            self.departure_count = 0
            self.save()

    def _atexit_save(self):
        """atexit 回调: 尝试保存数据, 静默失败"""
        try:
            self.save()
        except Exception:
            pass

    def _write_atomic(self, payload):
        """原子写入: 先写临时文件, 成功后再 replace"""
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_FILE)

    def save(self):
        """保存数据, 带一次重试的原子写入"""
        with self.lock:
            payload = {
                "settings": self.settings,
                "today_date": self.today_date,
                "work_seconds": self.work_sec,
                "active_seconds": self.active_sec,
                "departure_count": self.departure_count,
                "history": self.history,
            }
            try:
                self._write_atomic(payload)
            except OSError:
                try:
                    self._write_atomic(payload)
                except OSError:
                    pass

    def update_settings(self, ns):
        with self.lock:
            self.settings.update(ns)
        self.save()

    def get_state(self):
        with self.lock:
            r = self.settings["hourly_rate"]
            mh = self.settings["max_hours"]
            mx = mh * 3600
            it = self.settings["idle_threshold"] * 60
            ws = min(self.work_sec, mx)
            acs = min(self.active_sec, mx)
            wi = ws / 3600.0 * r
            ai = acs / 3600.0 * r
            si = max(0.0, wi - ai)
            ss = max(0, ws - acs)
            pct = min(ws / mx * 100, 100) if mx > 0 else 0
            dc = self.departure_count
        idle_s = get_idle_seconds()
        return {
            "work_seconds": ws, "active_seconds": acs,
            "idle_seconds": round(idle_s, 1), "is_idle": idle_s >= it,
            "work_income": round(wi, 2), "active_income": round(ai, 2),
            "slack_income": round(si, 2), "slack_seconds": ss,
            "departure_count": dc,
            "progress_pct": round(pct, 1), "max_income": round(mh * r, 2),
            "settings": dict(self.settings), "today_date": self.today_date,
            "version": VERSION,
        }

    def add_second(self):
        with self.lock:
            today = date.today().isoformat()
            if today != self.today_date:
                if self.work_sec > 0:
                    self.history[self.today_date] = {
                        "work_seconds": self.work_sec,
                        "active_seconds": self.active_sec,
                        "departure_count": self.departure_count,
                    }
                self.today_date = today
                self.work_sec = 0
                self.active_sec = 0
                self.departure_count = 0
                self._was_away = False
            mx = self.settings["max_hours"] * 3600
            it = self.settings["idle_threshold"] * 60
            if self.work_sec < mx:
                self.work_sec += 1
            if get_idle_seconds() >= it:
                if not self._was_away:
                    self._was_away = True
                    self.departure_count += 1
            else:
                self._was_away = False
                if self.active_sec < mx:
                    self.active_sec += 1

    def get_history(self):
        with self.lock:
            result = []
            r = self.settings["hourly_rate"]
            for d, v in sorted(self.history.items(), reverse=True):
                ws = v.get("work_seconds", 0)
                acs = v.get("active_seconds", 0)
                wi = ws / 3600.0 * r
                ai = acs / 3600.0 * r
                result.append({
                    "date": d, "work_seconds": ws, "active_seconds": acs,
                    "slack_seconds": max(0, ws - acs),
                    "departure_count": v.get("departure_count", 0),
                    "work_income": round(wi, 2), "active_income": round(ai, 2),
                    "slack_income": round(max(0.0, wi - ai), 2),
                    "work_capped": ws >= self.settings["max_hours"] * 3600,
                })
            return result

    def _aggregate_dates(self, start_date, end_date):
        """聚合 start <= date < end 的历史数据 + 当天"""
        r = self.settings["hourly_rate"]
        tw = ta = 0.0
        for d, v in self.history.items():
            try:
                dt = date.fromisoformat(d)
            except ValueError:
                continue
            if start_date <= dt < end_date:
                tw += v.get("work_seconds", 0) / 3600.0 * r
                ta += v.get("active_seconds", 0) / 3600.0 * r
        today = date.today()
        if start_date <= today < end_date:
            tw += self.work_sec / 3600.0 * r
            ta += self.active_sec / 3600.0 * r
        return {
            "work_income": round(tw, 2),
            "active_income": round(ta, 2),
            "slack_income": round(max(0.0, tw - ta), 2),
        }

    def get_weekly_detail(self):
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        with self.lock:
            return self._aggregate_dates(monday, today + timedelta(days=1))

    def get_monthly_detail(self):
        today = date.today()
        first = today.replace(day=1)
        with self.lock:
            return self._aggregate_dates(first, today + timedelta(days=1))

    def get_last7_detail(self):
        """返回有数据的最近最多7天, 按日期降序, 跳过空天"""
        with self.lock:
            r = self.settings["hourly_rate"]
            days = []
            for d, v in self.history.items():
                ws = v.get("work_seconds", 0)
                if ws <= 0:
                    continue
                days.append((d, ws, v.get("active_seconds", 0), v.get("departure_count", 0)))
            if self.work_sec > 0:
                days.append((self.today_date, self.work_sec, self.active_sec, self.departure_count))
            days.sort(key=lambda x: x[0], reverse=True)
            result = []
            for d, ws, acs, dc in days[:7]:
                try:
                    wd = WEEKDAYS_CN[date.fromisoformat(d).weekday()]
                except ValueError:
                    wd = ""
                slack = max(0, ws - acs)
                result.append({
                    "date": d, "weekday": wd,
                    "work_hours": round(ws / 3600.0, 1),
                    "active_hours": round(acs / 3600.0, 1),
                    "slack_hours": round(slack / 3600.0, 1),
                    "departure_count": dc,
                    "slack_income": round(slack / 3600.0 * r, 2),
                    "is_today": d == self.today_date,
                })
            return result


# ── Timer Thread ──
class Timer(threading.Thread):
    def __init__(self, dm):
        super().__init__(daemon=True)
        self.dm = dm
        self._s = threading.Event()

    def run(self):
        while not self._s.wait(1.0):
            try:
                self.dm.add_second()
            except Exception:
                pass

    def stop(self):
        self._s.set()
        self.dm.save()


# ── API ──
class API:
    def __init__(self, dm):
        self.dm = dm
        self._window = None

    def get_state(self):
        return self.dm.get_state()

    def get_settings(self):
        return dict(self.dm.settings)

    def save_settings(self, hourly_rate, max_hours, idle_threshold):
        r = max(10, min(1000, int(hourly_rate)))
        h = max(1, min(10, int(max_hours)))
        i = max(1, min(120, int(idle_threshold)))
        self.dm.update_settings({"hourly_rate": r, "max_hours": h, "idle_threshold": i})
        return {"success": True, "settings": dict(self.dm.settings)}

    def get_history(self):
        return self.dm.get_history()

    def get_weekly_detail(self):
        return self.dm.get_weekly_detail()

    def get_monthly_detail(self):
        return self.dm.get_monthly_detail()

    def get_last7_detail(self):
        return self.dm.get_last7_detail()

    def minimize(self):
        """最小化窗口"""
        if self._window:
            self._window.minimize()

    def close_app(self):
        """保存数据并退出"""
        self.dm.save()
        if self._window:
            self._window.destroy()

    def get_theme(self):
        """获取当前主题"""
        return self.dm.settings.get("theme", "dark")

    def set_theme(self, theme):
        """设置主题并保存"""
        if theme not in ("dark", "light"):
            theme = "dark"
        self.dm.update_settings({"theme": theme})
        return {"success": True, "theme": theme}

    def _startup_shortcut_path(self):
        """获取开机启动快捷方式路径"""
        startup = os.path.join(
            os.environ.get("APPDATA", os.path.expanduser("~")),
            r"Microsoft\Windows\Start Menu\Programs\Startup")
        return os.path.join(startup, "FishermanDiary.lnk")

    def is_startup_enabled(self):
        """检查是否已加入开机启动"""
        return os.path.exists(self._startup_shortcut_path())

    def set_startup(self, enabled):
        """设置/取消开机启动（创建/删除快捷方式）"""
        enabled = bool(enabled)
        lnk = self._startup_shortcut_path()
        if enabled:
            os.makedirs(os.path.dirname(lnk), exist_ok=True)
            if getattr(sys, "frozen", False):
                target, args = sys.executable, ""
            else:
                target = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                if not os.path.exists(target):
                    target = sys.executable
                args = '"%s"' % os.path.abspath(__file__)
            ps = (
                '$WshShell = New-Object -ComObject WScript.Shell; '
                '$Shortcut = $WshShell.CreateShortcut("%s"); '
                '$Shortcut.TargetPath = "%s"; '
                '$Shortcut.Arguments = \'%s\'; '
                '$Shortcut.WorkingDirectory = "%s"; '
                '$Shortcut.Save()' % (lnk, target, args, _get_app_dir())
            )
            subprocess.run(["powershell", "-Command", ps], capture_output=True)
        else:
            try:
                os.remove(lnk)
            except OSError:
                pass
        self.dm.update_settings({"auto_start": enabled})
        return {"success": True, "enabled": self.is_startup_enabled()}


# ── HTML ──
HTML = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>
/* ── CSS Variables: Theme System ── */
:root, [data-theme="dark"]{
  --bg:#1a1a2e;--bg2:#16162a;
  --card:rgba(255,255,255,0.03);--card-border:rgba(255,255,255,0.06);
  --input-bg:rgba(255,255,255,0.06);--input-border:rgba(255,255,255,0.1);--input-text:#cdd6f4;
  --text:rgba(255,255,255,0.75);--text2:rgba(255,255,255,0.45);--text3:rgba(255,255,255,0.32);
  --muted:rgba(255,255,255,0.18);
  --gold:#fbbf24;--gold-dim:rgba(251,191,36,0.6);
  --green:#34d399;--blue:#60a5fa;--red:#f87171;
  --hero-bg:linear-gradient(135deg,rgba(251,191,36,0.14),rgba(245,158,11,0.06) 55%,rgba(239,68,68,0.04));
  --hero-border:rgba(251,191,36,0.14);
  --pill-bg:rgba(251,191,36,0.08);
  --progress-bg:rgba(255,255,255,0.05);
  --progress-fill:linear-gradient(90deg,#34d399,#60a5fa);
  --btn-report-bg:linear-gradient(135deg,rgba(96,165,250,0.16),rgba(59,130,246,0.1));
  --btn-report-text:#93c5fd;--btn-report-border:rgba(96,165,250,0.18);
  --btn-ghost-bg:rgba(255,255,255,0.04);--btn-ghost-text:rgba(255,255,255,0.45);
  --btn-ghost-border:rgba(255,255,255,0.07);
  --highlight-bg:rgba(251,191,36,0.05);
  --switch-off:rgba(255,255,255,0.12);
  --scrollbar:rgba(255,255,255,0.1);
  --shadow:0 8px 24px rgba(0,0,0,0.35);
}
[data-theme="light"]{
  --bg:#f3f5f9;--bg2:#ffffff;
  --card:#ffffff;--card-border:rgba(0,0,0,0.06);
  --input-bg:rgba(0,0,0,0.04);--input-border:rgba(0,0,0,0.1);--input-text:#1f2937;
  --text:rgba(0,0,0,0.8);--text2:rgba(0,0,0,0.55);--text3:rgba(0,0,0,0.4);
  --muted:rgba(0,0,0,0.25);
  --gold:#d97706;--gold-dim:rgba(217,119,6,0.7);
  --green:#059669;--blue:#2563eb;--red:#dc2626;
  --hero-bg:linear-gradient(135deg,rgba(251,191,36,0.2),rgba(245,158,11,0.08) 55%,rgba(239,68,68,0.05));
  --hero-border:rgba(217,119,6,0.18);
  --pill-bg:rgba(217,119,6,0.08);
  --progress-bg:rgba(0,0,0,0.06);
  --progress-fill:linear-gradient(90deg,#34d399,#60a5fa);
  --btn-report-bg:linear-gradient(135deg,rgba(37,99,235,0.1),rgba(59,130,246,0.06));
  --btn-report-text:#2563eb;--btn-report-border:rgba(37,99,235,0.16);
  --btn-ghost-bg:rgba(0,0,0,0.04);--btn-ghost-text:rgba(0,0,0,0.5);
  --btn-ghost-border:rgba(0,0,0,0.07);
  --highlight-bg:rgba(251,191,36,0.14);
  --switch-off:rgba(0,0,0,0.15);
  --scrollbar:rgba(0,0,0,0.12);
  --shadow:0 8px 24px rgba(0,0,0,0.08);
}
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:100%;height:100%;overflow:hidden;user-select:none}
body{font-family:'Microsoft YaHei',sans-serif;background:var(--bg);color:var(--text);transition:background .3s}
.app{height:100%;display:flex;flex-direction:column;background:linear-gradient(160deg,var(--bg) 0%,var(--bg2) 100%)}

/* ── Title bar ── */
.title-bar{display:flex;align-items:center;justify-content:space-between;padding:12px 14px 8px;flex-shrink:0}
.title-left{display:flex;align-items:center;gap:8px}
.status-dot{width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 10px rgba(52,211,153,0.5);animation:pulse 2.5s ease-in-out infinite;transition:background .3s}
.status-dot.away{background:var(--gold);box-shadow:0 0 10px rgba(251,191,36,0.45)}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.55;transform:scale(.8)}}
.title-text{font-size:12px;font-weight:600;color:var(--text2);letter-spacing:.5px}
.title-right{display:flex;gap:4px}
.title-btn{width:26px;height:26px;border:none;border-radius:7px;background:transparent;color:var(--text3);font-size:13px;cursor:pointer;display:flex;align-items:center;justify-content:center;transition:background .15s,color .15s;font-family:inherit}
.title-btn:hover{background:var(--btn-ghost-bg);color:var(--text)}
.title-btn.close:hover{background:rgba(239,68,68,0.15);color:var(--red)}

/* ── Progress ── */
.progress-wrap{padding:2px 14px 8px;flex-shrink:0}
.progress-bar{height:4px;background:var(--progress-bg);border-radius:2px;overflow:hidden}
.progress-fill{height:100%;background:var(--progress-fill);border-radius:2px;transition:width .5s ease}
.progress-label{display:flex;justify-content:space-between;font-size:9px;color:var(--muted);margin-top:4px;font-family:Consolas,monospace}

/* ── Hero ── */
.hero{margin:2px 14px 10px;border-radius:16px;padding:16px;background:var(--hero-bg);border:1px solid var(--hero-border);position:relative;overflow:hidden;flex-shrink:0;box-shadow:var(--shadow)}
.hero::before{content:'';position:absolute;top:-34px;right:-34px;width:96px;height:96px;background:radial-gradient(circle,rgba(251,191,36,0.16),transparent 70%);border-radius:50%}
.hero-label{font-size:11px;color:var(--text2);display:flex;align-items:center;gap:6px;margin-bottom:6px;position:relative}
.hero-value{font-size:36px;font-weight:700;color:var(--gold);line-height:1.05;position:relative;text-shadow:0 0 26px rgba(251,191,36,0.22)}
.hero-value .cur{font-size:17px;font-weight:500;opacity:.7;margin-right:2px}
.hero-pills{display:flex;gap:6px;margin-top:10px;position:relative;flex-wrap:wrap}
.pill{display:inline-flex;align-items:center;gap:4px;font-size:10px;color:var(--gold-dim);background:var(--pill-bg);border-radius:20px;padding:3px 9px;font-family:Consolas,monospace}
.pill b{font-weight:600}

/* ── Details ── */
.details{padding:0 14px;flex-shrink:0}
.detail-row{display:flex;align-items:center;justify-content:space-between;padding:8px 12px;border-radius:10px;margin-bottom:6px;background:var(--card);border:1px solid var(--card-border)}
.detail-left{display:flex;align-items:center;gap:7px;font-size:11px;color:var(--text3)}
.detail-left .ico{font-size:12px}
.detail-right{text-align:right}
.detail-amt{font-size:15px;font-weight:700;font-family:Consolas,monospace}
.detail-amt.g{color:var(--green)}.detail-amt.b{color:var(--blue)}
.detail-time{font-size:9px;color:var(--muted);font-family:Consolas,monospace;margin-top:1px}

/* ── Action bar ── */
.action-bar{margin-top:auto;padding:10px 14px 14px;display:flex;gap:8px;flex-shrink:0}
.action-btn{flex:1;padding:9px 0;border-radius:10px;font-size:12px;font-weight:600;cursor:pointer;border:1px solid transparent;font-family:inherit;display:flex;align-items:center;justify-content:center;gap:6px;transition:filter .15s,transform .05s}
.action-btn:active{transform:scale(.97)}
.action-btn.report{background:var(--btn-report-bg);color:var(--btn-report-text);border-color:var(--btn-report-border)}
.action-btn.settings{background:var(--btn-ghost-bg);color:var(--btn-ghost-text);border-color:var(--btn-ghost-border)}
.action-btn:hover{filter:brightness(1.15)}

/* ── Modal (全窗口覆盖, 内容区滚动) ── */
.modal{position:fixed;inset:0;background:linear-gradient(160deg,var(--bg) 0%,var(--bg2) 100%);display:none;flex-direction:column;z-index:50;animation:fadeIn .18s ease}
.modal.open{display:flex}
@keyframes fadeIn{from{opacity:0}to{opacity:1}}
.modal-header{display:flex;align-items:center;justify-content:space-between;padding:14px 16px 10px;flex-shrink:0}
.modal-title{font-size:14px;font-weight:700;color:var(--text)}
.modal-body{flex:1;overflow-y:auto;padding:0 14px 14px;min-height:0}
.modal-body::-webkit-scrollbar{width:4px}
.modal-body::-webkit-scrollbar-thumb{background:var(--scrollbar);border-radius:2px}
.close-btn{width:26px;height:26px;border:none;border-radius:8px;background:rgba(239,68,68,0.1);color:var(--red);font-size:12px;cursor:pointer;display:flex;align-items:center;justify-content:center;transition:background .15s;font-family:inherit}
.close-btn:hover{background:rgba(239,68,68,0.2)}

/* ── Report ── */
.sum-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:12px}
.sum-card{background:var(--card);border:1px solid var(--card-border);border-radius:12px;padding:10px 12px}
.sum-card .lab{font-size:10px;color:var(--text3);margin-bottom:4px}
.sum-card .val{font-size:17px;font-weight:700;color:var(--gold);font-family:Consolas,monospace}
.sum-card .sub{font-size:9px;color:var(--muted);margin-top:3px;font-family:Consolas,monospace}
.sec-title{font-size:11px;font-weight:600;color:var(--text2);margin:2px 0 6px}
.table-head,.table-row{display:grid;grid-template-columns:62px 1fr 1fr 68px;gap:6px;align-items:center}
.table-head{position:sticky;top:0;background:var(--bg2);font-size:9px;color:var(--muted);padding:5px 8px;border-bottom:1px solid var(--card-border);text-align:center;z-index:1}
.table-head span:first-child{text-align:left}
.table-row{padding:7px 8px;border-bottom:1px solid var(--card-border);border-radius:8px;font-size:11px}
.table-row.today{background:var(--highlight-bg)}
.cell-date{font-weight:700;color:var(--text);font-family:Consolas,monospace;font-size:11px}
.cell-wd{font-size:9px;color:var(--muted);margin-top:1px}
.cell-num{text-align:center;font-family:Consolas,monospace;line-height:1.35}
.cell-num .g{color:var(--green);font-weight:600}
.cell-num .b{color:var(--blue);font-weight:600}
.cell-num .t{color:var(--text2);font-weight:600}
.cell-num .u{font-size:8px;color:var(--muted)}
.cell-money{text-align:right;font-family:Consolas,monospace;color:var(--gold);font-weight:700;font-size:12px}
.empty{padding:34px 0;text-align:center;color:var(--muted);font-size:12px}

/* ── Settings ── */
.settings-body{padding:4px 6px;display:flex;flex-direction:column;gap:13px}
.field label{display:block;font-size:11px;color:var(--text3);margin-bottom:5px}
.field input{width:100%;background:var(--input-bg);border:1px solid var(--input-border);border-radius:9px;padding:8px 11px;color:var(--input-text);font-size:14px;font-family:inherit;outline:none;transition:border-color .15s}
.field input:focus{border-color:var(--blue)}
.switch-row{display:flex;align-items:center;justify-content:space-between}
.switch-row label{font-size:12px;color:var(--text2)}
.switch{position:relative;width:38px;height:21px;appearance:none;-webkit-appearance:none;background:var(--switch-off);border-radius:20px;cursor:pointer;transition:background .2s;outline:none;border:none}
.switch.checked{background:var(--green)}
.switch::after{content:'';position:absolute;top:2.5px;left:3px;width:16px;height:16px;border-radius:50%;background:#fff;transition:left .2s}
.switch.checked::after{left:19px}
.btn-row{display:flex;gap:10px;margin-top:6px}
.btn-row button{flex:1;padding:9px 0;border-radius:9px;border:none;font-size:13px;font-weight:700;cursor:pointer;font-family:inherit;transition:filter .15s}
.btn-row button:hover{filter:brightness(1.1)}
.btn-save{background:var(--green);color:#12201a}
.btn-cancel{background:var(--btn-ghost-bg);color:var(--btn-ghost-text)}
</style></head><body data-theme="{THEME}">
<div class="app">
  <div class="title-bar">
    <div class="title-left">
      <div class="status-dot" id="statusDot"></div>
      <span class="title-text">🐟 渔夫日记</span>
    </div>
    <div class="title-right">
      <button class="title-btn" onclick="minimizeWindow()" title="最小化">&minus;</button>
      <button class="title-btn" onclick="toggleTheme()" title="切换主题" id="themeBtn">{THEME_ICON}</button>
      <button class="title-btn close" onclick="closeApp()" title="退出">&times;</button>
    </div>
  </div>
  <div class="progress-wrap">
    <div class="progress-bar"><div class="progress-fill" id="progressFill" style="width:0%"></div></div>
    <div class="progress-label"><span id="progressPct">0%</span><span id="progressMax">¥0 / ¥0</span></div>
  </div>
  <div class="hero">
    <div class="hero-label">🐟 今日鱼塘收入</div>
    <div class="hero-value"><span class="cur">¥</span><span id="slackAmount">0.00</span></div>
    <div class="hero-pills">
      <span class="pill">⏱ <b id="slackTime">00:00:00</b>&nbsp;带薪鱼塘</span>
      <span class="pill">🚶 离开 <b id="departCount">0</b> 次</span>
    </div>
  </div>
  <div class="details">
    <div class="detail-row">
      <div class="detail-left"><span class="ico">⏱</span><span>上班收入</span></div>
      <div class="detail-right"><div class="detail-amt g" id="workAmount">¥0.00</div><div class="detail-time" id="workTime">00:00:00</div></div>
    </div>
    <div class="detail-row">
      <div class="detail-left"><span class="ico">🖱</span><span>工作付出</span></div>
      <div class="detail-right"><div class="detail-amt b" id="clickAmount">¥0.00</div><div class="detail-time" id="clickTime">00:00:00</div></div>
    </div>
  </div>
  <div class="action-bar">
    <button class="action-btn report" onclick="openReport()">📊 报表</button>
    <button class="action-btn settings" onclick="openSettings()">⚙ 设置</button>
  </div>
</div>

<div class="modal" id="reportModal">
  <div class="modal-header"><span class="modal-title">📊 统计报表</span><button class="close-btn" onclick="closeReport()">✕</button></div>
  <div class="modal-body" id="reportBody"></div>
</div>

<div class="modal" id="settingsModal">
  <div class="modal-header"><span class="modal-title">⚙ 参数设置</span><button class="close-btn" onclick="closeSettings()">✕</button></div>
  <div class="modal-body"><div class="settings-body" id="settingsBody"></div></div>
</div>

<script>
// ── Helpers ──
function fmt(s){var h=Math.floor(s/3600),m=Math.floor((s%3600)/60),sec=s%60;return String(h).padStart(2,'0')+':'+String(m).padStart(2,'0')+':'+String(sec).padStart(2,'0')}
function fm(v){return v.toFixed(2)}
function todayLocal(){var d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')}
function esc(s){return String(s).replace(/[&<>"']/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}

// ── Theme ──
function toggleTheme(){
  var cur=document.body.getAttribute('data-theme')||'dark';
  var nxt=cur==='dark'?'light':'dark';
  applyTheme(nxt);
  try{window.pywebview.api.set_theme(nxt)}catch(e){}
}
function applyTheme(t){
  document.body.setAttribute('data-theme',t);
  document.getElementById('themeBtn').textContent=t==='dark'?'\u2600':'\uD83C\uDF19';
}
function minimizeWindow(){try{window.pywebview.api.minimize()}catch(e){}}
function closeApp(){try{window.pywebview.api.close_app()}catch(e){}}

// ── Main UI update ──
async function update(){
  try{var s=await window.pywebview.api.get_state()}catch(e){return}
  document.getElementById('slackAmount').textContent=fm(s.slack_income)
  document.getElementById('slackTime').textContent=fmt(Math.max(0,s.slack_seconds))
  document.getElementById('departCount').textContent=s.departure_count||0
  document.getElementById('workAmount').textContent='¥'+fm(s.work_income)
  document.getElementById('workTime').textContent=fmt(s.work_seconds)
  document.getElementById('clickAmount').textContent='¥'+fm(s.active_income)
  document.getElementById('clickTime').textContent=fmt(s.active_seconds)
  var pct=Math.min(s.progress_pct,100)
  document.getElementById('progressFill').style.width=pct+'%'
  document.getElementById('progressPct').textContent=pct.toFixed(0)+'%'
  document.getElementById('progressMax').textContent='¥'+s.work_income.toFixed(0)+' / ¥'+s.max_income.toFixed(0)
  var dot=document.getElementById('statusDot')
  if(s.is_idle){dot.classList.add('away')}else{dot.classList.remove('away')}
}

// ── Report ──
async function openReport(){
  var w,m,l7
  try{
    w=await window.pywebview.api.get_weekly_detail()
    m=await window.pywebview.api.get_monthly_detail()
    l7=await window.pywebview.api.get_last7_detail()
  }catch(e){return}
  var today=todayLocal()
  var html='<div class="sum-grid">'
    +'<div class="sum-card"><div class="lab">📅 当周鱼塘</div><div class="val">¥'+fm(w.slack_income)+'</div><div class="sub">上班 ¥'+fm(w.work_income)+' · 付出 ¥'+fm(w.active_income)+'</div></div>'
    +'<div class="sum-card"><div class="lab">📆 当月鱼塘</div><div class="val">¥'+fm(m.slack_income)+'</div><div class="sub">上班 ¥'+fm(m.work_income)+' · 付出 ¥'+fm(m.active_income)+'</div></div>'
    +'</div>'
  html+='<div class="sec-title">📋 近7日明细</div>'
  if(!l7||!l7.length){
    html+='<div class="empty">🐟 暂无数据, 先去摸会儿鱼吧</div>'
  }else{
    html+='<div class="table-head"><span>日期</span><span>上班 / 付出</span><span>离开 / 时长</span><span style="text-align:right">鱼塘</span></div>'
    for(var i=0;i<l7.length;i++){
      var d=l7[i],isToday=(d.is_today||d.date===today)
      html+='<div class="table-row'+(isToday?' today':'')+'">'
        +'<div><div class="cell-date">'+esc(d.date.slice(5))+(isToday?' · 今':'')+'</div><div class="cell-wd">周'+esc(d.weekday)+'</div></div>'
        +'<div class="cell-num"><span class="g">'+d.work_hours+'</span><span class="u">h / </span><span class="b">'+d.active_hours+'</span><span class="u">h</span></div>'
        +'<div class="cell-num"><span class="t">'+d.departure_count+'</span><span class="u">次 / </span><span class="t">'+d.slack_hours+'</span><span class="u">h</span></div>'
        +'<div class="cell-money">¥'+fm(d.slack_income)+'</div>'
        +'</div>'
    }
  }
  document.getElementById('reportBody').innerHTML=html
  document.getElementById('reportModal').classList.add('open')
}
function closeReport(){document.getElementById('reportModal').classList.remove('open')}

// ── Settings ──
async function openSettings(){
  var s,st
  try{s=await window.pywebview.api.get_settings();st=await window.pywebview.api.is_startup_enabled()}catch(e){return}
  document.getElementById('settingsBody').innerHTML=
    '<div class="field"><label>时薪 (元/小时)</label><input type="number" id="sRate" value="'+s.hourly_rate+'" min="10" max="1000"></div>'
    +'<div class="field"><label>每日工作时长 (小时)</label><input type="number" id="sHours" value="'+s.max_hours+'" min="1" max="10"></div>'
    +'<div class="field"><label>空闲判定 (分钟)</label><input type="number" id="sIdle" value="'+s.idle_threshold+'" min="1" max="120"></div>'
    +'<div class="switch-row"><label>开机自启动</label><button type="button" class="switch'+(st?' checked':'')+'" id="sStartup" role="switch" aria-checked="'+(!!st)+'"></button></div>'
    +'<div class="btn-row"><button class="btn-save" onclick="saveSettings()">保存</button><button class="btn-cancel" onclick="closeSettings()">取消</button></div>'
  var sw=document.getElementById('sStartup')
  sw.addEventListener('click',function(){
    var on=!sw.classList.contains('checked')
    sw.classList.toggle('checked',on)
    sw.setAttribute('aria-checked',on)
  })
  document.getElementById('settingsModal').classList.add('open')
}
function closeSettings(){document.getElementById('settingsModal').classList.remove('open')}
async function saveSettings(){
  var r=parseInt(document.getElementById('sRate').value)||100
  var h=parseInt(document.getElementById('sHours').value)||8
  var i=parseInt(document.getElementById('sIdle').value)||30
  var st=document.getElementById('sStartup').classList.contains('checked')
  try{await window.pywebview.api.save_settings(r,h,i)}catch(e){}
  try{await window.pywebview.api.set_startup(st)}catch(e){}
  closeSettings()
}

// ── Start ──
setInterval(update,1000);update()
</script></body></html>"""


def build_html(theme: str) -> str:
    """构建 HTML, 注入当前主题和图标"""
    if theme not in ("dark", "light"):
        theme = "dark"
    icon = "☀" if theme == "dark" else "🌙"
    return HTML.replace("{THEME}", theme).replace("{THEME_ICON}", icon)


# ── Main ──
def main():
    dm = DataManager()
    api = API(dm)
    timer = Timer(dm)
    timer.start()

    theme = dm.settings.get("theme", "dark")
    # 同步开机启动状态(默认开启, 与 v2.5 行为一致)
    if dm.settings.get("auto_start", True) and not api.is_startup_enabled():
        api.set_startup(True)

    window = webview.create_window(
        title="渔夫日记", html=build_html(theme), width=320, height=490,
        frameless=True, easy_drag=True, on_top=True,
        background_color="#000000", js_api=api,
    )
    api._window = window
    try:
        webview.start(debug=False)
    finally:
        timer.stop()


if __name__ == "__main__":
    main()
