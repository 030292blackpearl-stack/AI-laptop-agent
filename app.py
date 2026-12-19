"""FastAPI server for Stonic Core — Local Autonomous Desktop AI Agent."""

from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.agent import _auto_select_provider, run_agent_turn
from core.autonomy import AutonomyEngine
from core.config import BASE_DIR, DEFAULT_PERSONAS, load_settings, save_settings
from core.memory import MemoryStore
from core.system_tools import (
    execute_tool,
    get_displays,
    get_system_health,
    get_top_processes,
    move_window_to_monitor,
)

STATIC_DIR = BASE_DIR / "static"

memory = MemoryStore()
autonomy = AutonomyEngine(agent_runner=lambda text, sid: run_agent_turn(text, sid, memory))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    autonomy.start()
    autonomy.log_activity("system", "Stonic Core Online", "Autonomous background engine started.")
    try:
        yield
    finally:
        autonomy.stop()


app = FastAPI(title="Padam's Agent — Personal Autonomous AI", version="3.1.0", lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"


class MemoryCreateRequest(BaseModel):
    fact: str
    category: str = "user"


class SettingsUpdateRequest(BaseModel):
    provider: Optional[str] = None
    ollama_url: Optional[str] = None
    ollama_model: Optional[str] = None
    openai_base_url: Optional[str] = None
    openai_api_key: Optional[str] = None
    openai_model: Optional[str] = None
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    active_persona: Optional[str] = None
    tts_enabled: Optional[bool] = None
    allow_shell_commands: Optional[bool] = None
    user_name: Optional[str] = None


class QuickActionRequest(BaseModel):
    tool: str
    args: dict = {}


class AutomationCreateRequest(BaseModel):
    name: str
    kind: str = "prompt"
    payload: str = ""
    interval_minutes: int = 30
    enabled: bool = True
    notify: bool = False


class AutomationToggleRequest(BaseModel):
    enabled: bool


class WorkspaceProfileRequest(BaseModel):
    profile: str


class TaskQueueRequest(BaseModel):
    tasks: str | list[str]


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.json")
def manifest() -> FileResponse:
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker() -> FileResponse:
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.get("/api/mobile-info")
def api_mobile_info() -> dict:
    import socket
    lan_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    return {"lan_ip": lan_ip}


@app.get("/api/health")
def api_health() -> dict:
    settings = load_settings()
    telemetry = get_system_health()
    tasks = autonomy.list_automations()
    active_tasks = sum(1 for t in tasks if t["enabled"])
    return {
        "status": "online",
        "agent_name": "Padam's Agent",
        "active_provider": _auto_select_provider(settings),
        "active_persona": settings.active_persona,
        "active_automations": active_tasks,
        "keep_active": autonomy.keep_awake.manual_enabled,
        "telemetry": telemetry,
    }


@app.post("/api/chat")
def api_chat(req: ChatRequest) -> dict:
    text = req.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    return run_agent_turn(user_text=text, session_id=req.session_id, memory=memory)


@app.get("/api/history")
def api_history(session_id: str = "default", limit: int = 30) -> dict:
    return {"messages": memory.get_recent_messages(session_id=session_id, limit=limit)}


@app.delete("/api/history")
def api_clear_history(session_id: str = "default") -> dict:
    memory.clear_messages(session_id=session_id)
    return {"cleared": True}


@app.get("/api/memories")
def api_list_memories() -> dict:
    return {"facts": memory.list_facts(limit=100)}


@app.post("/api/memories")
def api_add_memory(req: MemoryCreateRequest) -> dict:
    return memory.add_fact(req.fact, req.category)


@app.delete("/api/memories/{fact_id}")
def api_delete_memory(fact_id: int) -> dict:
    return {"deleted": memory.delete_fact(fact_id)}


@app.get("/api/personas")
def api_personas() -> dict:
    return {"personas": [asdict(p) for p in DEFAULT_PERSONAS.values()]}


@app.get("/api/settings")
def api_get_settings() -> dict:
    return load_settings().to_public_dict()


@app.post("/api/settings")
def api_update_settings(req: SettingsUpdateRequest) -> dict:
    settings = load_settings()
    data = req.model_dump(exclude_none=True)
    for k, v in data.items():
        if k in ("openai_api_key", "gemini_api_key") and v == "***":
            continue
        if hasattr(settings, k):
            setattr(settings, k, v)
    save_settings(settings)
    return settings.to_public_dict()


@app.post("/api/quick-action")
def api_quick_action(req: QuickActionRequest) -> dict:
    return execute_tool(req.tool, req.args, memory)


@app.get("/api/processes")
def api_processes(limit: int = 10) -> dict:
    return get_top_processes(limit=limit)


@app.get("/api/autonomy")
def api_get_autonomy() -> dict:
    return {
        "automations": autonomy.list_automations(),
        "activity": autonomy.list_activity(limit=35),
    }


@app.post("/api/autonomy")
def api_create_automation(req: AutomationCreateRequest) -> dict:
    return autonomy.create_automation(
        name=req.name,
        kind=req.kind,
        payload=req.payload,
        interval_minutes=req.interval_minutes,
        enabled=req.enabled,
        notify=req.notify,
    )


@app.post("/api/autonomy/{task_id}/toggle")
def api_toggle_automation(task_id: int, req: AutomationToggleRequest) -> dict:
    return {"ok": autonomy.toggle_automation(task_id, req.enabled)}


@app.post("/api/autonomy/{task_id}/run")
def api_run_automation(task_id: int) -> dict:
    return autonomy.run_task_now(task_id)


@app.delete("/api/autonomy/{task_id}")
def api_delete_automation(task_id: int) -> dict:
    return {"deleted": autonomy.delete_automation(task_id)}


@app.get("/api/queue")
def api_get_queue() -> dict:
    return {"tasks": autonomy.list_queue(limit=50)}


@app.post("/api/queue")
def api_enqueue_tasks(req: TaskQueueRequest) -> dict:
    res = autonomy.enqueue_task_list(req.tasks)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail="No valid tasks found in input.")
    return res


