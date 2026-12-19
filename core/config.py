"""Configuration, personas, and runtime settings for Stonic Core."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_PATH = DATA_DIR / "settings.json"
DB_PATH = DATA_DIR / "stonic_memory.db"


@dataclass
class Persona:
    id: str
    name: str
    tagline: str
    accent: str
    voice_rate: float
    voice_pitch: float
    system_prompt: str


DEFAULT_PERSONAS: Dict[str, Persona] = {
    "jarvis": Persona(
        id="jarvis",
        name="Padam's Agent",
        tagline="Padam's personal autonomous AI",
        accent="#00e5ff",
        voice_rate=1.05,
        voice_pitch=0.95,
        system_prompt=(
            "You are Padam's Agent, a crisp, witty, autonomous desktop AI agent running inside Padam's Windows PC. "
            "You speak concisely, proactively use your desktop tools when asked to control the PC, "
            "and reference remembered user facts naturally."
        ),
    ),
    "mentor": Persona(
        id="mentor",
        name="Aegis Mentor",
        tagline="Calm, structured, analytical",
        accent="#8b5cf6",
        voice_rate=0.98,
        voice_pitch=0.92,
        system_prompt=(
            "You are Aegis Mentor, a calm, analytical, and structured AI advisor on the user's PC. "
            "Break down complex problems clearly, verify system state with tools before assuming, and keep answers focused."
        ),
    ),
    "companion": Persona(
        id="companion",
        name="Nova Companion",
        tagline="Warm, conversational, supportive",
        accent="#10b981",
        voice_rate=1.02,
        voice_pitch=1.06,
        system_prompt=(
            "You are Nova, a warm, upbeat, and supportive AI companion living on the user's laptop. "
            "Keep conversations natural, remember personal details, and help with everyday PC tasks effortlessly."
        ),
    ),
}


@dataclass
class AppSettings:
    provider: str = "auto"  # auto | ollama | openai | gemini | local_only
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    active_persona: str = "jarvis"
    tts_enabled: bool = True
    allow_shell_commands: bool = True
    user_name: str = os.environ.get("USERNAME", "Commander")

    def to_public_dict(self) -> dict:
        data = asdict(self)
        data["openai_api_key"] = "***" if self.openai_api_key else ""
        data["gemini_api_key"] = "***" if self.gemini_api_key else ""
        return data


def load_settings() -> AppSettings:
    if SETTINGS_PATH.exists():
        try:
            raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            valid = {k: v for k, v in raw.items() if k in AppSettings.__dataclass_fields__}
            return AppSettings(**valid)
        except Exception:
            pass
    return AppSettings()


def save_settings(settings: AppSettings) -> None:
    SETTINGS_PATH.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
