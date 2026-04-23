import json
from typing import Any, Dict, List, Optional


def build_explanation_prompt(lesson: Dict[str, Any], student_state: Optional[Dict[str, Any]] = None) -> str:
    lesson_context = _build_lesson_context(lesson)
    student_context = _build_student_context(student_state)

    schema = {
        "title": "Fractions",
        "explanation": "A fraction means part of a whole.",
        "example": "If a roti is cut into 2 equal parts and you eat 1 part, that is 1/2.",
        "check_question": "What does 1/2 mean?",
    }

    return _join_lines(
        [
            _json_only_rules_block(),
            "Task: Explain the lesson to the student in simple English.",
            "Keep it short and WhatsApp-friendly (small phone screen).",
            "Be age-appropriate for the lesson grade.",
            "",
            "Return JSON with exactly these keys: title, explanation, example, check_question.",
            "Use short sentences.",
            "",
            "Lesson context:",
            lesson_context,
            "",
            "Student context (optional):",
            student_context,
            "",
            "Output JSON schema example (values are examples only):",
            json.dumps(schema, ensure_ascii=False),
        ]
    )


def build_practice_prompt(
    lesson: Dict[str, Any],
    difficulty: str,
    student_state: Optional[Dict[str, Any]] = None,
    num_questions: int = 2,
) -> str:
    lesson_context = _build_lesson_context(lesson)
    student_context = _build_student_context(student_state)
    num_questions = 1 if num_questions <= 1 else 2

    schema = {
        "questions": [
            {
                "question_id": "q1",
                "question_text": "What is 1/2 of 8?",
                "concept": "basic fractions",
                "difficulty": "normal",
            }
        ]
    }

    return _join_lines(
        [
            _json_only_rules_block(),
            "Task: Generate practice questions for the current lesson.",
            f"Generate {num_questions} question(s).",
            f"Difficulty: {difficulty}",
            "",
            "Difficulty guidance:",
            "- easy: simpler numbers, simpler wording, direct questions",
            "- normal: grade-appropriate practice",
            "- hard: deeper reasoning, multi-step where appropriate",
            "",
            "Return JSON with this shape:",
            "- top-level key: questions (array)",
            "- each question has: question_id, question_text, concept, difficulty",
            "question_id must be short like q1, q2.",
            "question_text must be one message-friendly sentence.",
            "",
            "Lesson context:",
            lesson_context,
            "",
            "Student context (optional):",
            student_context,
            "",
            "Output JSON schema example (values are examples only):",
            json.dumps(schema, ensure_ascii=False),
        ]
    )


def build_answer_evaluation_prompt(
    lesson: Dict[str, Any],
    questions: List[Dict[str, Any]],
    student_answer_text: str,
    difficulty: str,
    student_state: Optional[Dict[str, Any]] = None,
) -> str:
    lesson_context = _build_lesson_context(lesson)
    student_context = _build_student_context(student_state)
    question_block = _build_questions_context(questions)

    schema = {
        "results": [
            {
                "question_id": "q1",
                "is_correct": True,
                "score": 1,
                "feedback": "Good job. 1/2 of 8 is 4.",
                "concept": "basic fractions",
                "needs_followup": False,
            }
        ],
        "overall_feedback": "Nice work. Review how to write fractions.",
    }

    return _join_lines(
        [
            _json_only_rules_block(),
            "Task: Evaluate the student's answer(s) semantically (not exact match only).",
            "Keep feedback short and kind.",
            f"Difficulty: {difficulty}",
            "",
            "Return JSON with keys: results, overall_feedback.",
            "results is an array with one object per question_id.",
            "Each result must include: question_id, is_correct, score (0 or 1), feedback, concept, needs_followup.",
            "",
            "Lesson context:",
            lesson_context,
            "",
            "Questions to evaluate:",
            question_block,
            "",
            "Student answer text (may include multiple answers):",
            student_answer_text.strip(),
            "",
            "Student context (optional):",
            student_context,
            "",
            "Output JSON schema example (values are examples only):",
            json.dumps(schema, ensure_ascii=False),
        ]
    )


