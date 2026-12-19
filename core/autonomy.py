"""Autonomous background scheduler, system watchers, and unattended task engine."""

from __future__ import annotations

import ctypes
import shutil
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .config import DATA_DIR, DB_PATH
from .system_tools import get_system_health

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002
MOUSEEVENTF_MOVE = 0x0001


class KeepAwakeManager:
    """Keeps Windows awake and registers periodic input activity while ORION works."""

    def __init__(self) -> None:
        self.manual_enabled: bool = True
        self._last_pulse: float = 0.0

    def pulse(self, force: bool = False) -> None:
        now = time.time()
        if not force and (now - self._last_pulse) < 25:
            return
        self._last_pulse = now
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
            )
            # Minimal 1px-and-back relative mouse move so Windows idle timer stays reset
            u32 = ctypes.windll.user32
            u32.mouse_event(MOUSEEVENTF_MOVE, 1, 0, 0, 0)
            time.sleep(0.02)
            u32.mouse_event(MOUSEEVENTF_MOVE, -1, 0, 0, 0)
        except Exception:
            pass

    def release(self) -> None:
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        except Exception:
            pass


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def send_windows_notification(title: str, message: str) -> None:
    """Fire a lightweight Windows balloon notification without external dependencies."""
    try:
        safe_title = title.replace("'", "''")[:64]
        safe_msg = message.replace("'", "''")[:200]
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; "
            "$n.Icon = [System.Drawing.SystemIcons]::Information; "
            "$n.Visible = $true; "
            f"$n.ShowBalloonTip(4000, '{safe_title}', '{safe_msg}', [System.Windows.Forms.ToolTipIcon]::Info); "
            "Start-Sleep -Milliseconds 500; $n.Dispose()"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def organize_downloads_folder() -> Dict[str, Any]:
    """Sort top-level files in ~/Downloads into clean category folders."""
    downloads = Path.home() / "Downloads"
    if not downloads.exists():
        return {"ok": False, "error": "Downloads folder not found."}

    categories = {
        "Documents": {".pdf", ".docx", ".doc", ".txt", ".md", ".xlsx", ".csv", ".pptx"},
        "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
        "Installers": {".exe", ".msi", ".msix"},
        "Media": {".mp3", ".wav", ".mp4", ".mkv", ".mov"},
    }
    moved = 0
    for item in downloads.iterdir():
        if not item.is_file():
            continue
        ext = item.suffix.lower()
        target_cat = "Other"
        for cat, exts in categories.items():
            if ext in exts:
                target_cat = cat
                break
        dest_dir = downloads / target_cat
        dest_dir.mkdir(exist_ok=True)
        dest = dest_dir / item.name
        if not dest.exists():
            shutil.move(str(item), str(dest))
            moved += 1
    return {"ok": True, "moved_files": moved, "path": str(downloads)}


