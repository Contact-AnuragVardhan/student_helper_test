"""
In-memory session state keyed by phone number; optional JSON persistence under data/sessions/.
"""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import SESSIONS_DIR

_sessions: dict[str, dict[str, Any]] = {}

# Set SESSION_PERSISTENCE=false to disable writing session files (memory only after load).
_PERSIST = os.environ.get("SESSION_PERSISTENCE", "true").lower() in (
    "1",
    "true",
    "yes",
    "",
)


def _normalize_student_id(phone: str) -> str:
    return (phone or "").strip()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _file_safe_suffix(student_id: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in student_id)


def _session_path(student_id: str) -> Path:
    return SESSIONS_DIR / f"session_{_file_safe_suffix(student_id)}.json"


def _default_session(student_id: str) -> dict[str, Any]:
    now = _now_iso()
    return {
        "student_id": student_id,
        "current_lesson_id": "",
        "current_lesson_file": "",
        "difficulty": "normal",
        "menu_state": "main_menu",
        "awaiting_lesson_selection": False,
        "awaiting_answer": False,
        "last_generated_questions": [],
        "last_question_batch_id": None,
        "last_explanation": "",
        "started_at": now,
        "updated_at": now,
    }


def _merge_with_defaults(student_id: str, data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return _default_session(student_id)
    base = _default_session(student_id)
    for key in base:
        if key in data:
            base[key] = data[key]
    if not isinstance(base.get("last_generated_questions"), list):
        base["last_generated_questions"] = []
    base["student_id"] = student_id
    if not base.get("started_at"):
        base["started_at"] = _now_iso()
    base["updated_at"] = base.get("updated_at") or _now_iso()
    return base


def _load_from_disk(student_id: str) -> dict[str, Any] | None:
    path = _session_path(student_id)
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    return _merge_with_defaults(student_id, raw)


def _persist(student_id: str, session_data: dict[str, Any]) -> None:
    if not _PERSIST:
        return
    try:
        SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
        path = _session_path(student_id)
        with path.open("w", encoding="utf-8") as f:
            json.dump(session_data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def load_session(student_id: str) -> dict[str, Any]:
    """
    Return session dict for this phone number (authoritative in-memory copy).
    Loads from disk on first access if present.
    """
    sid = _normalize_student_id(student_id)
    if not sid:
        return _default_session("")

    if sid not in _sessions:
        loaded = _load_from_disk(sid)
        _sessions[sid] = loaded if loaded is not None else _default_session(sid)

    return _sessions[sid]


def save_session(student_id: str, session_data: dict[str, Any]) -> None:
    """Merge keys into the session, refresh updated_at, persist if enabled."""
    sid = _normalize_student_id(student_id)
    if not sid:
        return

    current = dict(load_session(sid))
    current.update(session_data)
    current["student_id"] = sid
    current["updated_at"] = _now_iso()

    _sessions[sid] = current
    _persist(sid, current)


def reset_session(student_id: str) -> dict[str, Any]:
    """Clear session to defaults and overwrite persisted file when enabled."""
    sid = _normalize_student_id(student_id)
    if not sid:
        return _default_session("")

    fresh = _default_session(sid)
    _sessions[sid] = fresh
    _persist(sid, fresh)
    return fresh
