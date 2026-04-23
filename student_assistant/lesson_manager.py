import json
import logging
from pathlib import Path
from typing import Any, Dict, List

from config import LESSONS_DIR


logger = logging.getLogger(__name__)


class LessonManagerError(Exception):
    pass


class LessonNotFoundError(LessonManagerError):
    pass


class LessonSchemaError(LessonManagerError):
    pass


REQUIRED_LESSON_FIELDS = [
    "lesson_id",
    "display_name",
    "grade",
    "subject",
    "topic",
    "language",
    "summary",
    "concepts",
    "examples",
    "learning_objectives",
]


def list_available_lessons() -> List[Dict[str, Any]]:
    """
    Returns a list of lesson metadata dicts, each including:
    - lesson_id
    - display_name
    - filename
    """
    lessons: List[Dict[str, Any]] = []

    lessons_dir = Path(LESSONS_DIR)
    if not lessons_dir.exists():
        return lessons

    for path in sorted(lessons_dir.glob("*.json")):
        try:
            lesson = load_lesson(path.name)
            lessons.append(
                {
                    "lesson_id": lesson.get("lesson_id"),
                    "display_name": lesson.get("display_name"),
                    "filename": path.name,
                }
            )
        except LessonManagerError as e:
            logger.warning("Skipping invalid lesson file %s: %s", path.name, str(e))

    return lessons


def load_lesson(filename: str) -> Dict[str, Any]:
    lessons_dir = Path(LESSONS_DIR)
    path = lessons_dir / filename
    if not path.exists():
        raise LessonNotFoundError(f"Lesson file not found: {filename}")

    lesson = _read_json_file(path)
    validate_lesson_schema(lesson)
    return lesson


def get_lesson_by_id(lesson_id: str) -> Dict[str, Any]:
    # Fast path: many lesson_ids match the filename stem exactly.
    candidate = f"{lesson_id}.json"
    lessons_dir = Path(LESSONS_DIR)
    candidate_path = lessons_dir / candidate
    if candidate_path.exists():
        return load_lesson(candidate)

    # Fallback: scan all lessons and match by lesson_id inside JSON.
    for path in lessons_dir.glob("*.json"):
        try:
            lesson = _read_json_file(path)
            if str(lesson.get("lesson_id", "")).strip() == lesson_id:
                validate_lesson_schema(lesson)
                return lesson
        except LessonManagerError:
            continue

    raise LessonNotFoundError(f"Lesson not found for lesson_id: {lesson_id}")


def validate_lesson_schema(lesson: Dict[str, Any]) -> None:
    if not isinstance(lesson, dict):
        raise LessonSchemaError("Lesson must be a JSON object.")

    missing = [k for k in REQUIRED_LESSON_FIELDS if k not in lesson]
    if missing:
        raise LessonSchemaError(f"Missing required lesson fields: {', '.join(missing)}")

    if not isinstance(lesson.get("concepts"), list):
        raise LessonSchemaError("Field 'concepts' must be a list.")
    if not isinstance(lesson.get("examples"), list):
        raise LessonSchemaError("Field 'examples' must be a list.")
    if not isinstance(lesson.get("learning_objectives"), list):
        raise LessonSchemaError("Field 'learning_objectives' must be a list.")

    # Basic sanity checks for example structure, without enforcing rigid schema.
    for i, ex in enumerate(lesson.get("examples", [])):
        if not isinstance(ex, dict):
            raise LessonSchemaError(f"Example #{i + 1} must be an object.")
        if "question" not in ex or "answer" not in ex:
            raise LessonSchemaError(f"Example #{i + 1} must include 'question' and 'answer'.")


def _read_json_file(path: Path) -> Dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise LessonSchemaError(f"Invalid JSON in {path.name}: {e.msg}") from e
    except OSError as e:
        raise LessonManagerError(f"Could not read {path.name}: {str(e)}") from e

