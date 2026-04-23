import logging
from typing import Any, Dict, List, Optional

import llm_helper
import practice_engine
import progress_tracker
import session_manager
from lesson_manager import LessonManagerError, LessonNotFoundError, list_available_lessons, load_lesson


logger = logging.getLogger(__name__)


def handle_message(student_id: str, text: str) -> str:
    """
    Main router entry point.
    Returns a short WhatsApp-friendly text response.
    """
    incoming_text = (text or "").strip()
    session = session_manager.load_session(student_id)

    logger.info("incoming_message student_id=%s text=%s", student_id, incoming_text)

    # If we are awaiting an answer, treat ANY non-empty input as answer submission (unless user exits).
    if session.get("awaiting_answer") is True:
        if incoming_text == "7":
            _clear_active_practice(session)
            session_manager.save_session(student_id, session)
            return "Goodbye! See you next time.\n\n" + _main_menu_text()
        return _handle_answer_submission(student_id, incoming_text, session)

    # Lesson selection submenu flow.
    if session.get("awaiting_lesson_selection") is True:
        return _handle_lesson_selection(student_id, incoming_text, session)

    # Initial / out-of-flow messages: show main menu.
    if not incoming_text or _looks_like_greeting(incoming_text):
        session["menu_state"] = "main_menu"
        session_manager.save_session(student_id, session)
        return _main_menu_text()

    # Main menu selection
    if incoming_text in {"1", "2", "3", "4", "5", "6", "7"}:
        return _handle_menu_choice(student_id, incoming_text, session)

    # Fallback for any other text.
    session_manager.save_session(student_id, session)
    return _main_menu_text()


def _handle_menu_choice(student_id: str, choice: str, session: Dict[str, Any]) -> str:
    if choice == "1":
        return _start_lesson_menu(student_id, session)

    if choice in {"2", "3", "4", "5", "6"} and not session.get("current_lesson_file"):
        session_manager.save_session(student_id, session)
        return "Please select a lesson first.\n\n1. Select Lesson\n7. Exit"

    if choice == "2":
        return _explain_lesson(student_id, session)
    if choice == "3":
        return _practice_problem(student_id, session)
    if choice == "4":
        return _how_am_i_doing(student_id, session)
    if choice == "5":
        session["difficulty"] = "easy"
        session_manager.save_session(student_id, session)
        return "Okay. I will make it easier.\n\n" + _main_menu_text()
    if choice == "6":
        session["difficulty"] = "hard"
        session_manager.save_session(student_id, session)
        return "Okay. I will make it harder.\n\n" + _main_menu_text()
    if choice == "7":
        _clear_active_practice(session)
        session_manager.save_session(student_id, session)
        return "Goodbye! See you next time."

    session_manager.save_session(student_id, session)
    return "Invalid choice. Please enter a number from 1 to 7.\n\n" + _main_menu_text()


def _start_lesson_menu(student_id: str, session: Dict[str, Any]) -> str:
    lessons = list_available_lessons()
    if not lessons:
        session_manager.save_session(student_id, session)
        return "Sorry, this lesson is not available right now.\n\n" + _main_menu_text()

    session["awaiting_lesson_selection"] = True
    session["menu_state"] = "lesson_menu"
    session_manager.save_session(student_id, session)
    return _lesson_menu_text(lessons)


