"""
Parse and validate structured JSON from LLM raw text.
"""

import json
from typing import Any


class LLMResponseParseError(ValueError):
    """Could not extract valid JSON from the model output."""


class LLMResponseValidationError(ValueError):
    """JSON parsed but does not match the expected schema."""


def _non_empty_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LLMResponseValidationError(f'Expected non-empty string for "{field}".')
    return value.strip()


def _bool_val(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise LLMResponseValidationError(f'Expected boolean for "{field}".')
    return value


def _number_score(value: Any, field: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LLMResponseValidationError(f'Expected number for "{field}".')
    return value


def parse_json_response(raw_text: str) -> dict[str, Any]:
    """
    Parse the first JSON object found in raw LLM output.
    Tolerates optional markdown fences and surrounding whitespace.
    """
    if raw_text is None:
        raise LLMResponseParseError("Empty LLM response (None).")
    text = str(raw_text).strip()
    if not text:
        raise LLMResponseParseError("Empty LLM response.")

    # Strip ``` or ```json ... ``` wrappers
    if text.startswith("```"):
        lines = text.splitlines()
        body_lines: list[str] = []
        started = False
        for line in lines:
            if not started:
                if line.strip().startswith("```"):
                    started = True
                    rest = line.strip()[3:].lstrip()
                    if rest.lower().startswith("json"):
                        rest = rest[4:].lstrip()
                    if rest:
                        body_lines.append(rest)
                continue
            if line.strip() == "```":
                break
            body_lines.append(line)
        text = "\n".join(body_lines).strip()
        if not text:
            raise LLMResponseParseError("Markdown code block was empty.")

    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[i:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj

    raise LLMResponseParseError("No valid JSON object found in LLM response.")


def validate_explanation_response(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise LLMResponseValidationError("Explanation response must be a JSON object.")
    for key in ("title", "explanation", "example", "check_question"):
        _non_empty_str(data.get(key), key)
    return data


def validate_practice_response(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise LLMResponseValidationError("Practice response must be a JSON object.")
    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        raise LLMResponseValidationError(
            '"questions" must be a non-empty array.'
        )
    if len(questions) > 2:
        raise LLMResponseValidationError("At most 2 questions allowed.")
    for i, q in enumerate(questions):
        if not isinstance(q, dict):
            raise LLMResponseValidationError(f"questions[{i}] must be an object.")
        _non_empty_str(q.get("question_id"), f"questions[{i}].question_id")
        _non_empty_str(q.get("question_text"), f"questions[{i}].question_text")
        _non_empty_str(q.get("concept"), f"questions[{i}].concept")
        _non_empty_str(q.get("difficulty"), f"questions[{i}].difficulty")
    return data


def validate_answer_evaluation_response(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise LLMResponseValidationError(
            "Answer evaluation response must be a JSON object."
        )
    results = data.get("results")
    if not isinstance(results, list) or not results:
        raise LLMResponseValidationError('"results" must be a non-empty array.')
    for i, r in enumerate(results):
        if not isinstance(r, dict):
            raise LLMResponseValidationError(f"results[{i}] must be an object.")
        _non_empty_str(r.get("question_id"), f"results[{i}].question_id")
        _bool_val(r.get("is_correct"), f"results[{i}].is_correct")
        _number_score(r.get("score"), f"results[{i}].score")
        _non_empty_str(r.get("feedback"), f"results[{i}].feedback")
        _non_empty_str(r.get("concept"), f"results[{i}].concept")
        _bool_val(r.get("needs_followup"), f"results[{i}].needs_followup")
    _non_empty_str(data.get("overall_feedback"), "overall_feedback")
    return data


def _string_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list):
        raise LLMResponseValidationError(f'"{field}" must be an array of strings.')
    out: list[str] = []
    for i, item in enumerate(value):
        out.append(_non_empty_str(item, f"{field}[{i}]"))
    return out


def validate_progress_summary_response(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise LLMResponseValidationError("Progress summary must be a JSON object.")
    _non_empty_str(data.get("summary_text"), "summary_text")
    _string_list(data.get("strengths"), "strengths")
    _string_list(data.get("weaknesses"), "weaknesses")
    _non_empty_str(data.get("recommended_next_step"), "recommended_next_step")
    return data


def validate_teacher_insight_response(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise LLMResponseValidationError("Teacher insight must be a JSON object.")
    _non_empty_str(data.get("teacher_summary"), "teacher_summary")
    _string_list(data.get("top_struggles"), "top_struggles")
    _string_list(data.get("top_strengths"), "top_strengths")
    _non_empty_str(data.get("recommended_action"), "recommended_action")
    return data
