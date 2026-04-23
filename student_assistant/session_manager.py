import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from config import SESSIONS_DIR


class SessionManagerError(Exception):
    pass


_SESSIONS: Dict[str, Dict[str, Any]] = {}


def load_session(student_id: str) -> Dict[str, Any]:
    """
    Load a session from memory if present, otherwise from disk if available,
    otherwise create a new default session.
    """
    sid = str(student_id).strip()
    if not sid:
        raise SessionManagerError("student_id is required.")

    if sid in _SESSIONS:
        return _SESSIONS[sid]

    session = _load_session_from_disk(sid) or _default_session(sid)
    _SESSIONS[sid] = session
    return session


def save_session(student_id: str, session_data: Dict[str, Any]) -> None:
    sid = str(student_id).strip()
    if not sid:
        raise SessionManagerError("student_id is required.")
    if not isinstance(session_data, dict):
        raise SessionManagerError("session_data must be a dict.")

    session = deepcopy(session_data)
    session["student_id"] = sid
    session["updated_at"] = _now_iso()
    if not session.get("started_at"):
        session["started_at"] = _now_iso()

    _SESSIONS[sid] = session
    _save_session_to_disk(sid, session)


def reset_session(student_id: str) -> Dict[str, Any]:
    sid = str(student_id).strip()
    if not sid:
        raise SessionManagerError("student_id is required.")

    session = _default_session(sid)
    _SESSIONS[sid] = session
    _save_session_to_disk(sid, session)
    return session


def _default_session(student_id: str) -> Dict[str, Any]:
    now = _now_iso()
    return {
        "student_id": student_id,
        "current_lesson_id": None,
        "current_lesson_file": None,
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


def _session_file_path(student_id: str) -> Path:
    safe = _sanitize_student_id(student_id)
    return Path(SESSIONS_DIR) / f"session_{safe}.json"


def _load_session_from_disk(student_id: str) -> Dict[str, Any] | None:
    path = _session_file_path(student_id)
    if not path.exists():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        data["student_id"] = student_id
        # Ensure required keys exist (non-destructive defaults).
        defaults = _default_session(student_id)
        for k, v in defaults.items():
            data.setdefault(k, v)
        return data
    except Exception:
        return None


def _save_session_to_disk(student_id: str, session: Dict[str, Any]) -> None:
    path = _session_file_path(student_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        raise SessionManagerError(f"Could not save session: {str(e)}") from e


def _sanitize_student_id(student_id: str) -> str:
    """
    Keep filenames safe and stable.
    Example: +14155550123 -> 14155550123
    """
    s = str(student_id)
    out = []
    for ch in s:
        if ch.isdigit():
            out.append(ch)
    return "".join(out) or "unknown"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

