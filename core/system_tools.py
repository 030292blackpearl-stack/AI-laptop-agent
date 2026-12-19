"""Windows OS telemetry and desktop automation tools for Stonic Core."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

from .config import BASE_DIR, DATA_DIR, load_settings
from .memory import MemoryStore


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


APP_ALIASES: Dict[str, List[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "chrome": ["chrome.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
    "edge": ["msedge.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    "explorer": ["explorer.exe"],
    "files": ["explorer.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "powershell": ["powershell.exe"],
    "cmd": ["cmd.exe"],
    "vscode": ["code.cmd", "code"],
    "code": ["code.cmd", "code"],
    "paint": ["mspaint.exe"],
    "task manager": ["taskmgr.exe"],
    "taskmgr": ["taskmgr.exe"],
    "spotify": ["spotify.exe"],
    "settings": ["ms-settings:"],
}

PROTECTED_PROCESSES = {
    "system",
    "idle",
    "smss.exe",
    "csrss.exe",
    "wininit.exe",
    "services.exe",
    "lsass.exe",
    "svchost.exe",
    "winlogon.exe",
    "dwm.exe",
    "explorer.exe",
}

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF


def _press_vk(vk_code: int) -> None:
    user32 = ctypes.windll.user32
    user32.keybd_event(vk_code, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk_code, 0, 2, 0)


def _get_cpu_percent() -> float:
    """Estimate CPU load via Windows GetSystemTimes over a short window."""
    try:
        class FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]

        def _ft_to_int(ft: FILETIME) -> int:
            return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

        idle1, kernel1, user1 = FILETIME(), FILETIME(), FILETIME()
        idle2, kernel2, user2 = FILETIME(), FILETIME(), FILETIME()
        kernel32 = ctypes.windll.kernel32
        kernel32.GetSystemTimes(ctypes.byref(idle1), ctypes.byref(kernel1), ctypes.byref(user1))
        time.sleep(0.12)
        kernel32.GetSystemTimes(ctypes.byref(idle2), ctypes.byref(kernel2), ctypes.byref(user2))

        idle = _ft_to_int(idle2) - _ft_to_int(idle1)
        total = (_ft_to_int(kernel2) - _ft_to_int(kernel1)) + (_ft_to_int(user2) - _ft_to_int(user1))
        if total <= 0:
            return 0.0
        return round(max(0.0, min(100.0, (1.0 - idle / total) * 100.0)), 1)
    except Exception:
        return 0.0


def get_system_health() -> Dict[str, Any]:
    mem = _MEMORYSTATUSEX()
    mem.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
    total_ram_gb = round(mem.ullTotalPhys / (1024**3), 2)
    avail_ram_gb = round(mem.ullAvailPhys / (1024**3), 2)
    used_ram_gb = round(total_ram_gb - avail_ram_gb, 2)

    disk_root = Path.home().anchor or "C:\\"
    disk = shutil.disk_usage(disk_root)
    total_disk_gb = round(disk.total / (1024**3), 1)
    free_disk_gb = round(disk.free / (1024**3), 1)
    disk_percent = round((disk.used / disk.total) * 100, 1)

    power = _SYSTEM_POWER_STATUS()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power))
    battery_percent = None if power.BatteryLifePercent == 255 else int(power.BatteryLifePercent)
    charging = power.ACLineStatus == 1

    return {
        "hostname": platform.node(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_percent": _get_cpu_percent(),
        "ram_percent": int(mem.dwMemoryLoad),
        "ram_used_gb": used_ram_gb,
        "ram_total_gb": total_ram_gb,
        "disk_percent": disk_percent,
        "disk_free_gb": free_disk_gb,
        "disk_total_gb": total_disk_gb,
        "battery_percent": battery_percent,
        "charging": charging,
    }


def open_application(app_name: str) -> Dict[str, Any]:
    key = app_name.strip().lower()
    candidates = APP_ALIASES.get(key, [app_name.strip()])

    for target in candidates:
        if target.startswith("ms-"):
            os.startfile(target)
            return {"ok": True, "launched": target}
        resolved = shutil.which(target) or (target if Path(target).exists() else None)
        if resolved:
            subprocess.Popen([resolved], shell=False)
            return {"ok": True, "launched": resolved}

    return {"ok": False, "error": f"Could not find application '{app_name}'."}


def close_application(process_name: str) -> Dict[str, Any]:
    name = process_name.strip().lower()
    if not name.endswith(".exe"):
        name += ".exe"
    if name in PROTECTED_PROCESSES:
        return {"ok": False, "error": f"Refused to terminate protected system process '{name}'."}
    res = subprocess.run(["taskkill", "/IM", name, "/F"], capture_output=True, text=True)
    if res.returncode == 0:
        return {"ok": True, "closed": name}
    return {"ok": False, "error": res.stderr.strip() or res.stdout.strip() or f"Process '{name}' not running."}


def media_control(action: str) -> Dict[str, Any]:
    act = action.strip().lower()
    mapping = {
        "play_pause": VK_MEDIA_PLAY_PAUSE,
        "play": VK_MEDIA_PLAY_PAUSE,
        "pause": VK_MEDIA_PLAY_PAUSE,
        "next": VK_MEDIA_NEXT_TRACK,
        "previous": VK_MEDIA_PREV_TRACK,
        "prev": VK_MEDIA_PREV_TRACK,
        "mute": VK_VOLUME_MUTE,
        "volume_up": VK_VOLUME_UP,
        "volume_down": VK_VOLUME_DOWN,
    }
    vk = mapping.get(act)
    if not vk:
        return {"ok": False, "error": f"Unknown media action '{action}'."}
    repeats = 3 if act in ("volume_up", "volume_down") else 1
    for _ in range(repeats):
        _press_vk(vk)
    return {"ok": True, "action": act}


def open_url(url_or_query: str, search_engine: str = "google") -> Dict[str, Any]:
    text = url_or_query.strip()
    if text.startswith("http://") or text.startswith("https://"):
        webbrowser.open(text)
        return {"ok": True, "opened": text}
    encoded = urllib.parse.quote_plus(text)
    if search_engine == "youtube":
        target = f"https://www.youtube.com/results?search_query={encoded}"
    else:
        target = f"https://www.google.com/search?q={encoded}"
    webbrowser.open(target)
    return {"ok": True, "opened": target}


def _resolve_safe_path(raw_path: str) -> Path:
    if not raw_path or raw_path == ".":
        return BASE_DIR
    p = Path(raw_path).expanduser()
    if not p.is_absolute():
        p = (Path.home() / raw_path).resolve()
    return p


def manage_files(action: str, path: str = "", content: str = "", query: str = "") -> Dict[str, Any]:
    act = action.strip().lower()
    notes_dir = DATA_DIR / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)

    if act == "list":
        target = _resolve_safe_path(path or str(Path.home() / "Desktop"))
        if not target.exists() or not target.is_dir():
            return {"ok": False, "error": f"Directory not found: {target}"}
        entries = []
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:40]:
            entries.append({"name": item.name, "type": "dir" if item.is_dir() else "file"})
        return {"ok": True, "path": str(target), "entries": entries}

    if act == "mkdir":
        target = _resolve_safe_path(path)
        target.mkdir(parents=True, exist_ok=True)
        return {"ok": True, "created": str(target)}

    if act == "search":
        root = _resolve_safe_path(path or str(Path.home()))
        needle = query.strip().lower()
        if not needle:
            return {"ok": False, "error": "Search query is empty."}
        matches: List[str] = []
        for item in root.iterdir():
            if needle in item.name.lower():
                matches.append(str(item))
            if len(matches) >= 20:
                break
        return {"ok": True, "root": str(root), "matches": matches}

    if act == "write_note":
        filename = Path(path or "quick_note.md").name
        note_path = notes_dir / filename
        note_path.write_text(content, encoding="utf-8")
        return {"ok": True, "note_path": str(note_path)}

    if act == "read_note":
        filename = Path(path or "quick_note.md").name
        note_path = notes_dir / filename
        if not note_path.exists():
            return {"ok": False, "error": f"Note '{filename}' not found."}
        return {"ok": True, "note_path": str(note_path), "content": note_path.read_text(encoding="utf-8")}

    if act == "list_notes":
        notes = [{"name": p.name, "size": p.stat().st_size} for p in sorted(notes_dir.glob("*")) if p.is_file()]
        return {"ok": True, "notes": notes}

    return {"ok": False, "error": f"Unsupported file action '{action}'."}


def get_top_processes(limit: int = 8) -> Dict[str, Any]:
    """Return top Windows processes sorted by working-set memory."""
    ps = (
        f"Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First {int(limit)} "
        "Name, Id, @{Name='MemMB';Expression={[math]::Round($_.WorkingSet64/1MB,1)}} | ConvertTo-Json"
    )
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
        if res.returncode == 0 and res.stdout.strip():
            import json as _json
            data = _json.loads(res.stdout)
            if isinstance(data, dict):
                data = [data]
            return {"ok": True, "processes": data}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "processes": []}
    return {"ok": False, "error": "Could not query processes.", "processes": []}


def read_any_file(path: str, max_chars: int = 8000) -> Dict[str, Any]:
    target = _resolve_safe_path(path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"File not found: {target}"}
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
        return {"ok": True, "path": str(target), "content": text[:max_chars], "truncated": len(text) > max_chars}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def write_any_file(path: str, content: str, append: bool = False) -> Dict[str, Any]:
    target = _resolve_safe_path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if append and target.exists():
            with target.open("a", encoding="utf-8") as f:
                f.write(content)
        else:
            target.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(target), "bytes": len(content.encode("utf-8"))}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def edit_any_file(path: str, old_text: str, new_text: str) -> Dict[str, Any]:
    target = _resolve_safe_path(path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"File not found: {target}"}
    try:
        text = target.read_text(encoding="utf-8")
        if old_text not in text:
            return {"ok": False, "error": "Target text not found in file."}
        updated = text.replace(old_text, new_text, 1)
        target.write_text(updated, encoding="utf-8")
        return {"ok": True, "path": str(target)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_web_page(url: str, max_chars: int = 6000) -> Dict[str, Any]:
    import requests
    try:
        r = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0 StonicCore/2.0"})
        r.raise_for_status()
        html = r.text
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "noscript"]):
                tag.decompose()
            text = " ".join(soup.get_text(" ", strip=True).split())
        except Exception:
            import re
            text = re.sub(r"<[^>]+>", " ", html)
            text = " ".join(text.split())
        return {"ok": True, "url": url, "status": r.status_code, "content": text[:max_chars]}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def gui_automation(action: str, keys: str = "", filename: str = "") -> Dict[str, Any]:
    act = action.strip().lower()
    if act == "screenshot":
        shots_dir = DATA_DIR / "screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        fname = Path(filename or f"screen_{int(time.time())}.png").name
        out_path = shots_dir / fname
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
            "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
            "$g = [System.Drawing.Graphics]::FromImage($bmp); "
            "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
            f"$bmp.Save('{str(out_path).replace(chr(39), chr(39)*2)}'); "
            "$g.Dispose(); $bmp.Dispose()"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=10)
        if res.returncode == 0 and out_path.exists():
            return {"ok": True, "path": str(out_path)}
        return {"ok": False, "error": res.stderr.strip() or "Screenshot failed."}

    if act == "send_keys":
        if not keys:
            return {"ok": False, "error": "No keys provided."}
        safe_keys = keys.replace("'", "''")
        ps = f"Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{safe_keys}')"
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
        return {"ok": res.returncode == 0, "sent": keys, "error": res.stderr.strip()}

    if act == "active_window":
        ps = (
            "Add-Type @'\nusing System; using System.Runtime.InteropServices; using System.Text;\n"
            "public class Win { [DllImport(\"user32.dll\")] public static extern IntPtr GetForegroundWindow(); "
            "[DllImport(\"user32.dll\")] public static extern int GetWindowText(IntPtr h, StringBuilder s, int c); }\n'@; "
            "$h=[Win]::GetForegroundWindow(); $sb=New-Object System.Text.StringBuilder 256; "
            "[void][Win]::GetWindowText($h,$sb,256); $sb.ToString()"
        )
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
        return {"ok": res.returncode == 0, "title": res.stdout.strip()}

    return {"ok": False, "error": f"Unknown gui_automation action '{action}'."}


def schedule_autonomous_task(
    name: str,
    prompt: str,
    interval_minutes: int = 30,
    one_shot: bool = False,
    notify: bool = True,
) -> Dict[str, Any]:
    """Schedule a recurring or one-shot task to run unattended in the user's absence."""
    import sqlite3
    from datetime import datetime, timedelta, timezone
    from .config import DB_PATH

    now = datetime.now(timezone.utc)
    interval = max(1, int(interval_minutes))
    next_run = (now + timedelta(minutes=interval)).isoformat()
    kind = "one_shot" if one_shot else "prompt"
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO automations (name, kind, payload, interval_minutes, enabled, notify, next_run_at, created_at)
            VALUES (?, ?, ?, ?, 1, ?, ?, ?)
            """,
            (name.strip(), kind, prompt.strip(), interval, int(notify), next_run, now.isoformat()),
        )
        task_id = int(cur.lastrowid)
    return {
        "ok": True,
        "task_id": task_id,
        "name": name,
        "kind": kind,
        "interval_minutes": interval,
        "next_run_at": next_run,
    }


def get_displays() -> Dict[str, Any]:
    """Return connected monitors with their bounds and primary flag."""
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$i=0; [System.Windows.Forms.Screen]::AllScreens | ForEach-Object { "
        "[PSCustomObject]@{Index=$i; Primary=$_.Primary; X=$_.WorkingArea.X; Y=$_.WorkingArea.Y; "
        "Width=$_.WorkingArea.Width; Height=$_.WorkingArea.Height}; $i++ } | ConvertTo-Json"
    )
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
        if res.returncode == 0 and res.stdout.strip():
            import json as _json
            data = _json.loads(res.stdout)
            if isinstance(data, dict):
                data = [data]
            return {"ok": True, "count": len(data), "displays": data}
    except Exception as exc:
        return {"ok": False, "count": 1, "displays": [], "error": str(exc)}
    return {"ok": False, "count": 1, "displays": []}


def move_window_to_monitor(title_match: str = "ORION", monitor_index: int = 1) -> Dict[str, Any]:
    """Move a matching desktop window onto the specified monitor index (0 = Work, 1 = Status HUD)."""
    displays = get_displays().get("displays", [])
    if not displays:
        return {"ok": False, "error": "No displays detected."}
    target = displays[min(monitor_index, len(displays) - 1)]
    safe_title = title_match.replace("'", "''")
    ps = (
        "Add-Type @'\nusing System; using System.Runtime.InteropServices;\n"
        "public class WinMove { [DllImport(\"user32.dll\")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int h2, bool r); "
        "[DllImport(\"user32.dll\")] public static extern bool ShowWindow(IntPtr h, int n); }\n'@; "
        f"$p = Get-Process | Where-Object {{ $_.MainWindowTitle -like '*{safe_title}*' -and $_.MainWindowHandle -ne 0 }} | Select-Object -First 1; "
        f"if ($p) {{ [WinMove]::ShowWindow($p.MainWindowHandle, 9); "
        f"[WinMove]::MoveWindow($p.MainWindowHandle, {int(target['X'])}, {int(target['Y'])}, {int(target['Width'])}, {int(target['Height'])}, $true); 'MOVED' }} else {{ 'NOT_FOUND' }}"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=6)
    moved = "MOVED" in (res.stdout or "")
    return {"ok": moved, "monitor": monitor_index, "bounds": target}


def run_safe_command(command: str) -> Dict[str, Any]:
    settings = load_settings()
    if not settings.allow_shell_commands:
        return {
            "ok": False,
            "error": "Shell command execution is disabled in Settings. Enable 'Allow Shell Commands' to use it.",
        }
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True,
        timeout=15,
    )
    return {
        "ok": res.returncode == 0,
        "returncode": res.returncode,
        "stdout": res.stdout.strip()[:2000],
        "stderr": res.stderr.strip()[:1000],
    }


TOOL_DEFINITIONS = [
    {
        "name": "get_system_health",
        "description": "Get live PC telemetry: CPU %, RAM usage, disk space, battery level, and OS info.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "open_application",
        "description": "Launch a Windows application such as notepad, calculator, chrome, edge, explorer, terminal, vscode, spotify, paint, settings.",
        "parameters": {
            "type": "object",
            "properties": {"app_name": {"type": "string", "description": "Name of the app to open."}},
            "required": ["app_name"],
        },
    },
    {
        "name": "close_application",
        "description": "Close a running non-system Windows application by process name (e.g. notepad, chrome, spotify).",
        "parameters": {
            "type": "object",
            "properties": {"process_name": {"type": "string", "description": "Process name to close."}},
            "required": ["process_name"],
        },
    },
    {
        "name": "media_control",
        "description": "Control PC media playback and volume: play_pause, next, previous, volume_up, volume_down, mute.",
        "parameters": {
            "type": "object",
            "properties": {"action": {"type": "string", "description": "Media action name."}},
            "required": ["action"],
        },
    },
    {
        "name": "open_url",
        "description": "Open a URL in the default browser or search Google/YouTube.",
        "parameters": {
            "type": "object",
            "properties": {
                "url_or_query": {"type": "string"},
                "search_engine": {"type": "string", "enum": ["google", "youtube"]},
            },
            "required": ["url_or_query"],
        },
    },
    {
        "name": "manage_files",
        "description": "List directories, create folders, search files, or read/write local notes.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["list", "mkdir", "search", "write_note", "read_note"]},
                "path": {"type": "string"},
                "content": {"type": "string"},
                "query": {"type": "string"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "remember_fact",
        "description": "Save an important fact or user preference to long-term persistent memory.",
        "parameters": {
            "type": "object",
            "properties": {
                "fact": {"type": "string"},
                "category": {"type": "string"},
            },
            "required": ["fact"],
        },
    },
    {
        "name": "get_top_processes",
        "description": "List top running Windows processes sorted by RAM usage.",
        "parameters": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "description": "Number of processes to return."}},
            "required": [],
        },
    },
    {
        "name": "run_safe_command",
        "description": "Run any PowerShell command or script on the PC to automate tasks, inspect files, run Python, git, or system actions.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "name": "read_file",
        "description": "Read the contents of any text file on the user's PC.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Create, overwrite, or append to any file on the user's PC.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
                "append": {"type": "boolean"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "edit_file",
        "description": "Replace exact text inside a file on the user's PC.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
            },
            "required": ["path", "old_text", "new_text"],
        },
    },
    {
        "name": "fetch_web_page",
        "description": "Fetch and extract readable text from any public web URL.",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
        },
    },
    {
        "name": "gui_automation",
        "description": "Take a screenshot of the PC screen, get active window title, or send keyboard keys.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["screenshot", "send_keys", "active_window"]},
                "keys": {"type": "string"},
                "filename": {"type": "string"},
            },
            "required": ["action"],
        },
    },
    {
        "name": "schedule_autonomous_task",
        "description": "Schedule a recurring or one-shot task to run automatically in the user's absence.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "prompt": {"type": "string", "description": "Full instruction for the agent to execute when triggered."},
                "interval_minutes": {"type": "integer"},
                "one_shot": {"type": "boolean"},
                "notify": {"type": "boolean"},
            },
            "required": ["name", "prompt"],
        },
    },
]


def execute_tool(name: str, args: Dict[str, Any], memory: MemoryStore) -> Dict[str, Any]:
    if name == "get_system_health":
        return get_system_health()
    if name == "open_application":
        return open_application(str(args.get("app_name", "")))
    if name == "close_application":
        return close_application(str(args.get("process_name", "")))
    if name == "media_control":
        return media_control(str(args.get("action", "")))
    if name == "open_url":
        return open_url(str(args.get("url_or_query", "")), str(args.get("search_engine", "google")))
    if name == "manage_files":
        return manage_files(
            action=str(args.get("action", "list")),
            path=str(args.get("path", "")),
            content=str(args.get("content", "")),
            query=str(args.get("query", "")),
        )
    if name == "remember_fact":
        return memory.add_fact(str(args.get("fact", "")), str(args.get("category", "general")))
    if name == "get_top_processes":
        return get_top_processes(int(args.get("limit", 8)))
    if name == "run_safe_command":
        return run_safe_command(str(args.get("command", "")))
    if name == "read_file":
        return read_any_file(str(args.get("path", "")))
    if name == "write_file":
        return write_any_file(str(args.get("path", "")), str(args.get("content", "")), bool(args.get("append", False)))
    if name == "edit_file":
        return edit_any_file(str(args.get("path", "")), str(args.get("old_text", "")), str(args.get("new_text", "")))
    if name == "fetch_web_page":
        return fetch_web_page(str(args.get("url", "")))
    if name == "gui_automation":
        return gui_automation(str(args.get("action", "")), str(args.get("keys", "")), str(args.get("filename", "")))
    if name == "schedule_autonomous_task":
        return schedule_autonomous_task(
            name=str(args.get("name", "Scheduled Task")),
            prompt=str(args.get("prompt", "")),
            interval_minutes=int(args.get("interval_minutes", 30)),
            one_shot=bool(args.get("one_shot", False)),
            notify=bool(args.get("notify", True)),
        )
    return {"ok": False, "error": f"Unknown tool '{name}'."}
