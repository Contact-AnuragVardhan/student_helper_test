"""
Practice question lifecycle: generate batches via LLM, evaluate answers, format for WhatsApp.
"""

import uuid
from typing import Any

import llm_helper
import session_manager


def _sync_session(student_id: str, session: dict[str, Any]) -> None:
    """Copy canonical session into the caller's dict after persistence."""
    if not (student_id or "").strip():
        return
    fresh = session_manager.load_session(student_id)
    session.clear()
    session.update(fresh)


def generate_question_batch(
    lesson: dict[str, Any],
    difficulty: str,
    session: dict[str, Any],
    *,
    recent_performance: str | None = None,
) -> dict[str, Any]:
    """
    Ask the LLM for 1–2 questions, then store batch id and questions on the session
    and set awaiting_answer True.
    """
    out = llm_helper.generate_practice_questions(
        lesson, difficulty, recent_performance
    )
    questions = out["questions"]
    batch_id = f"batch_{uuid.uuid4().hex[:16]}"
    sid = (session.get("student_id") or "").strip()
    session_manager.save_session(
        sid,
        {
            "last_generated_questions": questions,
            "last_question_batch_id": batch_id,
            "awaiting_answer": True,
        },
    )
    _sync_session(sid, session)
    return out


def evaluate_student_answers(
    lesson: dict[str, Any],
    questions: list[dict[str, Any]],
    student_answer_text: str,
    session: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate free-text answers with the LLM and clear awaiting_answer on the session."""
    result = llm_helper.evaluate_answers(
        lesson, questions, student_answer_text
    )
    sid = (session.get("student_id") or "").strip()
    session_manager.save_session(sid, {"awaiting_answer": False})
    _sync_session(sid, session)
    return result


def format_question_batch_for_whatsapp(
    questions: list[dict[str, Any]],
    *,
    header: str = "Practice — reply with your answer.",
) -> str:
    """Short multi-line text for WhatsApp."""
    lines = [header.strip(), ""]
    for i, q in enumerate(questions, start=1):
        text = (q.get("question_text") or "").strip()
        lines.append(f"{i}) {text}")
    return "\n".join(lines).strip()


def format_evaluation_for_whatsapp(
    evaluation: dict[str, Any],
    *,
    max_feedback_lines: int = 6,
) -> str:
    """Compact feedback + per-question lines for WhatsApp."""
    overall = (evaluation.get("overall_feedback") or "").strip()
    lines: list[str] = []
    if overall:
        lines.append(overall)
        lines.append("")
    results = evaluation.get("results") or []
    if not isinstance(results, list):
        return "\n".join(lines).strip()
    for r in results[:max_feedback_lines]:
        if not isinstance(r, dict):
            continue
        qid = (r.get("question_id") or "?").strip()
        ok = r.get("is_correct")
        mark = "Yes" if ok is True else "No"
        fb = (r.get("feedback") or "").strip()
        lines.append(f"{qid}: {mark} — {fb}")
    return "\n".join(lines).strip()