@app.delete("/api/queue")
def api_clear_queue() -> dict:
    return {"cleared": autonomy.clear_completed_queue()}


@app.get("/api/displays")
def api_displays() -> dict:
    return get_displays()


@app.post("/api/dual-monitor-layout")
def api_dual_monitor_layout() -> dict:
    displays = get_displays()
    count = displays.get("count", 1)
    if count >= 2:
        hud_move = move_window_to_monitor("Padam's Agent", monitor_index=1)
        return {
            "ok": True,
            "monitors": count,
            "hud_moved": hud_move.get("ok", False),
            "message": "Dual-monitor split active: Padam's Agent HUD on Monitor 2, Task Execution on Monitor 1.",
        }
    return {
        "ok": True,
        "monitors": count,
        "hud_moved": False,
        "message": "1 monitor detected. Connect a second screen to auto-split HUD (Monitor 2) and Work (Monitor 1).",
    }


@app.post("/api/keep-active")
def api_keep_active(req: AutomationToggleRequest) -> dict:
    autonomy.keep_awake.manual_enabled = req.enabled
    if req.enabled:
        autonomy.keep_awake.pulse(force=True)
    else:
        autonomy.keep_awake.release()
    return {"ok": True, "keep_active": autonomy.keep_awake.manual_enabled}


@app.post("/api/workspace-profile")
def api_workspace_profile(req: WorkspaceProfileRequest) -> dict:
    profile = req.profile.strip().lower()
    settings = load_settings()
    actions = []

    if profile == "deep_work":
        settings.active_persona = "mentor"
        save_settings(settings)
        actions.append(execute_tool("open_application", {"app_name": "vscode"}, memory))
        actions.append(execute_tool("open_application", {"app_name": "terminal"}, memory))
        msg = "Deep Work environment activated (Aegis Mentor + VS Code + Terminal)."
    elif profile == "research":
        settings.active_persona = "jarvis"
        save_settings(settings)
        actions.append(execute_tool("open_url", {"url_or_query": "https://scholar.google.com"}, memory))
        msg = "Research environment activated (Stonic Core + Scholar)."
    elif profile == "chill":
        settings.active_persona = "companion"
        save_settings(settings)
        actions.append(execute_tool("media_control", {"action": "play_pause"}, memory))
        msg = "Chill mode activated (Nova Companion + Media toggled)."
    elif profile == "maintenance":
        settings.active_persona = "jarvis"
        save_settings(settings)
        h = get_system_health()
        msg = f"Maintenance scan complete: CPU {h['cpu_percent']}%, RAM {h['ram_percent']}%, Disk {h['disk_free_gb']} GB free."
    else:
        raise HTTPException(status_code=400, detail="Unknown profile.")

    autonomy.log_activity("workspace", f"Profile: {profile}", msg)
    return {"ok": True, "profile": profile, "persona": settings.active_persona, "message": msg, "actions": actions}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app:app", host="0.0.0.0", port=8765, reload=False)
