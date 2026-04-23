import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from config import STUDENT_PROGRESS_DIR


class ProgressTrackerError(Exception):
    pass


def load_progress(student_id: str) -> Dict[str, Any]:
    sid = str(student_id).strip()
    if not sid:
        raise ProgressTrackerError("student_id is required.")

    path = _progress_file_path(sid)
    if not path.exists():
        return _default_progress(sid)

    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return _default_progress(sid)
        data["student_id"] = sid
        data.setdefault("lessons", {})
        data.setdefault("updated_at", _now_iso())
        return data
    except Exception:
        return _default_progress(sid)


def save_progress(student_id: str, progress_data: Dict[str, Any]) -> None:
    sid = str(student_id).strip()
    if not sid:
        raise ProgressTrackerError("student_id is required.")
    if not isinstance(progress_data, dict):
        raise ProgressTrackerError("progress_data must be a dict.")

    data = dict(progress_data)
    data["student_id"] = sid
    data.setdefault("lessons", {})
    data["updated_at"] = _now_iso()
    if not data.get("created_at"):
        data["created_at"] = _now_iso()

    path = _progress_file_path(sid)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as e:
        raise ProgressTrackerError(f"Could not save progress: {str(e)}") from e


def update_progress(
    student_id: str,
    lesson_id: str,
    evaluation_results: Dict[str, Any],
    difficulty: str,
) -> Dict[str, Any]:
    """
    Update deterministic progress metrics from an evaluation response.
    evaluation_results is expected to be the 'evaluation' dict returned by llm_helper.evaluate_answers.
    """
    sid = str(student_id).strip()
    lid = str(lesson_id).strip()
    if not sid or not lid:
        raise ProgressTrackerError("student_id and lesson_id are required.")

    progress = load_progress(sid)
    lessons = progress.setdefault("lessons", {})
    lesson_progress = lessons.setdefault(lid, _default_lesson_progress())

    results = evaluation_results.get("results") if isinstance(evaluation_results, dict) else None
    if not isinstance(results, list):
        raise ProgressTrackerError("evaluation_results.results must be a list.")

    attempted_inc = 0
    correct_inc = 0

    for r in results:
        if not isinstance(r, dict):
            continue
        attempted_inc += 1
        is_correct = r.get("is_correct") is True
        if is_correct:
            correct_inc += 1

        concept = r.get("concept")
        concept_name = str(concept).strip() if isinstance(concept, str) else ""
        if concept_name:
            _update_concept_stats(lesson_progress, concept_name, is_correct)

        if r.get("needs_followup") is True and concept_name:
            _append_recent_mistake(lesson_progress, concept_name)

    lesson_progress["attempted"] = int(lesson_progress.get("attempted", 0)) + attempted_inc
    lesson_progress["correct"] = int(lesson_progress.get("correct", 0)) + correct_inc
    lesson_progress["difficulty"] = str(difficulty or lesson_progress.get("difficulty") or "normal")
    lesson_progress["last_practiced_at"] = _now_iso()

    attempted = int(lesson_progress.get("attempted", 0))
    correct = int(lesson_progress.get("correct", 0))
    lesson_progress["accuracy"] = (correct / attempted) if attempted > 0 else 0.0

    save_progress(sid, progress)
    return progress


def get_progress_summary_data(student_id: str, lesson_id: str) -> Dict[str, Any]:
    """
    Returns structured deterministic progress data for feeding into the LLM for wording.
    """
    progress = load_progress(student_id)
    lessons = progress.get("lessons", {}) if isinstance(progress, dict) else {}
    lesson = lessons.get(lesson_id, {}) if isinstance(lessons, dict) else {}
    if not isinstance(lesson, dict):
        lesson = {}

    concept_stats = lesson.get("concept_stats", {})
    strengths, weaknesses = _derive_strengths_weaknesses(concept_stats)

    return {
        "student_id": str(student_id),
        "lesson_id": str(lesson_id),
        "attempted": int(lesson.get("attempted", 0) or 0),
        "correct": int(lesson.get("correct", 0) or 0),
        "accuracy": float(lesson.get("accuracy", 0.0) or 0.0),
        "difficulty": str(lesson.get("difficulty") or "normal"),
        "strength_candidates": strengths,
        "weakness_candidates": weaknesses,
        "recent_mistakes": list(lesson.get("recent_mistakes", []) or []),
        "last_practiced_at": lesson.get("last_practiced_at"),
    }


def _default_progress(student_id: str) -> Dict[str, Any]:
    now = _now_iso()
    return {"student_id": student_id, "created_at": now, "updated_at": now, "lessons": {}}


def _default_lesson_progress() -> Dict[str, Any]:
    return {
        "attempted": 0,
        "correct": 0,
        "accuracy": 0.0,
        "concept_stats": {},
        "recent_mistakes": [],
        "difficulty": "normal",
        "last_practiced_at": None,
    }


def _update_concept_stats(lesson_progress: Dict[str, Any], concept: str, is_correct: bool) -> None:
    concept_stats = lesson_progress.setdefault("concept_stats", {})
    if not isinstance(concept_stats, dict):
        concept_stats = {}
        lesson_progress["concept_stats"] = concept_stats

    entry = concept_stats.get(concept)
    if not isinstance(entry, dict):
        entry = {"attempted": 0, "correct": 0, "accuracy": 0.0}
        concept_stats[concept] = entry

    entry["attempted"] = int(entry.get("attempted", 0)) + 1
    if is_correct:
        entry["correct"] = int(entry.get("correct", 0)) + 1

    attempted = int(entry.get("attempted", 0))
    correct = int(entry.get("correct", 0))
    entry["accuracy"] = (correct / attempted) if attempted > 0 else 0.0


def _append_recent_mistake(lesson_progress: Dict[str, Any], concept: str) -> None:
    mistakes = lesson_progress.get("recent_mistakes")
    if not isinstance(mistakes, list):
        mistakes = []
        lesson_progress["recent_mistakes"] = mistakes

    mistakes.append(concept)
    # Keep it short.
    if len(mistakes) > 10:
        del mistakes[:-10]


def _derive_strengths_weaknesses(concept_stats: Any) -> tuple[List[str], List[str]]:
    if not isinstance(concept_stats, dict) or not concept_stats:
        return ([], [])

    strengths: List[str] = []
    weaknesses: List[str] = []

    for concept, stats in concept_stats.items():
        if not isinstance(concept, str) or not concept.strip():
            continue
        if not isinstance(stats, dict):
            continue
        attempted = int(stats.get("attempted", 0) or 0)
        accuracy = float(stats.get("accuracy", 0.0) or 0.0)

        # Ignore tiny samples.
        if attempted < 2:
            continue

        if accuracy >= 0.8:
            strengths.append(concept)
        elif accuracy <= 0.5:
            weaknesses.append(concept)

    # Keep concise.
    return (strengths[:5], weaknesses[:5])


def _progress_file_path(student_id: str) -> Path:
    safe = _sanitize_student_id(student_id)
    return Path(STUDENT_PROGRESS_DIR) / f"student_{safe}.json"


def _sanitize_student_id(student_id: str) -> str:
    s = str(student_id)
    out = []
    for ch in s:
        if ch.isdigit():
            out.append(ch)
    return "".join(out) or "unknown"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

