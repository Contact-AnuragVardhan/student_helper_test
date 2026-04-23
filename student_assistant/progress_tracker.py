"""
Deterministic per-student progress metrics stored as JSON under data/student_progress/.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import STUDENT_PROGRESS_DIR

_progress_cache: dict[str, dict[str, Any]] = {}


def _normalize_student_id(phone: str) -> str:
    return (phone or "").strip()


def _file_safe_suffix(student_id: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in student_id)


def _progress_path(student_id: str) -> Path:
    return STUDENT_PROGRESS_DIR / f"student_{_file_safe_suffix(student_id)}.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_progress(student_id: str) -> dict[str, Any]:
    return {
        "student_id": student_id,
        "lessons": {},
        "updated_at": _now_iso(),
    }


def _merge_progress(student_id: str, data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return _default_progress(student_id)
    base = _default_progress(student_id)
    base["student_id"] = student_id
    if isinstance(data.get("lessons"), dict):
        base["lessons"] = data["lessons"]
    base["updated_at"] = data.get("updated_at") or _now_iso()
    return base


def _load_from_disk(student_id: str) -> dict[str, Any] | None:
    path = _progress_path(student_id)
    if not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    return _merge_progress(student_id, raw)


def _persist(student_id: str, progress_data: dict[str, Any]) -> None:
    try:
        STUDENT_PROGRESS_DIR.mkdir(parents=True, exist_ok=True)
        path = _progress_path(student_id)
        with path.open("w", encoding="utf-8") as f:
            json.dump(progress_data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def load_progress(student_id: str) -> dict[str, Any]:
    """Full progress document for the student."""
    sid = _normalize_student_id(student_id)
    if not sid:
        return _default_progress("")

    if sid not in _progress_cache:
        loaded = _load_from_disk(sid)
        _progress_cache[sid] = loaded if loaded is not None else _default_progress(sid)

    return _progress_cache[sid]


def save_progress(student_id: str, progress_data: dict[str, Any]) -> None:
    """Persist merged progress document and refresh the in-memory cache."""
    sid = _normalize_student_id(student_id)
    if not sid:
        return

    prior = dict(load_progress(sid))
    prior.update(progress_data)
    prior["student_id"] = sid
    prior["updated_at"] = _now_iso()
    if not isinstance(prior.get("lessons"), dict):
        prior["lessons"] = {}

    _progress_cache[sid] = prior
    _persist(sid, prior)


def _empty_lesson_stats() -> dict[str, Any]:
    return {
        "attempted": 0,
        "correct": 0,
        "by_concept": {},
        "recent_mistakes": [],
        "last_difficulty": "normal",
        "last_practiced_at": "",
    }


def _ensure_lesson(progress: dict[str, Any], lesson_id: str) -> dict[str, Any]:
    lessons = progress.setdefault("lessons", {})
    if lesson_id not in lessons or not isinstance(lessons[lesson_id], dict):
        lessons[lesson_id] = _empty_lesson_stats()
    return lessons[lesson_id]


def _bump_concept(
    by_concept: dict[str, Any], concept: str, is_correct: bool
) -> None:
    key = concept.strip() or "general"
    row = by_concept.get(key)
    if not isinstance(row, dict):
        row = {"attempted": 0, "correct": 0}
    row["attempted"] = int(row.get("attempted", 0)) + 1
    if is_correct:
        row["correct"] = int(row.get("correct", 0)) + 1
    by_concept[key] = row


def update_progress(
    student_id: str,
    lesson_id: str,
    evaluation_results: dict[str, Any],
    difficulty: str,
) -> dict[str, Any]:
    """
    Merge one evaluation payload (validated answer evaluation schema) into stored metrics.
    Returns updated lesson-level stats for that lesson_id.
    """
    sid = _normalize_student_id(student_id)
    lid = (lesson_id or "").strip()
    if not sid or not lid:
        return _empty_lesson_stats()

    progress = dict(load_progress(sid))
    lesson_stats = _ensure_lesson(progress, lid)
    results = evaluation_results.get("results")
    if not isinstance(results, list):
        results = []

    for r in results:
        if not isinstance(r, dict):
            continue
        is_correct = bool(r.get("is_correct"))
        concept = str(r.get("concept") or "general")
        lesson_stats["attempted"] = int(lesson_stats.get("attempted", 0)) + 1
        if is_correct:
            lesson_stats["correct"] = int(lesson_stats.get("correct", 0)) + 1
        bc = lesson_stats.setdefault("by_concept", {})
        if not isinstance(bc, dict):
            bc = {}
            lesson_stats["by_concept"] = bc
        _bump_concept(bc, concept, is_correct)
        if not is_correct:
            mistakes = lesson_stats.setdefault("recent_mistakes", [])
            if not isinstance(mistakes, list):
                mistakes = []
                lesson_stats["recent_mistakes"] = mistakes
            mistakes.append(
                {
                    "concept": concept.strip(),
                    "question_id": str(r.get("question_id") or ""),
                    "at": _now_iso(),
                }
            )
            if len(mistakes) > 10:
                mistakes[:] = mistakes[-10:]

    lesson_stats["last_difficulty"] = difficulty or lesson_stats.get(
        "last_difficulty", "normal"
    )
    lesson_stats["last_practiced_at"] = _now_iso()

    progress["lessons"][lid] = lesson_stats
    save_progress(sid, progress)
    return dict(lesson_stats)


def get_progress_summary_data(student_id: str, lesson_id: str) -> dict[str, Any]:
    """
    Deterministic numbers for llm_helper.generate_progress_summary (and routers).
    If lesson_id is blank, aggregates across all lessons for this student.
    """
    sid = _normalize_student_id(student_id)
    if not sid:
        return {
            "lesson_id": "",
            "attempted": 0,
            "correct": 0,
            "accuracy": 0.0,
            "by_concept": {},
            "recent_mistakes": [],
            "last_difficulty": "normal",
            "last_practiced_at": "",
            "weakness_concepts": [],
        }

    progress = load_progress(sid)
    lessons = progress.get("lessons")
    if not isinstance(lessons, dict):
        lessons = {}

    lid = (lesson_id or "").strip()
    if lid:
        stats = lessons.get(lid)
        if not isinstance(stats, dict):
            stats = _empty_lesson_stats()
        return _summary_payload(lid, stats)

    attempted = 0
    correct = 0
    merged_concepts: dict[str, dict[str, int]] = {}
    recent: list[dict[str, Any]] = []
    last_diff = "normal"
    last_practiced = ""

    for ls in lessons.values():
        if not isinstance(ls, dict):
            continue
        attempted += int(ls.get("attempted", 0))
        correct += int(ls.get("correct", 0))
        bc = ls.get("by_concept") or {}
        if isinstance(bc, dict):
            for cname, row in bc.items():
                if not isinstance(row, dict):
                    continue
                m = merged_concepts.setdefault(
                    cname, {"attempted": 0, "correct": 0}
                )
                m["attempted"] += int(row.get("attempted", 0))
                m["correct"] += int(row.get("correct", 0))
        rm = ls.get("recent_mistakes") or []
        if isinstance(rm, list):
            recent.extend([x for x in rm if isinstance(x, dict)])
        last_diff = str(ls.get("last_difficulty") or last_diff)
        lp = str(ls.get("last_practiced_at") or "")
        if lp > last_practiced:
            last_practiced = lp

    recent.sort(key=lambda x: str(x.get("at") or ""), reverse=True)
    recent = recent[:10]

    acc = (correct / attempted) if attempted else 0.0
    weak = _weakness_concepts(merged_concepts)

    return {
        "lesson_id": "",
        "attempted": attempted,
        "correct": correct,
        "accuracy": round(acc, 3),
        "by_concept": merged_concepts,
        "recent_mistakes": recent,
        "last_difficulty": last_diff,
        "last_practiced_at": last_practiced,
        "weakness_concepts": weak,
    }


def _weakness_concepts(by_concept: dict[str, Any]) -> list[str]:
    scores: list[tuple[float, str]] = []
    for name, row in by_concept.items():
        if not isinstance(row, dict):
            continue
        att = int(row.get("attempted", 0))
        cor = int(row.get("correct", 0))
        if att < 1:
            continue
        rate = cor / att
        scores.append((rate, str(name)))
    scores.sort()
    return [n for _, n in scores[:5]]


def _summary_payload(lid: str, stats: dict[str, Any]) -> dict[str, Any]:
    attempted = int(stats.get("attempted", 0))
    correct = int(stats.get("correct", 0))
    acc = (correct / attempted) if attempted else 0.0
    bc = stats.get("by_concept") or {}
    if not isinstance(bc, dict):
        bc = {}
    rm = stats.get("recent_mistakes") or []
    if not isinstance(rm, list):
        rm = []
    weak = _weakness_concepts(bc)
    return {
        "lesson_id": lid,
        "attempted": attempted,
        "correct": correct,
        "accuracy": round(acc, 3),
        "by_concept": bc,
        "recent_mistakes": rm[-10:],
        "last_difficulty": str(stats.get("last_difficulty") or "normal"),
        "last_practiced_at": str(stats.get("last_practiced_at") or ""),
        "weakness_concepts": weak,
    }
