"""
Build LLM prompts for each task. Prompts request JSON-only outputs suitable for parsing.
"""

import json
from typing import Any


def _json_only_rules() -> str:
    return (
        "Rules for your reply:\n"
        "- Reply with valid JSON only.\n"
        "- Do not use markdown, code fences, or backticks.\n"
        "- Do not add any text before or after the JSON.\n"
        "- Use simple English. Keep all strings short for WhatsApp.\n"
    )


def _lesson_context_block(lesson: dict[str, Any]) -> str:
    """Compact lesson grounding for prompts."""
    payload = {
        "lesson_id": lesson.get("lesson_id"),
        "display_name": lesson.get("display_name"),
        "grade": lesson.get("grade"),
        "subject": lesson.get("subject"),
        "topic": lesson.get("topic"),
        "language": lesson.get("language"),
        "summary": lesson.get("summary"),
        "concepts": lesson.get("concepts"),
        "examples": lesson.get("examples"),
        "learning_objectives": lesson.get("learning_objectives"),
        "local_context": lesson.get("local_context"),
    }
    return "Lesson context (JSON):\n" + json.dumps(
        payload, ensure_ascii=False, indent=2
    )


def build_explanation_prompt(lesson: dict[str, Any]) -> str:
    """Prompt for structured lesson explanation (schema in developer spec 11.1)."""
    ctx = _lesson_context_block(lesson)
    schema = (
        "Return exactly one JSON object with these keys:\n"
        '- "title" (string, short)\n'
        '- "explanation" (string, 2-4 short sentences, child-friendly)\n'
        '- "example" (string, one short real-life style example)\n'
        '- "check_question" (string, one short question for the student)\n'
    )
    return (
        "You are a friendly tutor. Explain this lesson for the student's grade.\n\n"
        f"{ctx}\n\n"
        f"{schema}\n"
        f"{_json_only_rules()}"
    )


def build_practice_prompt(
    lesson: dict[str, Any],
    difficulty: str,
    recent_performance: str | None = None,
) -> str:
    """
    Prompt for 1-2 practice questions (schema 11.2).
    difficulty: easy | normal | hard
    """
    ctx = _lesson_context_block(lesson)
    perf = (
        f"Recent performance notes:\n{recent_performance.strip()}\n\n"
        if recent_performance and recent_performance.strip()
        else ""
    )
    schema = (
        "Return exactly one JSON object with a key \"questions\" whose value is an array.\n"
        "Include 1 or 2 questions only.\n"
        "Each question object must have:\n"
        '- "question_id" (string, e.g. "q1")\n'
        '- "question_text" (string, clear and short)\n'
        '- "concept" (string, topic tag)\n'
        f'- "difficulty" (string: "{difficulty}" or easy/normal/hard matching the request)\n'
    )
    return (
        "You write short practice problems for chat (WhatsApp).\n"
        f"Difficulty level for this batch: {difficulty}.\n"
        "- easy: simpler numbers and wording, one-step where possible.\n"
        "- normal: grade-level, as in the lesson.\n"
        "- hard: a bit deeper or multi-step when appropriate.\n\n"
        f"{ctx}\n\n"
        f"{perf}"
        f"{schema}\n"
        f"{_json_only_rules()}"
    )


def build_answer_evaluation_prompt(
    lesson: dict[str, Any],
    questions: list[dict[str, Any]],
    student_answer_text: str,
) -> str:
    """Prompt for semantic evaluation (schema 11.3)."""
    ctx = _lesson_context_block(lesson)
    q_json = json.dumps(questions, ensure_ascii=False, indent=2)
    schema = (
        "Return exactly one JSON object with:\n"
        '- "results": array of objects, one per question, each with:\n'
        '  - "question_id" (string)\n'
        "  - \"is_correct\" (boolean)\n"
        '  - "score" (number: 1 if correct, 0 if not, or partial if you use 0-1)\n'
        '  - "feedback" (string, very short)\n'
        '  - "concept" (string)\n'
        '  - "needs_followup" (boolean)\n'
        '- "overall_feedback" (string, one short line)\n'
        "Judge answers by meaning, not exact wording. Accept equivalent forms.\n"
    )
    return (
        "You evaluate student answers for a tutor app.\n\n"
        f"{ctx}\n\n"
        "Questions (JSON):\n"
        f"{q_json}\n\n"
        "Student answer (may cover one or more questions in free text):\n"
        f"{student_answer_text.strip()}\n\n"
        f"{schema}\n"
        f"{_json_only_rules()}"
    )


def build_hint_prompt(
    lesson: dict[str, Any],
    question_text: str,
    student_answer_text: str,
    evaluation_feedback: str | None = None,
) -> str:
    """Prompt for a short hint as structured JSON."""
    ctx = _lesson_context_block(lesson)
    fb = (
        f"Prior feedback already given:\n{evaluation_feedback.strip()}\n\n"
        if evaluation_feedback and evaluation_feedback.strip()
        else ""
    )
    schema = (
        "Return exactly one JSON object with:\n"
        '- "hint_text" (string, one or two short sentences only)\n'
        '- "encourage" (string, one short encouraging line)\n'
        "Do not give the full answer. Nudge thinking only.\n"
    )
    return (
        "The student is stuck or wrong. Give a tiny hint.\n\n"
        f"{ctx}\n\n"
        f"Question:\n{question_text.strip()}\n\n"
        f"What they wrote:\n{student_answer_text.strip()}\n\n"
        f"{fb}"
        f"{schema}\n"
        f"{_json_only_rules()}"
    )


def build_progress_summary_prompt(
    lesson: dict[str, Any] | None,
    progress_data: dict[str, Any],
) -> str:
    """
    Turn structured progress metrics into a short student-facing summary (schema 11.4).
    progress_data should be deterministic stats from progress_tracker.
    """
    lesson_note = (
        _lesson_context_block(lesson)
        if lesson
        else "No specific lesson context; summarize overall progress.\n"
    )
    pdata = json.dumps(progress_data, ensure_ascii=False, indent=2)
    schema = (
        "Return exactly one JSON object with:\n"
        '- "summary_text" (string, 2-3 short sentences)\n'
        '- "strengths" (array of short strings)\n'
        '- "weaknesses" (array of short strings)\n'
        '- "recommended_next_step" (string, one short line)\n'
    )
    return (
        "You summarize learning progress for a student in WhatsApp.\n\n"
        f"{lesson_note}\n"
        "Progress data (JSON):\n"
        f"{pdata}\n\n"
        f"{schema}\n"
        f"{_json_only_rules()}"
    )


def build_teacher_insight_prompt(class_or_cohort_data: dict[str, Any]) -> str:
    """Prompt for teacher-facing insight (schema 11.5)."""
    data = json.dumps(class_or_cohort_data, ensure_ascii=False, indent=2)
    schema = (
        "Return exactly one JSON object with:\n"
        '- "teacher_summary" (string, 2-4 short sentences)\n'
        '- "top_struggles" (array of short strings)\n'
        '- "top_strengths" (array of short strings)\n'
        '- "recommended_action" (string, one practical line for the teacher)\n'
    )
    return (
        "You help teachers understand class learning trends.\n\n"
        "Aggregated data (JSON):\n"
        f"{data}\n\n"
        f"{schema}\n"
        f"{_json_only_rules()}"
    )