class AutonomyEngine:
    def __init__(
        self,
        agent_runner: Optional[Callable[[str, str], Dict[str, Any]]] = None,
        db_path: Path = DB_PATH,
    ) -> None:
        self.db_path = db_path
        self.agent_runner = agent_runner
        self.keep_awake = KeepAwakeManager()
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="orion-worker")
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._init_db()
        self._seed_defaults()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS automations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'prompt',
                    payload TEXT NOT NULL DEFAULT '',
                    interval_minutes INTEGER NOT NULL DEFAULT 30,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    notify INTEGER NOT NULL DEFAULT 0,
                    last_run_at TEXT,
                    next_run_at TEXT,
                    last_status TEXT DEFAULT 'pending',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS activity_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ok',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    output TEXT DEFAULT '',
                    tool_trace TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT
                );
                """
            )

    def _seed_defaults(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM automations").fetchone()[0]
            if count > 0:
                return
            now = _utc_now()
            defaults = [
                (
                    "System Health Sentinel",
                    "health_check",
                    "Monitor CPU, RAM, and Disk usage and log diagnostics.",
                    15,
                    1,
                    0,
                    _iso(now + timedelta(minutes=1)),
                ),
                (
                    "Battery & Power Guardian",
                    "battery_guard",
                    "Alert when battery drops below 20% while unplugged.",
                    5,
                    1,
                    1,
                    _iso(now + timedelta(minutes=1)),
                ),
                (
                    "Unattended Work Briefing",
                    "daily_briefing",
                    "Generate a concise system + notes briefing in data/notes/daily_briefing.md.",
                    60,
                    1,
                    0,
                    _iso(now + timedelta(minutes=2)),
                ),
                (
                    "Downloads Auto-Organizer",
                    "organize_downloads",
                    "Sort loose files in ~/Downloads into Documents, Images, Installers, Archives, Media.",
                    60,
                    0,
                    1,
                    _iso(now + timedelta(minutes=60)),
                ),
            ]
            for name, kind, payload, interval, enabled, notify, next_run in defaults:
                conn.execute(
                    """
                    INSERT INTO automations (name, kind, payload, interval_minutes, enabled, notify, next_run_at, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (name, kind, payload, interval, enabled, notify, next_run, _iso(now)),
                )

    def log_activity(self, source: str, title: str, detail: str, status: str = "ok") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO activity_log (source, title, detail, status, created_at) VALUES (?, ?, ?, ?, ?)",
                (source, title, detail[:1500], status, _iso(_utc_now())),
            )

    def list_automations(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM automations ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def list_activity(self, limit: int = 40) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def create_automation(
        self,
        name: str,
        kind: str = "prompt",
        payload: str = "",
        interval_minutes: int = 30,
        enabled: bool = True,
        notify: bool = False,
    ) -> Dict[str, Any]:
        now = _utc_now()
        interval = max(1, int(interval_minutes))
        next_run = _iso(now + timedelta(minutes=interval))
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO automations (name, kind, payload, interval_minutes, enabled, notify, next_run_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name.strip(), kind, payload.strip(), interval, int(enabled), int(notify), next_run, _iso(now)),
            )
            task_id = int(cur.lastrowid)
        self.log_activity("scheduler", f"Created task: {name}", f"Runs every {interval}m ({kind}).")
        return {"id": task_id, "name": name}

    def toggle_automation(self, task_id: int, enabled: bool) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE automations SET enabled = ? WHERE id = ?", (int(enabled), task_id)
            )
            return cur.rowcount > 0

    def delete_automation(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM automations WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    @staticmethod
    def parse_task_list(raw_text: str) -> List[str]:
        """Parse newline-separated, numbered, Markdown checklist, or JSON array task lists."""
        import json as _json
        import re as _re

        text = raw_text.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                arr = _json.loads(text)
                if isinstance(arr, list):
                    return [str(x).strip() for x in arr if str(x).strip()]
            except Exception:
                pass

        tasks: List[str] = []
        for line in text.splitlines():
            cleaned = line.strip()
            if not cleaned or cleaned.startswith("#"):
                continue
            cleaned = _re.sub(r"^(?:[-*•]\s*(?:\[[ xX]\]\s*)?|\d+[.)]\s*)", "", cleaned).strip()
            if cleaned:
                tasks.append(cleaned)
        return tasks

    def enqueue_task_list(self, raw_tasks: str | List[str]) -> Dict[str, Any]:
        items = raw_tasks if isinstance(raw_tasks, list) else self.parse_task_list(raw_tasks)
        items = [t.strip() for t in items if t and t.strip()]
        if not items:
            return {"ok": False, "added": 0, "tasks": []}

        now = _iso(_utc_now())
        created = []
        with self._connect() as conn:
            for item in items:
                title = item[:64] + ("..." if len(item) > 64 else "")
                cur = conn.execute(
                    "INSERT INTO task_queue (title, prompt, status, created_at) VALUES (?, ?, 'queued', ?)",
                    (title, item, now),
                )
                created.append({"id": int(cur.lastrowid), "title": title, "prompt": item, "status": "queued"})

        self.log_activity("queue", f"Queued {len(created)} task(s)", "Autonomous worker will execute them sequentially.")
        return {"ok": True, "added": len(created), "tasks": created}

    def list_queue(self, limit: int = 50) -> List[Dict[str, Any]]:
        import json as _json

        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM task_queue ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["tool_trace"] = _json.loads(d.get("tool_trace") or "[]")
            except Exception:
                d["tool_trace"] = []
            out.append(d)
        return out

    def clear_completed_queue(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM task_queue WHERE status IN ('completed', 'failed')")
            return int(cur.rowcount)

    def _write_queue_report(self) -> None:
        notes_dir = DATA_DIR / "notes"
        notes_dir.mkdir(parents=True, exist_ok=True)
        report_path = notes_dir / "task_queue_results.md"
        items = list(reversed(self.list_queue(limit=30)))
        lines = [f"# Autonomous Task Queue Report ({datetime.now().strftime('%Y-%m-%d %H:%M')})\n"]
        for it in items:
            lines.append(f"## [{it['status'].upper()}] #{it['id']}: {it['prompt']}")
            if it.get("output"):
                lines.append(f"{it['output']}\n")
        report_path.write_text("\n".join(lines), encoding="utf-8")

    def _execute_single_queued_task(self, task: Dict[str, Any]) -> None:
        import json as _json

        task_id = task["id"]
        status = "completed"
        output = ""
        trace: List[Dict[str, Any]] = []
        try:
            if self.agent_runner:
                res = self.agent_runner(task["prompt"], f"queue_{task_id}")
                output = res.get("reply", "Completed.")
                trace = res.get("tool_trace", [])
            else:
                output = "No agent runner attached."
                status = "failed"
        except Exception as exc:
            status = "failed"
            output = f"Execution error: {exc}"

        with self._connect() as conn:
            conn.execute(
                "UPDATE task_queue SET status = ?, output = ?, tool_trace = ?, completed_at = ? WHERE id = ?",
                (status, output, _json.dumps(trace), _iso(_utc_now()), task_id),
            )

        self.log_activity(
            "queue",
            f"Task #{task_id} {status}: {task['title']}",
            output[:240],
            status="ok" if status == "completed" else "error",
        )
        self._write_queue_report()

        with self._connect() as conn:
            remaining = conn.execute(
                "SELECT COUNT(*) FROM task_queue WHERE status IN ('queued', 'running')"
            ).fetchone()[0]
        if remaining == 0:
            send_windows_notification("Padam's Agent — All Tasks Complete", f"Finished '{task['title']}' and saved report.")

    def _process_queued_tasks_parallel(self) -> bool:
        """Dispatch up to 4 queued tasks concurrently."""
        with self._connect() as conn:
            running_count = conn.execute(
                "SELECT COUNT(*) FROM task_queue WHERE status = 'running'"
            ).fetchone()[0]
            slots = max(0, 4 - int(running_count))
            if slots == 0:
                return True
            rows = conn.execute(
                "SELECT * FROM task_queue WHERE status = 'queued' ORDER BY id ASC LIMIT ?",
                (slots,),
            ).fetchall()
            if not rows:
                return running_count > 0
            now = _iso(_utc_now())
            tasks = [dict(r) for r in rows]
            for t in tasks:
                conn.execute(
                    "UPDATE task_queue SET status = 'running', started_at = ? WHERE id = ?",
                    (now, t["id"]),
                )

        for t in tasks:
            self._executor.submit(self._execute_single_queued_task, t)
        return True

    def execute_automation(self, task: Dict[str, Any]) -> Dict[str, Any]:
        kind = task["kind"]
        name = task["name"]
        payload = task["payload"]
        status = "ok"
        detail = ""

        try:
            if kind == "health_check":
                h = get_system_health()
                detail = (
                    f"CPU {h['cpu_percent']}% | RAM {h['ram_percent']}% ({h['ram_used_gb']}/{h['ram_total_gb']} GB) | "
                    f"Disk {h['disk_free_gb']} GB free"
                )
                if h["ram_percent"] >= 90 or h["cpu_percent"] >= 92:
                    status = "warn"
                    if task.get("notify"):
                        send_windows_notification("Stonic Core — High Load", detail)
            elif kind == "battery_guard":
                h = get_system_health()
                bat = h.get("battery_percent")
                if bat is None:
                    detail = "AC Power (no battery telemetry)."
                elif bat <= 20 and not h.get("charging"):
                    status = "warn"
                    detail = f"Low battery warning: {bat}% remaining (unplugged)."
                    if task.get("notify"):
                        send_windows_notification("Stonic Core — Low Battery", detail)
                else:
                    detail = f"Battery healthy: {bat}% ({'charging' if h.get('charging') else 'on battery'})."
            elif kind == "organize_downloads":
                res = organize_downloads_folder()
                detail = f"Sorted {res.get('moved_files', 0)} file(s) in Downloads."
                if not res.get("ok"):
                    status = "error"
                    detail = res.get("error", "Failed")
                elif task.get("notify") and res.get("moved_files", 0) > 0:
                    send_windows_notification("Stonic Core — Downloads Sorted", detail)
            elif kind == "daily_briefing":
                h = get_system_health()
                notes_dir = DATA_DIR / "notes"
                notes_dir.mkdir(parents=True, exist_ok=True)
                brief_path = notes_dir / "daily_briefing.md"
                stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
                content = (
                    f"# Stonic Core Briefing ({stamp})\n\n"
                    f"- **Host**: {h['hostname']} ({h['os']})\n"
                    f"- **CPU**: {h['cpu_percent']}%\n"
                    f"- **RAM**: {h['ram_used_gb']} / {h['ram_total_gb']} GB ({h['ram_percent']}%)\n"
                    f"- **Disk Free**: {h['disk_free_gb']} GB\n"
                )
                brief_path.write_text(content, encoding="utf-8")
                detail = f"Updated briefing at {brief_path.name}."
            else:
                # Custom AI prompt task
                if self.agent_runner:
                    res = self.agent_runner(payload or name, "autonomous")
                    detail = res.get("reply", "Executed.")
                    if task.get("notify"):
                        send_windows_notification(f"Stonic Core — {name}", detail[:140])
                else:
                    detail = "No agent runner attached."
        except Exception as exc:
            status = "error"
            detail = str(exc)

        now = _utc_now()
        next_run = _iso(now + timedelta(minutes=max(1, int(task["interval_minutes"]))))
        still_enabled = 0 if kind == "one_shot" else int(task.get("enabled", 1))
        with self._connect() as conn:
            conn.execute(
                "UPDATE automations SET last_run_at = ?, next_run_at = ?, last_status = ?, enabled = ? WHERE id = ?",
                (_iso(now), next_run, status, still_enabled, task["id"]),
            )
        self.log_activity("autonomous", name, detail, status=status)
        return {"ok": status != "error", "status": status, "detail": detail}

    def run_task_now(self, task_id: int) -> Dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM automations WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return {"ok": False, "error": "Task not found."}
        return self.execute_automation(dict(row))

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            did_queue = False
            try:
                did_queue = self._process_queued_tasks_parallel()
                if self.keep_awake.manual_enabled or did_queue:
                    self.keep_awake.pulse()
                now_iso = _iso(_utc_now())
                with self._connect() as conn:
                    due = conn.execute(
                        "SELECT * FROM automations WHERE enabled = 1 AND (next_run_at IS NULL OR next_run_at <= ?)",
                        (now_iso,),
                    ).fetchall()
                for row in due:
                    if self._stop_event.is_set():
                        break
                    self.execute_automation(dict(row))
            except Exception as exc:
                self.log_activity("scheduler", "Scheduler loop error", str(exc), status="error")
            self._stop_event.wait(2 if did_queue else 5)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="orion-autonomy")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self.keep_awake.release()