def build_hint_prompt(
    lesson: Dict[str, Any],
    question: Dict[str, Any],
    student_answer_text: str,
    difficulty: str,
    student_state: Optional[Dict[str, Any]] = None,
) -> str:
    lesson_context = _build_lesson_context(lesson)
    student_context = _build_student_context(student_state)

    schema = {
        "hint_text": "Think about how many equal parts make a whole, and what the top and bottom numbers mean.",
    }

    return _join_lines(
        [
            _json_only_rules_block(),
            "Task: Give a short hint (not the full answer).",
            "Keep it one or two short sentences, WhatsApp-friendly.",
            f"Difficulty: {difficulty}",
            "",
            "Return JSON with exactly one key: hint_text.",
            "",
            "Lesson context:",
            lesson_context,
            "",
            "Question:",
            _safe_json(question),
            "",
            "Student answer text:",
            student_answer_text.strip(),
            "",
            "Student context (optional):",
            student_context,
            "",
            "Output JSON schema example (values are examples only):",
            json.dumps(schema, ensure_ascii=False),
        ]
    )


def build_progress_summary_prompt(
    lesson: Dict[str, Any],
    progress_summary_data: Dict[str, Any],
    student_state: Optional[Dict[str, Any]] = None,
) -> str:
    lesson_context = _build_lesson_context(lesson)
    student_context = _build_student_context(student_state)

    schema = {
        "summary_text": "You are doing well on basic fractions but need more help with word problems.",
        "strengths": ["basic fractions"],
        "weaknesses": ["word problems"],
        "recommended_next_step": "Try one more easy practice set.",
    }

    return _join_lines(
        [
            _json_only_rules_block(),
            "Task: Write a short, student-facing progress summary in simple English.",
            "Be encouraging and WhatsApp-friendly.",
            "",
            "Return JSON with keys: summary_text, strengths, weaknesses, recommended_next_step.",
            "strengths and weaknesses must be short phrases in arrays.",
            "",
            "Lesson context:",
            lesson_context,
            "",
            "Structured progress data (do not repeat all numbers; summarize):",
            _safe_json(progress_summary_data),
            "",
            "Student context (optional):",
            student_context,
            "",
            "Output JSON schema example (values are examples only):",
            json.dumps(schema, ensure_ascii=False),
        ]
    )


def build_teacher_insight_prompt(aggregate_progress_data: Dict[str, Any]) -> str:
    schema = {
        "teacher_summary": "Most students understand basic fractions but struggle with word problems.",
        "top_struggles": ["word problems"],
        "top_strengths": ["basic fractions"],
        "recommended_action": "Reteach word problems using simple real-life examples.",
    }

    return _join_lines(
        [
            _json_only_rules_block(),
            "Task: Write a teacher-facing insight summary based on structured aggregate progress data.",
            "Keep it short and actionable.",
            "",
            "Return JSON with keys: teacher_summary, top_struggles, top_strengths, recommended_action.",
            "top_struggles and top_strengths must be arrays of short phrases.",
            "",
            "Aggregate progress data:",
            _safe_json(aggregate_progress_data),
            "",
            "Output JSON schema example (values are examples only):",
            json.dumps(schema, ensure_ascii=False),
        ]
    )


def _json_only_rules_block() -> str:
    return _join_lines(
        [
            "You are a helpful educational assistant.",
            "IMPORTANT OUTPUT RULES:",
            "- Return ONLY valid JSON.",
            "- Do NOT include markdown.",
            "- Do NOT include code fences.",
            "- Do NOT include extra commentary outside the JSON.",
            "- Use simple English.",
            "- Keep outputs short and WhatsApp-friendly.",
        ]
    )


def _build_lesson_context(lesson: Dict[str, Any]) -> str:
    allow_keys = [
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
        "local_context",
    ]
    compact = {k: lesson.get(k) for k in allow_keys if k in lesson}
    return _safe_json(compact)


def _build_questions_context(questions: List[Dict[str, Any]]) -> str:
    # Keep only the fields the LLM needs for evaluation.
    cleaned: List[Dict[str, Any]] = []
    for q in questions or []:
        if not isinstance(q, dict):
            continue
        cleaned.append(
            {
                "question_id": q.get("question_id"),
                "question_text": q.get("question_text"),
                "concept": q.get("concept"),
                "difficulty": q.get("difficulty"),
            }
        )
    return _safe_json({"questions": cleaned})


def _build_student_context(student_state: Optional[Dict[str, Any]]) -> str:
    if not student_state or not isinstance(student_state, dict):
        return "{}"

    allow_keys = [
        "student_id",
        "difficulty",
        "current_lesson_id",
        "awaiting_answer",
        "awaiting_lesson_selection",
        "last_generated_questions",
    ]
    compact = {k: student_state.get(k) for k in allow_keys if k in student_state}
    return _safe_json(compact)


def _safe_json(data: Any) -> str:
    try:
        return json.dumps(data, ensure_ascii=False)
    except TypeError:
        return json.dumps(str(data), ensure_ascii=False)


def _join_lines(lines: List[str]) -> str:
    return "\n".join([line for line in lines if line is not None])

