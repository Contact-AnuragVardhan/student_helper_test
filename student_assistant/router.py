"""
Menu routing and orchestration. Flow only; teaching content comes from the LLM via helpers.
"""

from typing import Any

import lesson_manager
import llm_helper
import practice_engine
import progress_tracker
import session_manager
from lesson_manager import LessonNotFoundError
from llm_helper import LLMConfigurationError, LLMTransportError
from response_parser import LLMResponseParseError, LLMResponseValidationError

GREETINGS = frozenset({"hi", "hello", "hey", "start", "menu"})

_MSG_INVALID_MENU = "Invalid choice. Please enter a number from 1 to 7."
_MSG_NEED_LESSON = (
    "Please select a lesson first.\n\n"
    "1. Select Lesson\n"
    "7. Exit"
)
_MSG_INVALID_LESSON = "Invalid choice. Please select a lesson number."
_MSG_LLM_FAIL = "Sorry, I could not generate that right now. Please try again."
_MSG_BAD_ANSWER = "I could not understand your answer. Please try again."
_MSG_MISSING_LESSON = "Sorry, this lesson is not available right now."


def _main_menu_text() -> str:
    return (
        "Main menu:\n"
        "1. Select Lesson\n"
        "2. Explain Lesson\n"
        "3. Practice Problem\n"
        "4. How Am I Doing\n"
        "5. Make It Easier\n"
        "6. Make It Harder\n"
        "7. Exit"
    )


def _lesson_menu_text(entries: list[dict[str, str]]) -> str:
    lines = ["Select a lesson:", ""]
    for i, e in enumerate(entries, start=1):
        lines.append(f"{i}. {e['display_name']}")
    lines.append(f"{len(entries) + 1}. Back")
    return "\n".join(lines)


def _has_lesson(session: dict[str, Any]) -> bool:
    lid = session.get("current_lesson_id")
    return isinstance(lid, str) and bool(lid.strip())


def _get_lesson_for_session(session: dict[str, Any]) -> dict[str, Any] | None:
    if not _has_lesson(session):
        return None
    try:
        return lesson_manager.get_lesson_by_id(str(session.get("current_lesson_id")))
    except LessonNotFoundError:
        return None


def _recent_performance_line(student_id: str, lesson_id: str) -> str | None:
    data = progress_tracker.get_progress_summary_data(student_id, lesson_id)
    if int(data.get("attempted") or 0) < 1:
        return None
    weak = data.get("weakness_concepts") or []
    w = ", ".join(weak[:5]) if weak else "none noted"
    return (
        f"Attempts: {data.get('attempted')}, correct: {data.get('correct')}, "
        f"accuracy: {data.get('accuracy')}. Weak concepts: {w}"
    )


def _format_explanation_whatsapp(data: dict[str, Any]) -> str:
    title = (data.get("title") or "Lesson").strip()
    body = (data.get("explanation") or "").strip()
    ex = (data.get("example") or "").strip()
    cq = (data.get("check_question") or "").strip()
    parts = [
        f"Lesson: {title}",
        "",
        body,
        "",
        "Example:",
        ex,
        "",
        "Try this:",
        cq,
    ]
    return "\n".join(parts).strip()


def _format_progress_whatsapp(data: dict[str, Any]) -> str:
    s = (data.get("summary_text") or "").strip()
    step = (data.get("recommended_next_step") or "").strip()
    lines = [s]
    if step:
        lines.extend(["", f"Next: {step}"])
    return "\n".join(lines).strip()


def handle_message(phone: str, text: str) -> str:
    """Single entry for inbound student text; returns short reply text."""
    raw = (text or "").strip()
    session = session_manager.load_session(phone)

    if session.get("awaiting_answer"):
        return _handle_answer(phone, session, raw)

    if session.get("menu_state") == "lesson_submenu" or session.get(
        "awaiting_lesson_selection"
    ):
        return _handle_lesson_menu(phone, session, raw)

    # Idle / main menu
    low = raw.lower()
    if not raw or low in GREETINGS:
        return _main_menu_text()

    if raw.isdigit():
        choice = int(raw)
        if 1 <= choice <= 7:
            return _handle_main_choice(phone, session, choice)
        return _MSG_INVALID_MENU

    return _main_menu_text()


def _handle_main_choice(phone: str, session: dict[str, Any], choice: int) -> str:
    if choice == 1:
        entries = lesson_manager.list_available_lessons()
        if not entries:
            return "No lessons are available yet. Please check back later."
        session_manager.save_session(
            phone,
            {
                "menu_state": "lesson_submenu",
                "awaiting_lesson_selection": True,
            },
        )
        return _lesson_menu_text(entries)

    if choice == 7:
        session_manager.save_session(
            phone,
            {
                "awaiting_answer": False,
                "awaiting_lesson_selection": False,
                "menu_state": "main_menu",
                "last_generated_questions": [],
                "last_question_batch_id": None,
            },
        )
        return "Goodbye! Come back anytime. Send Hi for the menu."

    if choice in (2, 3, 4, 5, 6) and not _has_lesson(session):
        return _MSG_NEED_LESSON

    if choice == 2:
        return _run_explain(phone, session)
    if choice == 3:
        return _run_practice(phone, session)
    if choice == 4:
        return _run_progress(phone, session)
    if choice == 5:
        session_manager.save_session(phone, {"difficulty": "easy"})
        return "Okay — I will make practice a bit easier."
    if choice == 6:
        session_manager.save_session(phone, {"difficulty": "hard"})
        return "Okay — I will make practice a bit harder."

    return _MSG_INVALID_MENU


