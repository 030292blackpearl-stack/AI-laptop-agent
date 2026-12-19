# Stonic Core — Local Desktop AI Agent

A local, Windows-native desktop AI agent reverse-engineered from the core pillars of [stonicai.com](https://stonicai.com/): **cinematic sci-fi HUD**, **voice & text interaction**, **persistent long-term memory**, **customizable personas**, and **PC OS automation**.

## Architecture

- **`app.py`** — FastAPI backend serving the HUD and REST endpoints (`/api/health`, `/api/chat`, `/api/history`, `/api/memories`, `/api/personas`, `/api/settings`, `/api/quick-action`).
- **`core/agent.py`** — Multi-backend agent loop supporting **Ollama** (100% local LLM), **OpenAI-compatible**, **Google Gemini**, and a built-in **Local Intent Router** fallback so PC commands work immediately with zero API keys.
- **`core/system_tools.py`** — Windows-native telemetry (`ctypes` RAM, CPU, Battery, Disk) and desktop automation (`open_application`, `close_application`, `media_control`, `open_url`, `manage_files`, `remember_fact`, `run_safe_command`).
- **`core/memory.py`** — SQLite-backed persistent conversation history and long-term user facts (`data/stonic_memory.db`).
- **`core/config.py`** — Personas (`Stonic Core`, `Aegis Mentor`, `Nova Companion`) and runtime settings (`data/settings.json`).
- **`static/`** — Dark glassmorphic sci-fi HUD with an animated Canvas reactor orb, Web Speech API voice input/output, live telemetry bars, and Memory/Settings modals.
- **`launch_desktop.py` / `start_stonic.bat`** — Launches the local server and opens the HUD as a standalone Edge/Chrome `--app` desktop window.

## Quick Start

1. Double-click `start_stonic.bat` or run:
   ```powershell
   python launch_desktop.py
   ```
2. (Optional) For full conversational AI offline, install [Ollama](https://ollama.com/) and pull a tool-capable model (e.g. `ollama pull llama3.2`), or enter an OpenAI / Gemini API key in **⚙ Settings** inside the app.
