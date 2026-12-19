"""Multi-backend AI Agent loop with tool calling and smart local intent fallback."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

import requests

from .config import DEFAULT_PERSONAS, AppSettings, load_settings
from .memory import MemoryStore
from .system_tools import APP_ALIASES, TOOL_DEFINITIONS, execute_tool


def _build_system_prompt(settings: AppSettings, memory: MemoryStore) -> str:
    persona = DEFAULT_PERSONAS.get(settings.active_persona, DEFAULT_PERSONAS["jarvis"])
    facts_block = memory.format_facts_for_prompt(limit=20)
    return (
        f"{persona.system_prompt}\n\n"
        f"User Name: {settings.user_name}\n"
        f"Known User Memories:\n{facts_block}\n\n"
        "Guidelines:\n"
        "- You have full desktop agent capabilities: PowerShell execution (`run_safe_command`), file read/write/edit (`read_file`, `write_file`, `edit_file`, `manage_files`), "
        "web page fetching (`fetch_web_page`), GUI screenshot/keys (`gui_automation`), app & media control, and background scheduling (`schedule_autonomous_task`).\n"
        "- When the user asks you to do something in their absence, periodically, or later, ALWAYS call `schedule_autonomous_task` so it runs unattended.\n"
        "- Chain multiple tools when needed to complete the full task end-to-end.\n"
        "- Keep responses concise, natural for voice playback, and accurate to tool outputs. Never fabricate tool results."
    )


def _auto_select_provider(settings: AppSettings) -> str:
    if settings.provider != "auto":
        return settings.provider
    if settings.gemini_api_key.strip():
        return "gemini"
    if settings.openai_api_key.strip():
        return "openai"
    try:
        r = requests.get(f"{settings.ollama_url.rstrip('/')}/api/tags", timeout=1.2)
        if r.ok:
            return "ollama"
    except Exception:
        pass
    return "local_only"


def _local_intent_router(
    user_text: str, settings: AppSettings, memory: MemoryStore
) -> Tuple[str, List[Dict[str, Any]]]:
    """Deterministic local command router when no external/local LLM is active."""
    text = user_text.strip()
    lower = text.lower()
    trace: List[Dict[str, Any]] = []

    def run(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        result = execute_tool(name, args, memory)
        trace.append({"tool": name, "args": args, "result": result})
        return result

    # 1. Remember fact
    mem_match = re.match(r"^(?:remember(?:\s+that)?|save\s+(?:fact|memory))\s+(.+)$", lower)
    if mem_match:
        fact_text = text[len(text) - len(mem_match.group(1)) :].strip()
        res = run("remember_fact", {"fact": fact_text, "category": "user"})
        return (f"Stored in long-term memory: \"{fact_text}\"." if res.get("saved") else "Could not save that memory."), trace

    # 1b. Schedule autonomous task in user's absence (check before immediate intents!)
    sched_match = re.search(r"(?:every\s+(\d+)\s+min(?:ute)?s?\s+(.+)|in\s+my\s+absence[,:\s]+(.+)|schedule\s+(.+))", lower)
    if sched_match:
        mins = int(sched_match.group(1)) if sched_match.group(1) else 30
        task_prompt = (sched_match.group(2) or sched_match.group(3) or sched_match.group(4) or text).strip()
        res = run(
            "schedule_autonomous_task",
            {"name": task_prompt[:48], "prompt": task_prompt, "interval_minutes": mins, "notify": True},
        )
        return (
            f"Scheduled autonomous task #{res['task_id']} ('{res['name']}') every {mins} min. "
            "It will run in the background even in your absence.",
            trace,
        )

    # 2. System health & processes
    if any(k in lower for k in ["processes", "using ram", "using memory", "running apps", "task list"]):
        p = run("get_top_processes", {"limit": 6})
        if p.get("ok") and p.get("processes"):
            summary = ", ".join(f"{x['Name']} ({x['MemMB']} MB)" for x in p["processes"][:6])
            return f"Top memory consumers: {summary}.", trace
        return "Unable to retrieve process list.", trace

    if any(k in lower for k in ["system health", "battery", "cpu", "ram", "memory usage", "disk", "pc status", "diagnostics"]):
        h = run("get_system_health", {})
        bat = f"{h['battery_percent']}% ({'charging' if h['charging'] else 'on battery'})" if h["battery_percent"] is not None else "AC power"
        return (
            f"System diagnostics for {h['hostname']}: CPU at {h['cpu_percent']}%, "
            f"RAM {h['ram_used_gb']} / {h['ram_total_gb']} GB ({h['ram_percent']}%), "
            f"Disk free {h['disk_free_gb']} GB, Power: {bat}.",
            trace,
        )

    # 3. Media & volume
    if any(k in lower for k in ["play music", "pause music", "play/pause", "resume music", "pause", "play"]):
        if "youtube" not in lower and "search" not in lower:
            run("media_control", {"action": "play_pause"})
            return "Toggled media playback.", trace
    if "next track" in lower or "next song" in lower or "skip" in lower:
        run("media_control", {"action": "next"})
        return "Skipped to the next track.", trace
    if "previous track" in lower or "prev song" in lower or "previous song" in lower:
        run("media_control", {"action": "previous"})
        return "Returned to the previous track.", trace
    if "volume up" in lower or "louder" in lower:
        run("media_control", {"action": "volume_up"})
        return "Increased system volume.", trace
    if "volume down" in lower or "quieter" in lower:
        run("media_control", {"action": "volume_down"})
        return "Decreased system volume.", trace
    if "mute" in lower:
        run("media_control", {"action": "mute"})
        return "Toggled audio mute.", trace

    # 4. Open / Close apps
    open_match = re.match(r"^(?:open|launch|start)\s+(.+)$", lower)
    if open_match:
        target = open_match.group(1).strip()
        if target.startswith("http://") or target.startswith("https://") or "." in target and " " not in target:
            url = target if target.startswith("http") else f"https://{target}"
            res = run("open_url", {"url_or_query": url})
            return f"Opened {res.get('opened', url)}.", trace
        app_key = next((k for k in APP_ALIASES if k in target), target)
        res = run("open_application", {"app_name": app_key})
        if res.get("ok"):
            return f"Launched {app_key}.", trace
        return f"I couldn't find '{target}' on this PC.", trace

    close_match = re.match(r"^(?:close|kill|quit|exit)\s+(.+)$", lower)
    if close_match:
        target = close_match.group(1).strip()
        res = run("close_application", {"process_name": target})
        if res.get("ok"):
            return f"Closed {res['closed']}.", trace
        return res.get("error", f"Could not close '{target}'."), trace

    # 5. Web search
    yt_match = re.search(r"(?:search\s+youtube\s+(?:for\s+)?|youtube\s+)(.+)$", lower)
    if yt_match:
        q = yt_match.group(1).strip()
        run("open_url", {"url_or_query": q, "search_engine": "youtube"})
        return f"Searching YouTube for \"{q}\".", trace

    search_match = re.search(r"(?:search\s+(?:google\s+)?(?:for\s+)?|look\s+up\s+)(.+)$", lower)
    if search_match:
        q = search_match.group(1).strip()
        run("open_url", {"url_or_query": q, "search_engine": "google"})
        return f"Searching Google for \"{q}\".", trace

    # 6. Files & notes
    if "list" in lower and ("desktop" in lower or "files" in lower or "folder" in lower):
        res = run("manage_files", {"action": "list", "path": ""})
        if res.get("ok"):
            names = ", ".join(e["name"] for e in res["entries"][:8])
            return f"Found {len(res['entries'])} items in {res['path']}: {names}.", trace
        return res.get("error", "Could not list files."), trace

    note_match = re.match(r"^(?:take\s+a\s+note|note)\s*:?\s+(.+)$", lower)
    if note_match:
        content = text[len(text) - len(note_match.group(1)) :].strip()
        res = run("manage_files", {"action": "write_note", "path": "quick_note.md", "content": content})
        return f"Saved note to {res.get('note_path')}.", trace

    # 6b. Screenshot / GUI
    if "screenshot" in lower or "capture screen" in lower:
        res = run("gui_automation", {"action": "screenshot"})
        if res.get("ok"):
            return f"Screenshot captured and saved to {res['path']}.", trace
        return res.get("error", "Screenshot failed."), trace

    # 6c. Run PowerShell command directly
    cmd_match = re.match(r"^(?:run|execute|powershell|cmd)\s+(.+)$", text, re.IGNORECASE)
    if cmd_match:
        cmd = cmd_match.group(1).strip()
        res = run("run_safe_command", {"command": cmd})
        if res.get("ok"):
            return res.get("stdout") or "Command executed successfully.", trace
        return res.get("error") or res.get("stderr") or "Command failed.", trace

    # 6e. Fetch web page
    fetch_match = re.match(r"^(?:fetch|scrape|read\s+url)\s+(https?://\S+)$", lower)
    if fetch_match:
        res = run("fetch_web_page", {"url": fetch_match.group(1)})
        if res.get("ok"):
            return f"Fetched {res['url']}:\n\n{res['content'][:1200]}", trace
        return res.get("error", "Failed to fetch URL."), trace

    # 6f. Read local file
    read_match = re.match(r"^read\s+file\s+(.+)$", text, re.IGNORECASE)
    if read_match:
        res = run("read_file", {"path": read_match.group(1).strip()})
        if res.get("ok"):
            return f"Contents of {res['path']}:\n\n{res['content'][:1500]}", trace
        return res.get("error", "Failed to read file."), trace

    # 7. Greeting / fallback
    if any(g in lower for g in ["hello", "hi", "hey", "who are you", "status"]):
        persona = DEFAULT_PERSONAS.get(settings.active_persona, DEFAULT_PERSONAS["jarvis"])
        return (
            f"{persona.name} online, {settings.user_name}. Local command mode is active—ask me to check system health, "
            "open or close apps, control media, search the web, or remember facts. "
            "For open-ended AI chat, start Ollama locally or add an OpenAI/Gemini key in Settings.",
            trace,
        )

    return (
        "Local command mode is active (no Ollama or API key detected). "
        "Try commands like 'system health', 'open notepad', 'volume up', 'search youtube for lofi', "
        "or configure Ollama / OpenAI / Gemini in Settings for full conversational AI.",
        trace,
    )


def _call_openai_compatible(
    messages: List[Dict[str, Any]], settings: AppSettings, memory: MemoryStore
) -> Tuple[str, List[Dict[str, Any]]]:
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    tools = [{"type": "function", "function": t} for t in TOOL_DEFINITIONS]
    trace: List[Dict[str, Any]] = []
    conv = list(messages)

    for _ in range(10):
        payload = {
            "model": settings.openai_model,
            "messages": conv,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.6,
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=45)
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return (msg.get("content") or "").strip(), trace

        conv.append(msg)
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            fn_args = json.loads(tc["function"].get("arguments") or "{}")
            result = execute_tool(fn_name, fn_args, memory)
            trace.append({"tool": fn_name, "args": fn_args, "result": result})
            conv.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result),
                }
            )
    return "Completed tool actions.", trace


def _call_ollama(
    messages: List[Dict[str, Any]], settings: AppSettings, memory: MemoryStore
) -> Tuple[str, List[Dict[str, Any]]]:
    url = f"{settings.ollama_url.rstrip('/')}/api/chat"
    tools = [{"type": "function", "function": t} for t in TOOL_DEFINITIONS]
    trace: List[Dict[str, Any]] = []
    conv = list(messages)

    for _ in range(10):
        payload = {
            "model": settings.ollama_model,
            "messages": conv,
            "tools": tools,
            "stream": False,
        }
        resp = requests.post(url, json=payload, timeout=60)
        resp.raise_for_status()
        msg = resp.json().get("message", {})
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return (msg.get("content") or "").strip(), trace

        conv.append(msg)
        for tc in tool_calls:
            fn = tc.get("function", {})
            fn_name = fn.get("name", "")
            fn_args = fn.get("arguments") or {}
            if isinstance(fn_args, str):
                fn_args = json.loads(fn_args)
            result = execute_tool(fn_name, fn_args, memory)
            trace.append({"tool": fn_name, "args": fn_args, "result": result})
            conv.append({"role": "tool", "content": json.dumps(result)})
    return "Completed tool actions.", trace


def _call_gemini(
    system_prompt: str,
    history: List[Dict[str, Any]],
    user_text: str,
    settings: AppSettings,
    memory: MemoryStore,
) -> Tuple[str, List[Dict[str, Any]]]:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    contents: List[Dict[str, Any]] = []
    for m in history[-10:]:
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    trace: List[Dict[str, Any]] = []
    tools_payload = [{"functionDeclarations": TOOL_DEFINITIONS}]

    for _ in range(10):
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "tools": tools_payload,
        }
        resp = requests.post(url, json=payload, timeout=45)
        resp.raise_for_status()
        data = resp.json()
        candidate = data["candidates"][0]["content"]
        parts = candidate.get("parts", [])
        fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        if not fn_calls:
            text_parts = [p.get("text", "") for p in parts if "text" in p]
            return "\n".join(text_parts).strip(), trace

        contents.append({"role": "model", "parts": parts})
        resp_parts = []
        for fc in fn_calls:
            fn_name = fc["name"]
            fn_args = fc.get("args") or {}
            result = execute_tool(fn_name, fn_args, memory)
            trace.append({"tool": fn_name, "args": fn_args, "result": result})
            resp_parts.append({"functionResponse": {"name": fn_name, "response": {"result": result}}})
        contents.append({"role": "user", "parts": resp_parts})

    return "Completed tool actions.", trace


def run_agent_turn(
    user_text: str,
    session_id: str = "default",
    memory: Optional[MemoryStore] = None,
) -> Dict[str, Any]:
    mem = memory or MemoryStore()
    settings = load_settings()
    history = mem.get_recent_messages(session_id=session_id, limit=14)
    mem.add_message(session_id=session_id, role="user", content=user_text)

    provider = _auto_select_provider(settings)
    system_prompt = _build_system_prompt(settings, mem)

    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for item in history:
        messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_text})

    reply = ""
    trace: List[Dict[str, Any]] = []
    used_provider = provider

    try:
        if provider == "openai":
            reply, trace = _call_openai_compatible(messages, settings, mem)
        elif provider == "ollama":
            reply, trace = _call_ollama(messages, settings, mem)
        elif provider == "gemini":
            reply, trace = _call_gemini(system_prompt, history, user_text, settings, mem)
        else:
            reply, trace = _local_intent_router(user_text, settings, mem)
    except Exception as exc:
        # Graceful fallback to local intent router if remote/local LLM errors out
        used_provider = f"local_fallback ({provider} error)"
        reply, trace = _local_intent_router(user_text, settings, mem)
        if not trace:
            reply = f"{reply}\n\n[Note: {provider} call failed: {exc}]"

    mem.add_message(session_id=session_id, role="assistant", content=reply, tool_trace=trace)
    return {
        "reply": reply,
        "provider": used_provider,
        "persona": settings.active_persona,
        "tool_trace": trace,
    }