def _handle_lesson_menu(phone: str, session: dict[str, Any], raw: str) -> str:
    entries = lesson_manager.list_available_lessons()
    if not entries:
        session_manager.save_session(
            phone,
            {
                "menu_state": "main_menu",
                "awaiting_lesson_selection": False,
            },
        )
        return "No lessons are available. " + _main_menu_text()

    if not raw.isdigit():
        return _MSG_INVALID_LESSON

    pick = int(raw)
    back_index = len(entries) + 1

    if pick == back_index:
        session_manager.save_session(
            phone,
            {
                "menu_state": "main_menu",
                "awaiting_lesson_selection": False,
            },
        )
        return _main_menu_text()

    if pick < 1 or pick > len(entries):
        return _MSG_INVALID_LESSON

    chosen = entries[pick - 1]
    session_manager.save_session(
        phone,
        {
            "current_lesson_id": chosen["lesson_id"],
            "current_lesson_file": chosen["filename"],
            "menu_state": "main_menu",
            "awaiting_lesson_selection": False,
        },
    )
    return (
        f'Selected: {chosen["display_name"]}\n\n{_main_menu_text()}'
    )


def _run_explain(phone: str, session: dict[str, Any]) -> str:
    lesson = _get_lesson_for_session(session)
    if not lesson:
        return _MSG_MISSING_LESSON
    try:
        data = llm_helper.generate_explanation(lesson)
    except (
        LLMConfigurationError,
        LLMTransportError,
        LLMResponseParseError,
        LLMResponseValidationError,
    ):
        return _MSG_LLM_FAIL
    session_manager.save_session(
        phone,
        {"last_explanation": (data.get("explanation") or "")[:2000]},
    )
    return _format_explanation_whatsapp(data)


def _run_practice(phone: str, session: dict[str, Any]) -> str:
    lesson = _get_lesson_for_session(session)
    if not lesson:
        return _MSG_MISSING_LESSON
    diff = session.get("difficulty") or "normal"
    if diff not in ("easy", "normal", "hard"):
        diff = "normal"
    lid = str(session.get("current_lesson_id") or "")
    recent = _recent_performance_line(phone, lid)
    try:
        batch = practice_engine.generate_question_batch(
            lesson,
            diff,
            session,
            recent_performance=recent,
        )
    except (
        LLMConfigurationError,
        LLMTransportError,
        LLMResponseParseError,
        LLMResponseValidationError,
    ):
        return _MSG_LLM_FAIL
    qs = batch.get("questions") or []
    return practice_engine.format_question_batch_for_whatsapp(qs)


def _run_progress(phone: str, session: dict[str, Any]) -> str:
    lid = str(session.get("current_lesson_id") or "").strip()
    pdata = progress_tracker.get_progress_summary_data(phone, lid)
    lesson = _get_lesson_for_session(session) if lid else None
    try:
        data = llm_helper.generate_progress_summary(lesson, pdata)
    except (
        LLMConfigurationError,
        LLMTransportError,
        LLMResponseParseError,
        LLMResponseValidationError,
    ):
        return _MSG_LLM_FAIL
    return _format_progress_whatsapp(data)


def _handle_answer(phone: str, session: dict[str, Any], raw: str) -> str:
    if not raw:
        return _MSG_BAD_ANSWER
    lesson = _get_lesson_for_session(session)
    if not lesson:
        session_manager.save_session(phone, {"awaiting_answer": False})
        return _MSG_MISSING_LESSON

    questions = session.get("last_generated_questions") or []
    if not isinstance(questions, list) or not questions:
        session_manager.save_session(phone, {"awaiting_answer": False})
        return _MSG_BAD_ANSWER

    diff = session.get("difficulty") or "normal"
    if diff not in ("easy", "normal", "hard"):
        diff = "normal"
    lid = str(session.get("current_lesson_id") or "")

    try:
        evaluation = practice_engine.evaluate_student_answers(
            lesson,
            questions,
            raw,
            session,
        )
    except (
        LLMConfigurationError,
        LLMTransportError,
        LLMResponseParseError,
        LLMResponseValidationError,
    ):
        return _MSG_LLM_FAIL

    progress_tracker.update_progress(phone, lid, evaluation, diff)

    return practice_engine.format_evaluation_for_whatsapp(evaluation)
