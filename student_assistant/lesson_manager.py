"""
Load and validate lesson JSON from disk. Lessons are grounding/context only.
"""

import json
from pathlib import Path
from typing import Any

from config import LESSONS_DIR


class LessonValidationError(ValueError):
    """Raised when a lesson dict does not match the required schema."""


class LessonNotFoundError(FileNotFoundError):
    """Raised when no lesson file matches the request."""


REQUIRED_STRING_KEYS = (
    "lesson_id",
    "display_name",
    "grade",
    "subject",
    "topic",
    "language",
    "summary",
)


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_lesson_schema(lesson: Any) -> dict[str, Any]:
    """
    Validate required fields for a lesson grounding file.
    Returns the same dict if valid (for chaining).
    """
    if not isinstance(lesson, dict):
        raise LessonValidationError("Lesson must be a JSON object.")

    for key in REQUIRED_STRING_KEYS:
        if key not in lesson:
            raise LessonValidationError(f"Missing required field: {key}")
        if not _is_non_empty_str(lesson[key]):
            raise LessonValidationError(f"Field {key} must be a non-empty string.")

    concepts = lesson.get("concepts")
    if not isinstance(concepts, list) or not concepts:
        raise LessonValidationError("concepts must be a non-empty list.")
    for i, c in enumerate(concepts):
        if not _is_non_empty_str(c):
            raise LessonValidationError(f"concepts[{i}] must be a non-empty string.")

    objectives = lesson.get("learning_objectives")
    if not isinstance(objectives, list) or not objectives:
        raise LessonValidationError("learning_objectives must be a non-empty list.")
    for i, o in enumerate(objectives):
        if not _is_non_empty_str(o):
            raise LessonValidationError(
                f"learning_objectives[{i}] must be a non-empty string."
            )

    examples = lesson.get("examples")
    if not isinstance(examples, list) or not examples:
        raise LessonValidationError("examples must be a non-empty list.")
    for i, ex in enumerate(examples):
        if not isinstance(ex, dict):
            raise LessonValidationError(f"examples[{i}] must be an object.")
        if not _is_non_empty_str(ex.get("question")):
            raise LessonValidationError(
                f"examples[{i}].question must be a non-empty string."
            )
        if not _is_non_empty_str(ex.get("answer")):
            raise LessonValidationError(
                f"examples[{i}].answer must be a non-empty string."
            )

    if "local_context" in lesson and lesson["local_context"] is not None:
        lc = lesson["local_context"]
        if not isinstance(lc, list):
            raise LessonValidationError("local_context must be a list when present.")
        for i, item in enumerate(lc):
            if not _is_non_empty_str(item):
                raise LessonValidationError(
                    f"local_context[{i}] must be a non-empty string."
                )

    if "metadata" in lesson and lesson["metadata"] is not None:
        if not isinstance(lesson["metadata"], dict):
            raise LessonValidationError("metadata must be an object when present.")

    return lesson


def _safe_filename(filename: str) -> str:
    name = Path(filename).name
    if not name or name != filename.strip():
        raise LessonNotFoundError("Invalid lesson filename.")
    if not name.endswith(".json"):
        raise LessonNotFoundError("Lesson file must be a .json file.")
    return name


def _read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def load_lesson(filename: str) -> dict[str, Any]:
    """Load a lesson JSON file by basename (e.g. grade_5_math_fractions.json)."""
    safe = _safe_filename(filename)
    path = LESSONS_DIR / safe
    if not path.is_file():
        raise LessonNotFoundError(f"Lesson file not found: {safe}")
    raw = _read_json(path)
    validate_lesson_schema(raw)
    return raw


def list_available_lessons() -> list[dict[str, str]]:
    """
    Return one entry per valid lesson file: lesson_id, display_name, filename.
    Invalid files are skipped.
    """
    if not LESSONS_DIR.is_dir():
        return []

    out: list[dict[str, str]] = []
    for path in sorted(LESSONS_DIR.glob("*.json")):
        try:
            raw = _read_json(path)
            validate_lesson_schema(raw)
            out.append(
                {
                    "lesson_id": raw["lesson_id"],
                    "display_name": raw["display_name"],
                    "filename": path.name,
                }
            )
        except (LessonValidationError, json.JSONDecodeError, OSError):
            continue
    return out


def get_lesson_by_id(lesson_id: str) -> dict[str, Any]:
    """Return the full validated lesson dict for the given lesson_id."""
    if not _is_non_empty_str(lesson_id):
        raise LessonNotFoundError("lesson_id is required.")

    if not LESSONS_DIR.is_dir():
        raise LessonNotFoundError("No lessons directory.")

    target = lesson_id.strip()
    for path in sorted(LESSONS_DIR.glob("*.json")):
        try:
            raw = _read_json(path)
            validate_lesson_schema(raw)
            if raw.get("lesson_id") == target:
                return raw
        except (LessonValidationError, json.JSONDecodeError, OSError):
            continue

    raise LessonNotFoundError(f"No lesson found for id: {target}")
