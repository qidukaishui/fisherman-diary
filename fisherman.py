#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渔夫日记 Fisherman's Diary v2.5 - Windows 鱼塘收入追踪器"""

import atexit, ctypes, json, os, subprocess, sys, threading, time
from ctypes import wintypes
from datetime import date, timedelta
from typing import Any

try:
    import webview
except ImportError:
    import subprocess; subprocess.check_call([sys.executable,"-m","pip","install","pywebview","--quiet"])
    import webview

APP_NAME = "FishermanDiary"
DEFAULTS = {"hourly_rate": 100, "max_hours": 8, "idle_threshold": 30, "theme": "dark", "auto_start": False}

# ── Data Directory: exe-relative with fallback ──
def _get_app_dir() -> str:
    """获取程序所在目录（兼容 PyInstaller 打包）"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def _get_data_dir() -> str:
    """获取数据目录，优先 exe 同目录 data/，不可写则回退 LOCALAPPDATA"""
    app_dir = _get_app_dir()
    data_dir = os.path.join(app_dir, "data")
    try:
        os.makedirs(data_dir, exist_ok=True)
        test = os.path.join(data_dir, ".writetest")
        with open(test, "w") as f:
            f.write("ok")
        os.remove(test)
        return data_dir
    except (OSError, PermissionError):
        fallback = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
        os.makedirs(fallback, exist_ok=True)
        return fallback

DATA_DIR = _get_data_dir()
DATA_FILE = os.path.join(DATA_DIR, "data.json")

# ── Idle Detection ──
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

def get_idle_seconds() -> float:
    lii = LASTINPUTINFO(); lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        t = ctypes.windll.kernel32.GetTickCount()
        ms = t - lii.dwTime
        if ms < 0: ms += 0x100000000
        return ms / 1000.0
    return 0.0

# ── Data Manager ──
class DataManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.settings = dict(DEFAULTS)
        self.today_date = date.today().isoformat()
        self.work_sec = 0; self.active_sec = 0
        self.departure_count = 0
        self._was_away = False
        self.history = {}
        os.makedirs(DATA_DIR, exist_ok=True)
        self._load()
        atexit.register(self._safe_save)

    def _load(self):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except:
            data = {}
        self.settings = {**DEFAULTS, **data.get("settings", {})}
        self.history = data.get("history", {})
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
            self.today_date = today; self.work_sec = 0; self.active_sec = 0
            self.departure_count = 0
            self.save()

    def _safe_save(self):
        """atexit 回调：尝试保存数据，静默失败"""
        try:
            self._write_atomic()
        except Exception:
            pass

    def _write_atomic(self):
        """原子写入：先写临时文件，成功后再 replace"""
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "settings": self.settings,
                    "today_date": self.today_date,
                    "work_seconds": self.work_sec,
                    "active_seconds": self.active_sec,
                    "departure_count": self.departure_count,
                    "history": self.history,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, DATA_FILE)

    def save(self):
        """保存数据，带一次重试的原子写入"""
        with self.lock:
            for attempt in range(2):
                try:
                    self._write_atomic()
                    return
                except OSError:
                    if attempt == 0:
                        time.sleep(0.1)  # 短暂等待后重试
                    else:
                        # 两次都失败，不再抛出，避免崩溃
                        pass

    def update_settings(self, ns):
        with self.lock:
            self.settings.update(ns)
        self.save()

    def get_state(self):
        with self.lock:
            r = self.settings["hourly_rate"]; mh = self.settings["max_hours"]
            mx = mh * 3600; it = self.settings["idle_threshold"] * 60
            ws = min(self.work_sec, mx); acs = min(self.active_sec, mx)
            wi = ws / 3600.0 * r; ai = acs / 3600.0 * r; si = max(0.0, wi - ai)
            ss = max(0, ws - acs); pct = min(ws / mx * 100, 100) if mx > 0 else 0
        idle_s = get_idle_seconds()
        return {
            "work_seconds": ws, "active_seconds": acs,
            "idle_seconds": round(idle_s, 1),
            "is_idle": idle_s >= it,
            "work_income": round(wi, 2), "active_income": round(ai, 2),
            "slack_income": round(si, 2), "slack_seconds": ss,
            "progress_pct": round(pct, 1),
            "max_income": round(mh * r, 2),
            "settings": dict(self.settings),
            "today_date": self.today_date,
            "departure_count": self.departure_count,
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
                self.today_date = today; self.work_sec = 0; self.active_sec = 0
                self.departure_count = 0; self._was_away = False
            mx = self.settings["max_hours"] * 3600
            it = self.settings["idle_threshold"] * 60
            if self.work_sec < mx:
                self.work_sec += 1
            # 离开判定：空闲超过阈值进入离开状态
            if get_idle_seconds() >= it:
                if not self._was_away:
                    self._was_away = True
                    self.departure_count += 1
            else:
                if self._was_away:
                    self._was_away = False
                if self.active_sec < mx:
                    self.active_sec += 1

    def get_history(self):
        with self.lock:
            result = []; r = self.settings["hourly_rate"]
            for d, v in sorted(self.history.items(), reverse=True):
                wi = v["work_seconds"] / 3600.0 * r
                ai = v["active_seconds"] / 3600.0 * r
                result.append({
                    "date": d,
                    "work_seconds": v["work_seconds"],
                    "active_seconds": v["active_seconds"],
                    "slack_seconds": max(0, v["work_seconds"] - v["active_seconds"]),
                    "departure_count": v.get("departure_count", 0),
                    "work_income": round(wi, 2),
                    "active_income": round(ai, 2),
                    "slack_income": round(max(0.0, wi - ai), 2),
                    "work_capped": v["work_seconds"] >= self.settings["max_hours"] * 3600,
                })
            return result

    def _aggregate_dates(self, start_date, end_date):
        """聚合 start <= date < end 的历史数据 + 当天"""
        r = self.settings["hourly_rate"]
        tws = self.work_sec; tas = self.active_sec; tdc = self.departure_count
        if self.today_date < start_date.isoformat() or self.today_date >= end_date.isoformat():
            tws = 0; tas = 0; tdc = 0
        for d, v in self.history.items():
            try: dt = date.fromisoformat(d)
            except: continue
            if start_date <= dt < end_date:
                tws += v["work_seconds"]
                tas += v["active_seconds"]
                tdc += v.get("departure_count", 0)
        tss = max(0, tws - tas); mx = self.settings["max_hours"] * 3600
        return {
            "period": f"{start_date.isoformat()} ~ {end_date.isoformat()}",
            "work_hours": round(tws / 3600.0, 1),
            "active_hours": round(tas / 3600.0, 1),
            "slack_hours": round(tss / 3600.0, 1),
            "departure_count": tdc,
            "work_income": round(tws / 3600.0 * r, 2),
            "active_income": round(tas / 3600.0 * r, 2),
            "slack_income": round(tss / 3600.0 * r, 2),
            "work_capped": tws >= mx,
        }

    def get_weekly_detail(self):
        with self.lock:
            today = date.today()
            monday = today - timedelta(days=today.weekday())
            return self._aggregate_dates(monday, today + timedelta(days=1))

    def get_monthly_detail(self):
        with self.lock:
            today = date.today()
            first = today.replace(day=1)
            return self._aggregate_dates(first, today + timedelta(days=1))

    def get_last7_detail(self):
        """返回有数据的最近最多7天，按日期降序，跳过空天"""
        with self.lock:
            r = self.settings["hourly_rate"]
            days = []
            # 当天（有数据才加入）
            if self.work_sec > 0:
                ws = min(self.work_sec, self.settings["max_hours"] * 3600)
                acs = min(self.active_sec, self.settings["max_hours"] * 3600)
                dc = self.departure_count
                ss = max(0, ws - acs)
                days.append({
                    "date": self.today_date,
                    "weekday": ["日","一","二","三","四","五","六"][date.today().weekday()],
                    "work_hours": round(ws / 3600.0, 1),
                    "active_hours": round(acs / 3600.0, 1),
                    "slack_hours": round(ss / 3600.0, 1),
                    "departure_count": dc,
                    "slack_income": round(ss / 3600.0 * r, 2),
                })
            # 历史记录（只取有数据的）
            for ds, v in self.history.items():
                if v["work_seconds"] <= 0:
                    continue
                try:
                    d = date.fromisoformat(ds)
                except:
                    continue
                ws = v["work_seconds"]; acs = v["active_seconds"]
                dc = v.get("departure_count", 0)
                ss = max(0, ws - acs)
                days.append({
                    "date": ds,
                    "weekday": ["日","一","二","三","四","五","六"][d.weekday()],
                    "work_hours": round(ws / 3600.0, 1),
                    "active_hours": round(acs / 3600.0, 1),
                    "slack_hours": round(ss / 3600.0, 1),
                    "departure_count": dc,
                    "slack_income": round(ss / 3600.0 * r, 2),
                })
            # 按日期降序，取前7
            days.sort(key=lambda x: x["date"], reverse=True)
            return days[:7]

# ── Timer Thread ──
class Timer(threading.Thread):
    def __init__(self, dm):
        super().__init__(daemon=True); self.dm = dm
        self._s = threading.Event(); self.tick = 0

    def run(self):
        while not self._s.wait(1.0):
            try:
                self.dm.add_second(); self.tick += 1
                if self.tick % 30 == 0:
                    self.dm.save()  # 每30秒自动落盘
            except:
                pass

    def stop(self):
        self._s.set(); self.dm.save()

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
        t = theme if theme in ("dark", "light") else "dark"
        self.dm.update_settings({"theme": t})
        return {"success": True, "theme": t}

    def _startup_shortcut_path(self):
        """获取开机启动快捷方式路径"""
        startup = os.path.expandvars(r"%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup")
        return os.path.join(startup, "FishermanDiary.lnk")

    def is_startup_enabled(self):
        """检查是否已加入开机启动"""
        return os.path.exists(self._startup_shortcut_path())

    def set_startup(self, enabled):
        """设置/取消开机启动（创建/删除快捷方式）"""
        shortcut = self._startup_shortcut_path()
        if enabled:
            exe = os.path.abspath(sys.executable) if getattr(sys, "frozen", False) else os.path.abspath(__file__)
            app_dir = os.path.dirname(exe)
            ps = (
                f'$WshShell = New-Object -ComObject WScript.Shell; '
                f'$Shortcut = $WshShell.CreateShortcut("{shortcut}"); '
                f'$Shortcut.TargetPath = "{exe}"; '
                f'$Shortcut.WorkingDirectory = "{app_dir}"; '
                f'$Shortcut.Save()'
            )
            subprocess.run(["powershell", "-Command", ps], capture_output=True, creationflags=0x08000000)
        else:
            if os.path.exists(shortcut):
                os.remove(shortcut)
        self.dm.update_settings({"auto_start": bool(enabled)})
        return {"success": True, "enabled": bool(enabled)}

# ── HTML Template ──
HTML_CSS = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>
/* ── CSS Variables: Theme System ── */
:root, [data-theme="dark"]{
  --bg:#1a1a2e;--bg2:#16162a;--bg-card:rgba(255,255,255,0.02);--bg-card-hover:rgba(255,255,255,0.04);
  --bg-input:rgba(255,255,255,0.06);--text:rgba(255,255,255,0.7);--text2:rgba(255,255,255,0.45);
  --text3:rgba(255,255,255,0.35);--text-muted:rgba(255,255,255,0.18);
  --gold:#fbbf24;--gold-dim:rgba(251,191,36,0.6);--gold-glow:rgba(251,191,36,0.25);
  --green:#34d399;--green-glow:rgba(52,211,153,0.5);--blue:#60a5fa;--red:#f87171;
  --border:rgba(255,255,255,0.06);--border-light:rgba(255,255,255,0.08);--border-medium:rgba(255,255,255,0.1);
  --border-gold:rgba(251,191,36,0.12);--hero-bg:linear-gradient(135deg,rgba(251,191,36,0.12),rgba(245,158,11,0.06),rgba(239,68,68,0.04));
  --hero-glow:radial-gradient(circle,rgba(251,191,36,0.15),transparent 70%);
  --progress-bg:rgba(255,255,255,0.04);--progress-fill:linear-gradient(90deg,#34d399,#60a5fa);
  --divider:linear-gradient(90deg,transparent,rgba(255,255,255,0.05),transparent);
  --modal-bg:linear-gradient(145deg,#1a1a2e,#16162a);--modal-backdrop:rgba(0,0,0,0.5);
  --action-settings-bg:rgba(255,255,255,0.04);--action-settings-text:rgba(255,255,255,0.4);
  --action-report-bg:linear-gradient(135deg,rgba(96,165,250,0.15),rgba(59,130,246,0.1));
  --action-report-text:#93c5fd;--highlight-bg:rgba(251,191,36,0.04);--highlight-border:rgba(251,191,36,0.08);
  --btn-cancel-bg:rgba(255,255,255,0.08);--btn-cancel-text:rgba(255,255,255,0.5);--input-text:#cdd6f4;
  --settings-action-bg:rgba(255,255,255,0.04);--settings-action-text:rgba(255,255,255,0.4);
  --title-bar-bg:linear-gradient(180deg,rgba(255,255,255,0.03),transparent);
  --report-close-bg:rgba(239,68,68,0.1);
}
[data-theme="light"]{
  --bg:#f0f2f5;--bg2:#ffffff;--bg-card:rgba(0,0,0,0.02);--bg-card-hover:rgba(0,0,0,0.05);
  --bg-input:rgba(0,0,0,0.04);--text:rgba(0,0,0,0.85);--text2:rgba(0,0,0,0.65);
  --text3:rgba(0,0,0,0.55);--text-muted:rgba(0,0,0,0.40);
  --gold:#b8860b;--gold-dim:rgba(184,134,11,0.75);--gold-glow:rgba(184,134,11,0.15);
  --green:#059669;--green-glow:rgba(5,150,105,0.3);--blue:#2563eb;--red:#dc2626;
  --border:rgba(0,0,0,0.06);--border-light:rgba(0,0,0,0.08);--border-medium:rgba(0,0,0,0.1);
  --border-gold:rgba(184,134,11,0.2);
  --hero-bg:linear-gradient(135deg,rgba(184,134,11,0.1),rgba(184,134,11,0.05),rgba(220,38,38,0.04));
  --hero-glow:radial-gradient(circle,rgba(184,134,11,0.12),transparent 70%);
  --progress-bg:rgba(0,0,0,0.06);--progress-fill:linear-gradient(90deg,#059669,#2563eb);
  --divider:linear-gradient(90deg,transparent,rgba(0,0,0,0.06),transparent);
  --modal-bg:linear-gradient(145deg,#f8f9fa,#ffffff);--modal-backdrop:rgba(0,0,0,0.3);
  --action-settings-bg:rgba(0,0,0,0.04);--action-settings-text:rgba(0,0,0,0.55);
  --action-report-bg:linear-gradient(135deg,rgba(37,99,235,0.1),rgba(37,99,235,0.06));
  --action-report-text:#2563eb;--highlight-bg:rgba(184,134,11,0.06);--highlight-border:rgba(184,134,11,0.12);
  --btn-cancel-bg:rgba(0,0,0,0.06);--btn-cancel-text:rgba(0,0,0,0.5);--input-text:#1f2937;
  --settings-action-bg:rgba(0,0,0,0.04);--settings-action-text:rgba(0,0,0,0.5);
  --title-bar-bg:linear-gradient(180deg,rgba(0,0,0,0.03),transparent);
  --report-close-bg:rgba(239,68,68,0.08);
}
*{margin:0;padding:0;box-sizing:border-box}
html,body{font-family:'Microsoft YaHei',sans-serif;background:transparent;width:320px;height:490px;overflow:hidden;user-select:none}
.float-window{width:320px;height:490px;background:linear-gradient(145deg,var(--bg) 0%,var(--bg2) 100%);display:flex;flex-direction:column;overflow:hidden;position:relative}
.float-window::before{content:'';position:absolute;top:0;left:0;right:0;height:40px;background:var(--title-bar-bg);pointer-events:none;z-index:0}
.title-bar{display:flex;align-items:center;padding:8px 12px;position:relative;z-index:1;flex-shrink:0}
.title-left{display:flex;align-items:center;gap:8px}
.status-dot{width:8px;height:8px;border-radius:50%;background:var(--green);box-shadow:0 0 12px var(--green-glow);animation:pulse 2.5s ease-in-out infinite;transition:background 0.3s,box-shadow 0.3s;flex-shrink:0}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:0.6;transform:scale(0.8)}}
.status-dot.away{background:var(--gold);box-shadow:0 0 12px var(--gold-glow)}
.title-text{color:var(--text);font-size:12px;font-weight:500}
.title-right{display:flex;align-items:center;gap:3px;margin-left:auto}
.title-btn{width:22px;height:22px;border-radius:5px;border:none;cursor:pointer;font-size:10px;display:flex;align-items:center;justify-content:center;background:transparent;color:var(--text3);font-family:inherit;transition:all 0.15s;line-height:1;padding:0;-webkit-app-region:no-drag}
.title-btn:hover{background:var(--bg-card-hover);color:var(--text)}
.title-btn.close:hover{background:rgba(239,68,68,0.2);color:#f87171}
.progress-bar-container{padding:0 14px 6px;position:relative;z-index:1;flex-shrink:0}
.progress-bar{width:100%;height:3px;background:var(--progress-bg);border-radius:2px;overflow:hidden}
.progress-fill{height:100%;background:var(--progress-fill);border-radius:2px;transition:width 0.5s ease}
.progress-label{display:flex;justify-content:space-between;font-size:8px;color:var(--text-muted);margin-top:3px;font-family:Consolas,monospace}
.hero-section{padding:6px 14px 6px;position:relative;z-index:1;flex-shrink:0}
.hero-card{border-radius:14px;padding:14px 16px;position:relative;overflow:hidden;background:var(--hero-bg);border:1px solid var(--border-gold)}
.hero-card::before{content:'';position:absolute;top:-30px;right:-30px;width:80px;height:80px;background:var(--hero-glow);border-radius:50%}
.hero-label{font-size:11px;color:var(--text2);display:flex;align-items:center;gap:6px;position:relative;z-index:1;margin-bottom:4px}
.hero-value{font-size:34px;font-weight:700;color:var(--gold);text-shadow:0 0 30px var(--gold-glow);position:relative;z-index:1;line-height:1.1}
.hero-value .currency{font-size:16px;font-weight:500;opacity:0.7;margin-right:1px;vertical-align:super;position:relative;top:-6px}
.hero-sub{display:flex;align-items:center;gap:6px;margin-top:4px;position:relative;z-index:1}
.hero-sub-time{font-size:12px;color:var(--gold-dim);font-family:Consolas,monospace}
.hero-sub-label{font-size:9px;color:var(--text-muted)}
.divider{height:1px;background:var(--divider);margin:2px 14px;flex-shrink:0}
.detail-section{padding:0 14px 4px;position:relative;z-index:1;flex-shrink:0}
.detail-row{display:flex;align-items:center;justify-content:space-between;padding:6px 16px;border-radius:8px;margin-bottom:2px;background:var(--bg-card)}
.detail-left{display:flex;align-items:center;gap:6px}
.detail-icon{font-size:11px;opacity:0.6}
.detail-label{font-size:10px;color:var(--text3)}
.detail-right{text-align:right}
.detail-amount{font-size:14px;font-weight:600}
.detail-amount.green{color:var(--green)}.detail-amount.blue{color:var(--blue)}
.detail-time{font-size:9px;color:var(--text-muted);font-family:Consolas,monospace;margin-top:1px}
.action-bar{padding:10px 14px;display:flex;justify-content:center;gap:8px;position:relative;z-index:1;flex-shrink:0}
.action-btn{padding:6px 18px;border-radius:8px;font-size:11px;cursor:pointer;border:none;font-family:inherit;font-weight:500;transition:all 0.2s;display:flex;align-items:center;gap:5px}
.action-btn.report{background:var(--action-report-bg);color:var(--action-report-text);border:1px solid rgba(96,165,250,0.15)}
.action-btn.report:hover{filter:brightness(1.3)}
.action-btn.settings{background:var(--action-settings-bg);color:var(--action-settings-text);border:1px solid var(--border)}
.action-btn.settings:hover{background:var(--bg-card-hover);color:var(--text)}
.report-panel{width:420px;max-height:520px;overflow-y:auto;background:var(--modal-bg);border-radius:16px;border:1px solid var(--border-light);box-shadow:0 20px 60px rgba(0,0,0,0.3)}
.report-panel::-webkit-scrollbar{width:3px}.report-panel::-webkit-scrollbar-thumb{background:var(--border);border-radius:2px}
.report-header{padding:14px 18px;border-bottom:1px solid var(--border);display:flex;justify-content:space-between;align-items:center}
.report-header h3{color:var(--text);font-size:14px;font-weight:600}
.report-close{width:26px;height:26px;border-radius:8px;background:var(--report-close-bg);display:flex;align-items:center;justify-content:center;color:var(--red);font-size:11px;cursor:pointer}.report-close:hover{background:rgba(239,68,68,0.2)}
.report-date{padding:12px 18px;border-bottom:1px solid var(--border)}.report-date.today{background:var(--highlight-bg)}
.date-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}
.date-label{color:var(--text);font-size:12px;font-weight:500}.date-total{color:var(--gold);font-size:13px;font-weight:600}
.report-items{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px}
.report-item{background:var(--bg-card);border-radius:8px;padding:10px 12px}
.report-item.highlight{background:var(--highlight-bg);border:1px solid var(--highlight-border)}
.item-label{color:var(--text3);font-size:10px;margin-bottom:3px}
.item-value{font-size:14px;font-weight:600}.item-value.green{color:var(--green)}.item-value.blue{color:var(--blue)}.item-value.gold{color:var(--gold)}
.item-time{color:var(--text-muted);font-size:10px;font-family:Consolas,monospace;margin-top:2px}.item-capped{color:var(--green);font-size:9px;margin-left:4px}
.report-summary{padding:12px 18px;background:var(--highlight-bg);border-top:1px solid var(--highlight-border);display:flex;justify-content:space-between;align-items:center}
.summary-label{color:var(--text);font-size:12px;font-weight:500}.summary-value{color:var(--gold);font-size:18px;font-weight:700}.summary-sub{font-size:10px;color:var(--text3);margin-top:2px}
.settings-panel{width:320px;background:var(--modal-bg);border-radius:16px;border:1px solid var(--border-light);box-shadow:0 20px 60px rgba(0,0,0,0.3)}
.settings-body{padding:24px;display:flex;flex-direction:column;gap:14px}
.settings-body h3{color:var(--text);font-size:16px;font-weight:600;text-align:center;margin-bottom:6px}
.settings-field{display:flex;flex-direction:column;gap:4px}
.settings-field label{color:var(--text);font-size:12px}
.settings-field input{background:var(--bg-input);border:1px solid var(--border-medium);border-radius:8px;padding:8px 10px;color:var(--input-text);font-size:14px;font-family:inherit;outline:none}.settings-field input:focus{border-color:rgba(96,165,250,0.4)}
.settings-actions{display:flex;gap:10px;justify-content:center;margin-top:4px}
.settings-actions button{padding:8px 28px;border-radius:8px;border:none;font-size:13px;font-family:inherit;font-weight:600;cursor:pointer}
.settings-actions .btn-save{background:var(--green);color:#1a1a2e}.settings-actions .btn-save:hover{filter:brightness(0.9)}
.settings-actions .btn-cancel{background:var(--btn-cancel-bg);color:var(--btn-cancel-text)}.settings-actions .btn-cancel:hover{background:var(--bg-card-hover)}
.modal-backdrop{position:fixed;top:0;left:0;width:100%;height:100%;background:var(--modal-backdrop);display:flex;align-items:center;justify-content:center;z-index:100}
</style></head><body data-theme="{THEME}">
<div class="float-window">
  <div class="title-bar">
    <div class="title-left">
      <div class="status-dot" id="statusDot"></div>
      <span class="title-text">🐟 渔夫日记</span>
    </div>
    <div class="title-right">
      <button class="title-btn minimize" onclick="minimizeWindow()" title="最小化">&minus;</button>
      <button class="title-btn theme" onclick="toggleTheme()" title="切换主题" id="themeBtn">{THEME_ICON}</button>
      <button class="title-btn close" onclick="closeApp()" title="退出">&times;</button>
    </div>
  </div>
  <div class="progress-bar-container">
    <div class="progress-bar"><div class="progress-fill" id="progressFill" style="width:0%"></div></div>
    <div class="progress-label"><span id="progressPct">0%</span><span id="progressMax">¥0 / ¥800</span></div>
  </div>
  <div class="hero-section">
    <div class="hero-card">
      <div class="hero-label">🐟 今日鱼塘收入</div>
      <div class="hero-value"><span class="currency">¥</span><span id="slackAmount">0.00</span></div>
      <div class="hero-sub"><span class="hero-sub-time" id="slackTime">00:00:00</span><span class="hero-sub-label">带薪鱼塘时长</span></div>
    </div>
  </div>
  <div class="divider"></div>
  <div class="detail-section">
    <div class="detail-row"><div class="detail-left"><span class="detail-icon">⏱</span><span class="detail-label">上班收入</span></div><div class="detail-right"><div class="detail-amount green" id="workAmount">¥0.00</div><div class="detail-time" id="workTime">00:00:00</div></div></div>
    <div class="detail-row"><div class="detail-left"><span class="detail-icon">🖱</span><span class="detail-label">工作付出</span></div><div class="detail-right"><div class="detail-amount blue" id="clickAmount">¥0.00</div><div class="detail-time" id="clickTime">00:00:00</div></div></div>
  </div>
  <div class="action-bar">
    <button class="action-btn report" onclick="openReport()">📊 报表</button>
    <button class="action-btn settings" onclick="openSettings()">⚙ 设置</button>
  </div>
</div>
<div class="modal-backdrop" id="reportModal" style="display:none" onclick="if(event.target===this)closeReport()"><div class="report-panel" id="reportPanel"></div></div>
<div class="modal-backdrop" id="settingsModal" style="display:none" onclick="if(event.target===this)closeSettings()"><div class="settings-panel" id="settingsPanel"></div></div>
<script>
// ── Helpers ──
function fmt(s){var h=Math.floor(s/3600),m=Math.floor((s%3600)/60),sec=s%60;return String(h).padStart(2,'0')+':'+String(m).padStart(2,'0')+':'+String(sec).padStart(2,'0')}
function fm(v){return v.toFixed(2)}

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
function minimizeWindow(){
  try{window.pywebview.api.minimize()}catch(e){}
}
function closeApp(){
  try{window.pywebview.api.close_app()}catch(e){}
}

// ── Main UI update ──
async function update(){
  try{var s=await window.pywebview.api.get_state()}catch(e){return}
  document.getElementById('slackAmount').textContent=fm(s.slack_income)
  document.getElementById('slackTime').textContent=fmt(Math.max(0,s.slack_seconds))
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

// ── Report Dialog ──
async function openReport(){
  try{
    var w=await window.pywebview.api.get_weekly_detail();
    var m=await window.pywebview.api.get_monthly_detail();
    var l7=await window.pywebview.api.get_last7_detail();
  }catch(e){return}
  var html='<div class="report-header"><h3>📊 统计报表</h3><div class="report-close" onclick="closeReport()">✕</div></div>'
  // 当周 — 只显示鱼塘金额
  html+='<div class="report-date"><div class="date-header"><span class="date-label">📅 当周</span><span class="date-total">鱼塘 ¥'+fm(w.slack_income)+'</span></div></div>'
  // 当月 — 只显示鱼塘金额
  html+='<div class="report-date"><div class="date-header"><span class="date-label">📆 当月</span><span class="date-total">鱼塘 ¥'+fm(m.slack_income)+'</span></div></div>'
  // 近7日 — 每天明细
  html+='<div class="report-date" style="border-bottom:none"><div class="date-header"><span class="date-label">📋 近7日明细</span></div>'
    html+='<div style="display:grid;grid-template-columns:58px 1fr 1fr 1fr;gap:8px;font-size:10px;color:var(--text3);padding:4px 2px;border-bottom:1px solid var(--border);text-align:center">'+
    '<span style="text-align:left">日期</span><span>上班 / 付出</span><span>离开</span><span>鱼塘</span></div>'
  for(var i=0;i<l7.length;i++){
    var d=l7[i],isToday=d.date===new Date().toISOString().slice(0,10)
    html+='<div style="display:grid;grid-template-columns:58px 1fr 1fr 1fr;gap:8px;padding:6px 2px;border-bottom:1px solid var(--border);align-items:center;font-size:12px;'+(isToday?'background:var(--highlight-bg);border-radius:6px':'')+'">'+
      '<div style="line-height:1.3"><div style="font-weight:600;color:var(--text)">'+d.date.slice(5)+'</div><div style="font-size:9px;color:var(--text-muted)">周'+d.weekday+'</div></div>'+
      '<div style="text-align:center;line-height:1.3"><span style="color:var(--green);font-weight:600">'+d.work_hours+'</span><span style="color:var(--text-muted);font-size:9px">h</span><span style="color:var(--text-muted);font-size:9px"> / </span><span style="color:var(--blue);font-weight:600">'+d.active_hours+'</span><span style="color:var(--text-muted);font-size:9px">h</span></div>'+
      '<div style="text-align:center;line-height:1.3"><span style="color:var(--text2);font-weight:600">'+d.departure_count+'</span><span style="color:var(--text-muted);font-size:9px">次 </span><span style="color:var(--text2);font-weight:600">'+d.slack_hours+'</span><span style="color:var(--text-muted);font-size:9px">h</span></div>'+
      '<div style="text-align:center;color:var(--gold);font-weight:700;font-size:13px">¥'+fm(d.slack_income)+'</div></div>'
  }
  html+='</div>'
  document.getElementById('reportPanel').innerHTML=html
  document.getElementById('reportModal').style.display='flex'
}
function closeReport(){document.getElementById('reportModal').style.display='none'}

// ── Settings Dialog ──
async function openSettings(){
  try{var s=await window.pywebview.api.get_settings();var st=await window.pywebview.api.is_startup_enabled()}catch(e){return}
  document.getElementById('settingsPanel').innerHTML=
    '<div class="settings-body"><h3>参数设置</h3>'+
    '<div class="settings-field"><label>时薪 (元/小时)</label><input type="number" id="sRate" value="'+s.hourly_rate+'" min="10" max="1000"></div>'+
    '<div class="settings-field"><label>每日工作时长 (小时)</label><input type="number" id="sHours" value="'+s.max_hours+'" min="1" max="10"></div>'+
    '<div class="settings-field"><label>空闲判定 (分钟)</label><input type="number" id="sIdle" value="'+s.idle_threshold+'" min="1" max="120"></div>'+
    '<div class="settings-field" style="flex-direction:row;align-items:center;gap:8px;justify-content:space-between"><label style="margin:0">开机自启动</label><input type="checkbox" id="sStartup" '+(st?'checked':'')+' style="width:16px;height:16px;cursor:pointer"></div>'+
    '<div class="settings-actions"><button class="btn-save" onclick="saveSettings()">保存</button><button class="btn-cancel" onclick="closeSettings()">取消</button></div></div>'
  document.getElementById('settingsModal').style.display='flex'
}
function closeSettings(){document.getElementById('settingsModal').style.display='none'}
async function saveSettings(){
  var r=parseInt(document.getElementById('sRate').value)||100
  var h=parseInt(document.getElementById('sHours').value)||8
  var i=parseInt(document.getElementById('sIdle').value)||30
  var st=document.getElementById('sStartup').checked
  try{await window.pywebview.api.save_settings(r,h,i)}catch(e){}
  try{await window.pywebview.api.set_startup(st)}catch(e){}
  closeSettings()
}

// ── Start ──
setInterval(update, 1000); update()
</script></body></html>"""

def build_html(theme: str) -> str:
    """构建 HTML，注入当前主题和图标"""
    icon = "☀" if theme == "dark" else "🌙"
    return HTML_CSS.replace("{THEME}", theme).replace("{THEME_ICON}", icon)

# ── Main ──
def main():
    dm = DataManager()
    api = API(dm)
    timer = Timer(dm)
    timer.start()

    # 启动时自动修复开机启动快捷方式（如果设置开启但快捷方式丢失）
    if dm.settings.get("auto_start") and not api.is_startup_enabled():
        try:
            api.set_startup(True)
        except:
            pass

    theme = dm.settings.get("theme", "dark")
    html = build_html(theme)

    try:
        window = webview.create_window(
            title="渔夫日记", html=html, width=320, height=490,
            frameless=True, easy_drag=True, on_top=True,
            background_color="#000000", js_api=api
        )
        api._window = window
        webview.start(debug=False)
    finally:
        timer.stop()

if __name__ == "__main__":
    main()
