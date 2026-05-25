#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""渔夫日记 Fisherman's Diary - Windows 摸鱼收入追踪器"""

import ctypes, json, os, sys, threading, time
from ctypes import wintypes
from datetime import date, timedelta
from typing import Any

try:
    import webview
except ImportError:
    import subprocess; subprocess.check_call([sys.executable,"-m","pip","install","pywebview","--quiet"])
    import webview

APP_NAME = "FishermanDiary"
DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), APP_NAME)
DATA_FILE = os.path.join(DATA_DIR, "data.json")
DEFAULTS = {"hourly_rate": 100, "max_hours": 8, "idle_threshold": 30}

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
        self.history = {}
        os.makedirs(DATA_DIR, exist_ok=True)
        self._load()

    def _load(self):
        try:
            with open(DATA_FILE,"r",encoding="utf-8") as f: data = json.load(f)
        except: data = {}
        self.settings = {**DEFAULTS, **data.get("settings",{})}
        self.history = data.get("history",{})
        saved = data.get("today_date","")
        today = date.today().isoformat()
        if saved == today:
            self.today_date = today
            self.work_sec = data.get("work_seconds",0)
            self.active_sec = data.get("active_seconds",0)
        else:
            if saved and data.get("work_seconds",0) > 0:
                self.history[saved] = {"work_seconds": data.get("work_seconds",0), "active_seconds": data.get("active_seconds",0)}
            self.today_date = today; self.work_sec = 0; self.active_sec = 0
            self.save()

    def save(self):
        with self.lock:
            try:
                with open(DATA_FILE,"w",encoding="utf-8") as f:
                    json.dump({"settings":self.settings,"today_date":self.today_date,
                        "work_seconds":self.work_sec,"active_seconds":self.active_sec,
                        "history":self.history}, f, ensure_ascii=False, indent=2)
            except OSError: pass

    def update_settings(self, ns): 
        with self.lock: self.settings.update(ns)
        self.save()

    def get_state(self):
        with self.lock:
            r = self.settings["hourly_rate"]; mh = self.settings["max_hours"]
            mx = mh * 3600; it = self.settings["idle_threshold"] * 60
            ws = min(self.work_sec, mx); acs = min(self.active_sec, mx)
            wi = ws/3600.0*r; ai = acs/3600.0*r; si = max(0.0, wi-ai)
            ss = max(0, ws-acs); pct = min(ws/mx*100,100) if mx>0 else 0
        idle_s = get_idle_seconds()
        return {"work_seconds":ws,"active_seconds":acs,"idle_seconds":round(idle_s,1),
            "is_idle":idle_s>=it,"work_income":round(wi,2),"active_income":round(ai,2),
            "slack_income":round(si,2),"slack_seconds":ss,"progress_pct":round(pct,1),
            "max_income":round(mh*r,2),"settings":dict(self.settings),
            "today_date":self.today_date}

    def add_second(self):
        with self.lock:
            today = date.today().isoformat()
            if today != self.today_date:
                if self.work_sec > 0: self.history[self.today_date] = {"work_seconds":self.work_sec,"active_seconds":self.active_sec}
                self.today_date = today; self.work_sec = 0; self.active_sec = 0
            mx = self.settings["max_hours"]*3600; it = self.settings["idle_threshold"]*60
            if self.work_sec < mx: self.work_sec += 1
            if get_idle_seconds() < it and self.active_sec < mx: self.active_sec += 1

    def get_history(self):
        with self.lock:
            result = []; r = self.settings["hourly_rate"]
            for d, v in sorted(self.history.items(), reverse=True):
                wi = v["work_seconds"]/3600.0*r; ai = v["active_seconds"]/3600.0*r
                result.append({"date":d,"work_seconds":v["work_seconds"],"active_seconds":v["active_seconds"],
                    "slack_seconds":max(0,v["work_seconds"]-v["active_seconds"]),
                    "work_income":round(wi,2),"active_income":round(ai,2),
                    "slack_income":round(max(0.0,wi-ai),2),
                    "work_capped":v["work_seconds"]>=self.settings["max_hours"]*3600})
            return result

    def get_weekly_summary(self):
        with self.lock:
            r = self.settings["hourly_rate"]; today = date.today()
            monday = today - timedelta(days=today.weekday())
            tw = self.work_sec/3600.0*r; ta = self.active_sec/3600.0*r
            for d, v in self.history.items():
                try: dt = date.fromisoformat(d)
                except: continue
                if monday <= dt < today: tw += v["work_seconds"]/3600.0*r; ta += v["active_seconds"]/3600.0*r
            return {"work_income":round(tw,2),"active_income":round(ta,2),"slack_income":round(max(0.0,tw-ta),2)}