def _handle_lesson_selection(student_id: str, incoming_text: str, session: Dict[str, Any]) -> str:
    lessons = list_available_lessons()
    if not lessons:
        session["awaiting_lesson_selection"] = False
        session["menu_state"] = "main_menu"
        session_manager.save_session(student_id, session)
        return "Sorry, this lesson is not available right now.\n\n" + _main_menu_text()

    if not incoming_text.isdigit():
        return "Invalid choice. Please select a lesson number.\n\n" + _lesson_menu_text(lessons)

    idx = int(incoming_text)
    back_idx = len(lessons) + 1
    if idx == back_idx:
        session["awaiting_lesson_selection"] = False
        session["menu_state"] = "main_menu"
        session_manager.save_session(student_id, session)
        return _main_menu_text()

    if idx < 1 or idx > len(lessons):
        return "Invalid choice. Please select a lesson number.\n\n" + _lesson_menu_text(lessons)

    selected = lessons[idx - 1]
    filename = selected.get("filename")
    if not isinstance(filename, str) or not filename.strip():
        session["awaiting_lesson_selection"] = False
        session["menu_state"] = "main_menu"
        session_manager.save_session(student_id, session)
        return "Sorry, this lesson is not available right now.\n\n" + _main_menu_text()

    try:
        lesson = load_lesson(filename.strip())
    except LessonNotFoundError:
        session["awaiting_lesson_selection"] = False
        session["menu_state"] = "main_menu"
        session_manager.save_session(student_id, session)
        return "Sorry, this lesson is not available right now.\n\n" + _main_menu_text()
    except LessonManagerError:
        session["awaiting_lesson_selection"] = False
        session["menu_state"] = "main_menu"
        session_manager.save_session(student_id, session)
        return "Sorry, this lesson is not available right now.\n\n" + _main_menu_text()

    session["current_lesson_id"] = lesson.get("lesson_id")
    session["current_lesson_file"] = filename.strip()
    session["awaiting_lesson_selection"] = False
    session["menu_state"] = "main_menu"
    session_manager.save_session(student_id, session)

    display = str(lesson.get("display_name") or "your lesson").strip()
    return f"Selected: {display}\n\n" + _main_menu_text()


def _explain_lesson(student_id: str, session: Dict[str, Any]) -> str:
    filename = str(session.get("current_lesson_file") or "").strip()
    if not filename:
        session_manager.save_session(student_id, session)
        return "Please select a lesson first.\n\n1. Select Lesson\n7. Exit"

    try:
        lesson = load_lesson(filename)
        explanation = llm_helper.generate_explanation(lesson=lesson, student_state=session)
    except Exception as e:
        logger.exception("explain_lesson_failed student_id=%s error=%s", student_id, str(e))
        session_manager.save_session(student_id, session)
        return "Sorry, I could not generate that right now. Please try again.\n\n" + _main_menu_text()

    session["last_explanation"] = str(explanation.get("explanation") or "")
    session_manager.save_session(student_id, session)
    return _format_explanation_for_whatsapp(explanation) + "\n\n" + _main_menu_text()


def _practice_problem(student_id: str, session: Dict[str, Any]) -> str:
    filename = str(session.get("current_lesson_file") or "").strip()
    if not filename:
        session_manager.save_session(student_id, session)
        return "Please select a lesson first.\n\n1. Select Lesson\n7. Exit"

    difficulty = str(session.get("difficulty") or "normal")

    try:
        lesson = load_lesson(filename)
        practice = practice_engine.generate_question_batch(lesson=lesson, difficulty=difficulty, session=session)
        session_manager.save_session(student_id, session)
        return practice_engine.format_question_batch_for_whatsapp(practice)
    except Exception as e:
        logger.exception("practice_generation_failed student_id=%s error=%s", student_id, str(e))
        session["awaiting_answer"] = False
        session_manager.save_session(student_id, session)
        return "Sorry, I could not generate that right now. Please try again.\n\n" + _main_menu_text()


def _handle_answer_submission(student_id: str, incoming_text: str, session: Dict[str, Any]) -> str:
    filename = str(session.get("current_lesson_file") or "").strip()
    if not filename:
        _clear_active_practice(session)
        session_manager.save_session(student_id, session)
        return "Sorry, this lesson is not available right now.\n\n" + _main_menu_text()

    questions = session.get("last_generated_questions", [])
    if not isinstance(questions, list) or not questions:
        _clear_active_practice(session)
        session_manager.save_session(student_id, session)
        return "I could not understand your answer. Please try again.\n\n" + _main_menu_text()

    try:
        lesson = load_lesson(filename)
        bundle = practice_engine.evaluate_student_answers(
            lesson=lesson,
            questions=questions,
            student_answer_text=incoming_text,
            session=session,
        )

        # Update deterministic progress.
        lesson_id = str(session.get("current_lesson_id") or lesson.get("lesson_id") or "").strip()
        if lesson_id:
            progress_tracker.update_progress(
                student_id=student_id,
                lesson_id=lesson_id,
                evaluation_results=bundle.get("evaluation", {}),
                difficulty=str(session.get("difficulty") or "normal"),
            )

        session_manager.save_session(student_id, session)
        return practice_engine.format_evaluation_for_whatsapp(bundle) + "\n\n" + _main_menu_text()
    except Exception as e:
        logger.exception("answer_evaluation_failed student_id=%s error=%s", student_id, str(e))
        _clear_active_practice(session)
        session_manager.save_session(student_id, session)
        return "Sorry, I could not generate that right now. Please try again.\n\n" + _main_menu_text()


