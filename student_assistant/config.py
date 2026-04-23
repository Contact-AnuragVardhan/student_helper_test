import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
LESSONS_DIR = DATA_DIR / "lessons"
STUDENT_PROGRESS_DIR = DATA_DIR / "student_progress"
SESSIONS_DIR = DATA_DIR / "sessions"
LOGS_DIR = DATA_DIR / "logs"
LOG_FILE_PATH = LOGS_DIR / "student_assistant.log"


LLM_PROVIDER = "openai_compatible"
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4.1-mini")
LLM_API_KEY = os.environ.get("LLM_API_KEY")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL")
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "30"))
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "800"))
USE_LLM = os.environ.get("USE_LLM", "true").strip().lower() in {"1", "true", "yes", "y", "on"}


VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "student_bot_token")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID")

