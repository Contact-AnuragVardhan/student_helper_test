"""
Environment-driven settings for the LLM-first Student Assistant.
"""

import os
from pathlib import Path

# --- Base data layout (relative to project / cwd) ---
BASE_DATA_DIR = Path(os.environ.get("BASE_DATA_DIR", "data"))
LESSONS_DIR = BASE_DATA_DIR / "lessons"
STUDENT_PROGRESS_DIR = BASE_DATA_DIR / "student_progress"
SESSIONS_DIR = BASE_DATA_DIR / "sessions"
LOGS_DIR = BASE_DATA_DIR / "logs"
LOG_FILE = LOGS_DIR / "student_assistant.log"

# --- LLM (OpenAI-compatible) ---
LLM_PROVIDER = "openai_compatible"
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4.1-mini")
LLM_API_KEY = os.environ.get("LLM_API_KEY")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL")
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "30"))
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "800"))
USE_LLM = True

# --- WhatsApp Cloud API ---
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "student_bot_token")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID")
