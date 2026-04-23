import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import llm_helper


class PracticeEngineError(Exception):
    pass


def generate_question_batch(lesson: Dict[str, Any], difficulty: str, session: Dict[str, Any]) -> Dict[str, Any]:
    """
    Calls LLM to generate 1–2 questions and stores them in the provided session dict.
    Returns the structured practice response dict (validated by llm_helper).
    """
    if not isinstance(session, dict):
        raise PracticeEngineError("session must be a dict.")

    student_state = _student_state_for_prompt(session)
    practice = llm_helper.generate_practice_questions(
        lesson=lesson,
        difficulty=difficulty,
        student_state=student_state,
        num_questions=2,
    )

    batch_id = _new_batch_id()
    questions = practice.get("questions", [])

    session["last_generated_questions"] = questions
    session["last_question_batch_id"] = batch_id
    session["awaiting_answer"] = True
    session["awaiting_lesson_selection"] = False
    session["updated_at"] = _now_iso()

    return practice


def evaluate_student_answers(
    lesson: Dict[str, Any],
    questions: List[Dict[str, Any]],
    student_answer_text: str,
    session: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Evaluate student's free-text answer(s) for the provided questions.
    Stores evaluation summary in the session dict.
    Returns the structured evaluation response dict.
    """
    if not isinstance(session, dict):
        raise PracticeEngineError("session must be a dict.")
    if not isinstance(questions, list) or not questions:
        raise PracticeEngineError("questions must be a non-empty list.")
    if not isinstance(student_answer_text, str) or not student_answer_text.strip():
        raise PracticeEngineError("student_answer_text must be non-empty.")

    difficulty = str(session.get("difficulty") or "normal")
    student_state = _student_state_for_prompt(session)

    evaluation = llm_helper.evaluate_answers(
        lesson=lesson,
        questions=questions,
        student_answer_text=student_answer_text,
        difficulty=difficulty,
        student_state=student_state,
    )

    hint: Optional[Dict[str, Any]] = None
    followup_q = _first_followup_question(questions, evaluation)
    if followup_q is not None:
        try:
            hint = llm_helper.generate_hint(
                lesson=lesson,
                question=followup_q,
                student_answer_text=student_answer_text,
                difficulty=difficulty,
                student_state=student_state,
            )
        except Exception:
            hint = None

    session["awaiting_answer"] = False
    session["updated_at"] = _now_iso()
    session["last_evaluation"] = evaluation
    session["last_hint"] = hint or {}

    return {"evaluation": evaluation, "hint": hint or {}}


def format_question_batch_for_whatsapp(practice: Dict[str, Any]) -> str:
    questions = practice.get("questions", [])
    if not isinstance(questions, list) or not questions:
        return "Sorry, I could not generate a practice problem right now. Please try again."

    lines: List[str] = ["Practice time! Reply with your answer."]
    for idx, q in enumerate(questions, start=1):
        text = ""
        if isinstance(q, dict):
            text = str(q.get("question_text") or "").strip()
        if not text:
            continue
        lines.append(f"{idx}) {text}")
    return "\n".join(lines).strip()


def format_evaluation_for_whatsapp(evaluation_bundle: Dict[str, Any]) -> str:
    evaluation = evaluation_bundle.get("evaluation") if isinstance(evaluation_bundle, dict) else None
    hint = evaluation_bundle.get("hint") if isinstance(evaluation_bundle, dict) else None

    if not isinstance(evaluation, dict):
        return "Sorry, I could not check that right now. Please try again."

    results = evaluation.get("results", [])
    overall = str(evaluation.get("overall_feedback") or "").strip()

    lines: List[str] = []
    if isinstance(results, list):
        for r in results:
            if not isinstance(r, dict):
                continue
            fb = str(r.get("feedback") or "").strip()
            if fb:
                lines.append(fb)

    if overall:
        if lines:
            lines.append("")
        lines.append(overall)

    hint_text = ""
    if isinstance(hint, dict):
        hint_text = str(hint.get("hint_text") or "").strip()

    if hint_text:
        lines.append("")
        lines.append(f"Hint: {hint_text}")

    return "\n".join(lines).strip() or "Thanks! Keep going."


def _first_followup_question(
    questions: List[Dict[str, Any]], evaluation: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """
    Returns the first question dict that needs_followup, if any.
    """
    results = evaluation.get("results", [])
    if not isinstance(results, list):
        return None

    needs_ids = []
    for r in results:
        if not isinstance(r, dict):
            continue
        if r.get("needs_followup") is True:
            qid = r.get("question_id")
            if isinstance(qid, str) and qid.strip():
                needs_ids.append(qid.strip())

    if not needs_ids:
        return None

    id_set = set(needs_ids)
    for q in questions:
        if not isinstance(q, dict):
            continue
        qid = q.get("question_id")
        if isinstance(qid, str) and qid.strip() in id_set:
            return q
    return None


def _student_state_for_prompt(session: Dict[str, Any]) -> Dict[str, Any]:
    # Keep small and stable; prompt_builder also filters keys but we keep this minimal.
    return {
        "student_id": session.get("student_id"),
        "difficulty": session.get("difficulty"),
        "current_lesson_id": session.get("current_lesson_id"),
        "awaiting_answer": session.get("awaiting_answer"),
        "awaiting_lesson_selection": session.get("awaiting_lesson_selection"),
        "last_generated_questions": session.get("last_generated_questions", []),
    }


def _new_batch_id() -> str:
    return uuid.uuid4().hex


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