# ── Timer Thread ──
class Timer(threading.Thread):
    def __init__(self, dm): super().__init__(daemon=True); self.dm = dm; self._s = threading.Event(); self.tick = 0
    def run(self):
        while not self._s.wait(1.0):
            try: self.dm.add_second(); self.tick += 1
            except: pass
    def stop(self): self._s.set(); self.dm.save()

# ── API ──
class API:
    def __init__(self, dm): self.dm = dm
    def get_state(self): return self.dm.get_state()
    def get_settings(self): return dict(self.dm.settings)
    def save_settings(self, hourly_rate, max_hours, idle_threshold):
        r = max(10, min(1000, int(hourly_rate))); h = max(1, min(10, int(max_hours))); i = max(1, min(120, int(idle_threshold)))
        self.dm.update_settings({"hourly_rate":r,"max_hours":h,"idle_threshold":i})
        return {"success":True,"settings":dict(self.dm.settings)}
    def get_history(self): return self.dm.get_history()
    def get_weekly_summary(self): return self.dm.get_weekly_summary()

# ── HTML ──
HTML = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{font-family:'Microsoft YaHei',sans-serif;background:transparent;width:280px;height:470px;overflow:hidden;user-select:none}
.float-window{width:280px;height:470px;background:linear-gradient(145deg,#1a1a2e 0%,#16162a 100%);display:flex;flex-direction:column;overflow:hidden;position:relative}
.float-window::before{content:'';position:absolute;top:0;left:0;right:0;height:40px;background:linear-gradient(180deg,rgba(255,255,255,0.03) 0%,transparent 100%);pointer-events:none;z-index:0}
.title-bar{display:flex;align-items:center;padding:10px 14px;position:relative;z-index:1;flex-shrink:0}
.title-left{display:flex;align-items:center;gap:8px}
.status-dot{width:8px;height:8px;border-radius:50%;background:#34d399;box-shadow:0 0 12px rgba(52,211,153,0.5);animation:pulse 2.5s ease-in-out infinite;transition:background 0.3s,box-shadow 0.3s;flex-shrink:0}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:0.6;transform:scale(0.8)}}
.status-dot.away{background:#fbbf24;box-shadow:0 0 12px rgba(251,191,36,0.4)}
.title-text{color:rgba(255,255,255,0.7);font-size:12px;font-weight:500}
.progress-bar-container{padding:0 14px 6px;position:relative;z-index:1;flex-shrink:0}
.progress-bar{width:100%;height:3px;background:rgba(255,255,255,0.04);border-radius:2px;overflow:hidden}
.progress-fill{height:100%;background:linear-gradient(90deg,#34d399,#60a5fa);border-radius:2px;transition:width 0.5s ease}
.progress-label{display:flex;justify-content:space-between;font-size:8px;color:rgba(255,255,255,0.18);margin-top:3px;font-family:Consolas,monospace}
.hero-section{padding:6px 14px 6px;position:relative;z-index:1;flex-shrink:0}
.hero-card{border-radius:14px;padding:14px 16px;position:relative;overflow:hidden;background:linear-gradient(135deg,rgba(251,191,36,0.12) 0%,rgba(245,158,11,0.06) 50%,rgba(239,68,68,0.04) 100%);border:1px solid rgba(251,191,36,0.12)}
.hero-card::before{content:'';position:absolute;top:-30px;right:-30px;width:80px;height:80px;background:radial-gradient(circle,rgba(251,191,36,0.15) 0%,transparent 70%);border-radius:50%}
.hero-label{font-size:11px;color:rgba(255,255,255,0.45);display:flex;align-items:center;gap:6px;position:relative;z-index:1;margin-bottom:4px}
.hero-value{font-size:34px;font-weight:700;color:#fbbf24;text-shadow:0 0 30px rgba(251,191,36,0.25);position:relative;z-index:1;line-height:1.1}
.hero-value .currency{font-size:16px;font-weight:500;opacity:0.7;margin-right:1px;vertical-align:super;position:relative;top:-6px}
.hero-sub{display:flex;align-items:center;gap:6px;margin-top:4px;position:relative;z-index:1}
.hero-sub-time{font-size:12px;color:rgba(251,191,36,0.6);font-family:Consolas,monospace}
.hero-sub-label{font-size:9px;color:rgba(255,255,255,0.2)}
.divider{height:1px;background:linear-gradient(90deg,transparent,rgba(255,255,255,0.05),transparent);margin:2px 14px;flex-shrink:0}
.detail-section{padding:0 14px 4px;position:relative;z-index:1;flex-shrink:0}
.detail-row{display:flex;align-items:center;justify-content:space-between;padding:6px 10px;border-radius:8px;margin-bottom:2px;background:rgba(255,255,255,0.02)}
.detail-left{display:flex;align-items:center;gap:6px}
.detail-icon{font-size:11px;opacity:0.6}
.detail-label{font-size:10px;color:rgba(255,255,255,0.35)}
.detail-right{text-align:right}
.detail-amount{font-size:14px;font-weight:600}
.detail-amount.green{color:#34d399}.detail-amount.blue{color:#60a5fa}
.detail-time{font-size:9px;color:rgba(255,255,255,0.18);font-family:Consolas,monospace;margin-top:1px}
.action-bar{padding:10px 14px;display:flex;justify-content:center;gap:8px;position:relative;z-index:1;flex-shrink:0}
.action-btn{padding:6px 18px;border-radius:8px;font-size:11px;cursor:pointer;border:none;font-family:inherit;font-weight:500;transition:all 0.2s;display:flex;align-items:center;gap:5px}
.action-btn.report{background:linear-gradient(135deg,rgba(96,165,250,0.15) 0%,rgba(59,130,246,0.1) 100%);color:#93c5fd;border:1px solid rgba(96,165,250,0.15)}
.action-btn.report:hover{background:linear-gradient(135deg,rgba(96,165,250,0.25) 0%,rgba(59,130,246,0.15) 100%)}
.action-btn.settings{background:rgba(255,255,255,0.04);color:rgba(255,255,255,0.4);border:1px solid rgba(255,255,255,0.06)}
.action-btn.settings:hover{background:rgba(255,255,255,0.08);color:rgba(255,255,255,0.6)}
.report-panel{width:360px;max-height:460px;overflow-y:auto;background:linear-gradient(145deg,#1a1a2e 0%,#16162a 100%);border-radius:16px;border:1px solid rgba(255,255,255,0.08);box-shadow:0 20px 60px rgba(0,0,0,0.8)}
.report-panel::-webkit-scrollbar{width:3px}.report-panel::-webkit-scrollbar-thumb{background:rgba(255,255,255,0.1);border-radius:2px}
.report-header{padding:14px 18px;border-bottom:1px solid rgba(255,255,255,0.04);display:flex;justify-content:space-between;align-items:center}
.report-header h3{color:rgba(255,255,255,0.8);font-size:14px;font-weight:600}
.report-close{width:26px;height:26px;border-radius:8px;background:rgba(239,68,68,0.1);display:flex;align-items:center;justify-content:center;color:#f87171;font-size:11px;cursor:pointer}.report-close:hover{background:rgba(239,68,68,0.2)}
.report-date{padding:12px 18px;border-bottom:1px solid rgba(255,255,255,0.03)}.report-date.today{background:rgba(251,191,36,0.03)}
.date-header{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px}
.date-label{color:rgba(255,255,255,0.5);font-size:12px;font-weight:500}.date-total{color:#fbbf24;font-size:13px;font-weight:600}
.report-items{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px}
.report-item{background:rgba(255,255,255,0.02);border-radius:8px;padding:10px 12px}
.report-item.highlight{background:rgba(251,191,36,0.06);border:1px solid rgba(251,191,36,0.1)}
.item-label{color:rgba(255,255,255,0.35);font-size:10px;margin-bottom:3px}
.item-value{font-size:14px;font-weight:600}.item-value.green{color:#34d399}.item-value.blue{color:#60a5fa}.item-value.gold{color:#fbbf24}
.item-time{color:rgba(255,255,255,0.2);font-size:10px;font-family:Consolas,monospace;margin-top:2px}.item-capped{color:#34d399;font-size:9px;margin-left:4px}
.report-summary{padding:12px 18px;background:rgba(251,191,36,0.04);border-top:1px solid rgba(251,191,36,0.08);display:flex;justify-content:space-between;align-items:center}
.summary-label{color:rgba(255,255,255,0.5);font-size:12px;font-weight:500}.summary-value{color:#fbbf24;font-size:18px;font-weight:700}.summary-sub{font-size:10px;color:rgba(255,255,255,0.3);margin-top:2px}
.settings-panel{width:280px;background:linear-gradient(145deg,#1a1a2e 0%,#16162a 100%);border-radius:16px;border:1px solid rgba(255,255,255,0.08);box-shadow:0 20px 60px rgba(0,0,0,0.8)}
.settings-body{padding:24px;display:flex;flex-direction:column;gap:14px}
.settings-body h3{color:rgba(255,255,255,0.8);font-size:16px;font-weight:600;text-align:center;margin-bottom:6px}
.settings-field{display:flex;flex-direction:column;gap:4px}
.settings-field label{color:rgba(255,255,255,0.5);font-size:12px}
.settings-field input{background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.1);border-radius:8px;padding:8px 10px;color:#cdd6f4;font-size:14px;font-family:inherit;outline:none}.settings-field input:focus{border-color:rgba(96,165,250,0.4)}
.settings-actions{display:flex;gap:10px;justify-content:center;margin-top:4px}
.settings-actions button{padding:8px 28px;border-radius:8px;border:none;font-size:13px;font-family:inherit;font-weight:600;cursor:pointer}
.settings-actions .btn-save{background:#34d399;color:#1a1a2e}.settings-actions .btn-save:hover{background:#2dc28c}
.settings-actions .btn-cancel{background:rgba(255,255,255,0.08);color:rgba(255,255,255,0.5)}.settings-actions .btn-cancel:hover{background:rgba(255,255,255,0.12)}
.modal-backdrop{position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);display:flex;align-items:center;justify-content:center;z-index:100}
</style></head><body>
<div class="float-window">
  <div class="title-bar">
    <div class="title-left">
      <div class="status-dot" id="statusDot"></div>
      <span class="title-text">🐟 渔夫日记</span>
    </div>
  </div>
  <div class="progress-bar-container">
    <div class="progress-bar"><div class="progress-fill" id="progressFill" style="width:0%"></div></div>
    <div class="progress-label"><span id="progressPct">0%</span><span id="progressMax">¥0 / ¥800</span></div>
  </div>
  <div class="hero-section">
    <div class="hero-card">
      <div class="hero-label">🐟 今日摸鱼收入</div>
      <div class="hero-value"><span class="currency">¥</span><span id="slackAmount">0.00</span></div>
      <div class="hero-sub"><span class="hero-sub-time" id="slackTime">00:00:00</span><span class="hero-sub-label">带薪摸鱼时长</span></div>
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
  try{var h=await window.pywebview.api.get_history();var w=await window.pywebview.api.get_weekly_summary()}catch(e){return}
  var html='<div class="report-header"><h3>📊 每日报表</h3><div class="report-close" onclick="closeReport()">✕</div></div>'
  var today=new Date().toISOString().slice(0,10)
  for(var i=0;i<h.length;i++){
    var d=h[i],isToday=d.date===today
    html+='<div class="report-date'+(isToday?' today':'')+'"><div class="date-header"><span class="date-label">'+d.date+'</span><span class="date-total">摸鱼 ¥'+fm(d.slack_income)+'</span></div>'
    html+='<div class="report-items">'
    html+='<div class="report-item"><div class="item-label">上班收入</div><div class="item-value green">¥'+fm(d.work_income)+(d.work_capped?'<span class="item-capped">封顶</span>':'')+'</div><div class="item-time">'+fmt(d.work_seconds)+'</div></div>'
    html+='<div class="report-item"><div class="item-label">工作付出</div><div class="item-value blue">¥'+fm(d.active_income)+'</div><div class="item-time">'+fmt(d.active_seconds)+'</div></div>'
    html+='<div class="report-item highlight"><div class="item-label">摸鱼收入</div><div class="item-value gold">¥'+fm(d.slack_income)+'</div><div class="item-time">'+fmt(d.slack_seconds)+'</div></div>'
    html+='</div></div>'
  }
  html+='<div class="report-summary"><div><span class="summary-label">本周累计摸鱼</span><div class="summary-sub">上班 ¥'+fm(w.work_income)+' · 付出 ¥'+fm(w.active_income)+'</div></div><span class="summary-value">¥'+fm(w.slack_income)+'</span></div>'
  document.getElementById('reportPanel').innerHTML=html
  document.getElementById('reportModal').style.display='flex'
}
function closeReport(){document.getElementById('reportModal').style.display='none'}

// ── Settings Dialog ──
async function openSettings(){
  try{var s=await window.pywebview.api.get_settings()}catch(e){return}
  document.getElementById('settingsPanel').innerHTML=
    '<div class="settings-body"><h3>参数设置</h3>'+
    '<div class="settings-field"><label>时薪 (元/小时)</label><input type="number" id="sRate" value="'+s.hourly_rate+'" min="10" max="1000"></div>'+
    '<div class="settings-field"><label>每日工作时长 (小时)</label><input type="number" id="sHours" value="'+s.max_hours+'" min="1" max="10"></div>'+
    '<div class="settings-field"><label>空闲判定 (分钟)</label><input type="number" id="sIdle" value="'+s.idle_threshold+'" min="1" max="120"></div>'+
    '<div class="settings-actions"><button class="btn-save" onclick="saveSettings()">保存</button><button class="btn-cancel" onclick="closeSettings()">取消</button></div></div>'
  document.getElementById('settingsModal').style.display='flex'
}
function closeSettings(){document.getElementById('settingsModal').style.display='none'}
async function saveSettings(){
  var r=parseInt(document.getElementById('sRate').value)||100
  var h=parseInt(document.getElementById('sHours').value)||8
  var i=parseInt(document.getElementById('sIdle').value)||30
  try{await window.pywebview.api.save_settings(r,h,i)}catch(e){}
  closeSettings()
}

// ── Start ──
setInterval(update, 1000); update()
</script></body></html>"""

# ── Main ──
def main():
    dm = DataManager()
    api = API(dm)
    timer = Timer(dm)
    timer.start()

    try:
        window = webview.create_window(
            title="渔夫日记", html=HTML, width=280, height=470,
            frameless=True, easy_drag=True, on_top=True,
            background_color="#000000", js_api=api
        )
        webview.start(debug=False)
    finally:
        timer.stop()

if __name__ == "__main__":
    main()