def _how_am_i_doing(student_id: str, session: Dict[str, Any]) -> str:
    filename = str(session.get("current_lesson_file") or "").strip()
    if not filename:
        session_manager.save_session(student_id, session)
        return "Please select a lesson first.\n\n1. Select Lesson\n7. Exit"

    try:
        lesson = load_lesson(filename)
        lesson_id = str(session.get("current_lesson_id") or lesson.get("lesson_id") or "").strip()
        summary_data = progress_tracker.get_progress_summary_data(student_id=student_id, lesson_id=lesson_id)
        summary = llm_helper.generate_progress_summary(lesson=lesson, progress_summary_data=summary_data, student_state=session)
    except Exception as e:
        logger.exception("progress_summary_failed student_id=%s error=%s", student_id, str(e))
        session_manager.save_session(student_id, session)
        return "Sorry, I could not generate that right now. Please try again.\n\n" + _main_menu_text()

    session_manager.save_session(student_id, session)
    return _format_progress_summary_for_whatsapp(summary) + "\n\n" + _main_menu_text()


def _main_menu_text() -> str:
    return "\n".join(
        [
            "Main menu:",
            "1. Select Lesson",
            "2. Explain Lesson",
            "3. Practice Problem",
            "4. How Am I Doing",
            "5. Make It Easier",
            "6. Make It Harder",
            "7. Exit",
        ]
    )


def _lesson_menu_text(lessons: List[Dict[str, Any]]) -> str:
    lines = ["Select a lesson:", ""]
    for i, item in enumerate(lessons, start=1):
        name = str(item.get("display_name") or f"Lesson {i}").strip()
        lines.append(f"{i}. {name}")
    lines.append(f"{len(lessons) + 1}. Back")
    return "\n".join(lines).strip()


def _format_explanation_for_whatsapp(explanation: Dict[str, Any]) -> str:
    title = str(explanation.get("title") or "").strip()
    exp = str(explanation.get("explanation") or "").strip()
    example = str(explanation.get("example") or "").strip()
    check_q = str(explanation.get("check_question") or "").strip()

    lines: List[str] = []
    if title:
        lines.append(f"Lesson: {title}")
        lines.append("")
    if exp:
        lines.append(exp)
        lines.append("")
    if example:
        lines.append("Example:")
        lines.append(example)
        lines.append("")
    if check_q:
        lines.append("Try this:")
        lines.append(check_q)

    return "\n".join([l for l in lines if l is not None]).strip() or "Sorry, I could not generate that right now."


def _format_progress_summary_for_whatsapp(summary: Dict[str, Any]) -> str:
    text = str(summary.get("summary_text") or "").strip()
    next_step = str(summary.get("recommended_next_step") or "").strip()
    strengths = summary.get("strengths", [])
    weaknesses = summary.get("weaknesses", [])

    lines: List[str] = ["How you're doing:", ""]
    if text:
        lines.append(text)

    if isinstance(strengths, list) and strengths:
        s = ", ".join([str(x) for x in strengths if str(x).strip()][:5])
        if s:
            lines.append("")
            lines.append(f"Strengths: {s}")

    if isinstance(weaknesses, list) and weaknesses:
        w = ", ".join([str(x) for x in weaknesses if str(x).strip()][:5])
        if w:
            lines.append(f"Needs practice: {w}")

    if next_step:
        lines.append("")
        lines.append(f"Next: {next_step}")

    return "\n".join(lines).strip()


def _looks_like_greeting(text: str) -> bool:
    t = text.strip().lower()
    return t in {"hi", "hello", "hey", "hii", "hiii", "hola"} or t.startswith("hi ") or t.startswith("hello ")


def _clear_active_practice(session: Dict[str, Any]) -> None:
    session["awaiting_answer"] = False
    session["last_generated_questions"] = []
    session["last_question_batch_id"] = None


