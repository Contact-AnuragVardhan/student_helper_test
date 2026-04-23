import json
from typing import Any, Dict, List


class ResponseParserError(Exception):
    pass


class JSONParseError(ResponseParserError):
    pass


class SchemaValidationError(ResponseParserError):
    pass


def parse_json_response(raw_text: str) -> Dict[str, Any]:
    """
    Parse raw LLM output into a JSON object (dict).
    Tries:
    1) direct json.loads
    2) extract first top-level JSON object substring and parse
    """
    if raw_text is None:
        raise JSONParseError("Empty response from LLM.")

    text = str(raw_text).strip()
    if not text:
        raise JSONParseError("Empty response from LLM.")

    # Attempt 1: direct JSON
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise JSONParseError("LLM output JSON must be an object.")
        return data
    except json.JSONDecodeError:
        pass

    # Attempt 2: extract first JSON object block
    obj_str = _extract_first_json_object(text)
    if obj_str is None:
        raise JSONParseError("Could not find a JSON object in the LLM response.")

    try:
        data = json.loads(obj_str)
    except json.JSONDecodeError as e:
        raise JSONParseError(f"Malformed JSON in LLM response: {e.msg}") from e

    if not isinstance(data, dict):
        raise JSONParseError("LLM output JSON must be an object.")
    return data


def validate_explanation_response(data: Dict[str, Any]) -> Dict[str, Any]:
    _require_keys(data, ["title", "explanation", "example", "check_question"])
    _require_string(data["title"], "title")
    _require_string(data["explanation"], "explanation")
    _require_string(data["example"], "example")
    _require_string(data["check_question"], "check_question")
    return data


def validate_practice_response(data: Dict[str, Any]) -> Dict[str, Any]:
    _require_keys(data, ["questions"])
    questions = data.get("questions")
    if not isinstance(questions, list) or len(questions) < 1:
        raise SchemaValidationError("Field 'questions' must be a non-empty array.")

    for i, q in enumerate(questions):
        if not isinstance(q, dict):
            raise SchemaValidationError(f"Question #{i + 1} must be an object.")
        _require_keys(q, ["question_id", "question_text", "concept", "difficulty"])
        _require_string(q["question_id"], f"questions[{i}].question_id")
        _require_string(q["question_text"], f"questions[{i}].question_text")
        _require_string(q["concept"], f"questions[{i}].concept")
        _require_string(q["difficulty"], f"questions[{i}].difficulty")

    return data


def validate_answer_evaluation_response(data: Dict[str, Any]) -> Dict[str, Any]:
    _require_keys(data, ["results", "overall_feedback"])
    results = data.get("results")
    if not isinstance(results, list) or len(results) < 1:
        raise SchemaValidationError("Field 'results' must be a non-empty array.")

    for i, r in enumerate(results):
        if not isinstance(r, dict):
            raise SchemaValidationError(f"Result #{i + 1} must be an object.")
        _require_keys(r, ["question_id", "is_correct", "score", "feedback", "concept", "needs_followup"])
        _require_string(r["question_id"], f"results[{i}].question_id")
        if not isinstance(r["is_correct"], bool):
            raise SchemaValidationError(f"results[{i}].is_correct must be a boolean.")
        if not isinstance(r["needs_followup"], bool):
            raise SchemaValidationError(f"results[{i}].needs_followup must be a boolean.")
        if r["score"] not in (0, 1):
            raise SchemaValidationError(f"results[{i}].score must be 0 or 1.")
        _require_string(r["feedback"], f"results[{i}].feedback")
        _require_string(r["concept"], f"results[{i}].concept")

    _require_string(data["overall_feedback"], "overall_feedback")
    return data


def validate_progress_summary_response(data: Dict[str, Any]) -> Dict[str, Any]:
    _require_keys(data, ["summary_text", "strengths", "weaknesses", "recommended_next_step"])
    _require_string(data["summary_text"], "summary_text")
    _require_string(data["recommended_next_step"], "recommended_next_step")

    strengths = data.get("strengths")
    weaknesses = data.get("weaknesses")
    if not isinstance(strengths, list):
        raise SchemaValidationError("Field 'strengths' must be an array.")
    if not isinstance(weaknesses, list):
        raise SchemaValidationError("Field 'weaknesses' must be an array.")
    _require_string_array(strengths, "strengths")
    _require_string_array(weaknesses, "weaknesses")
    return data


def validate_teacher_insight_response(data: Dict[str, Any]) -> Dict[str, Any]:
    _require_keys(data, ["teacher_summary", "top_struggles", "top_strengths", "recommended_action"])
    _require_string(data["teacher_summary"], "teacher_summary")
    _require_string(data["recommended_action"], "recommended_action")

    top_struggles = data.get("top_struggles")
    top_strengths = data.get("top_strengths")
    if not isinstance(top_struggles, list):
        raise SchemaValidationError("Field 'top_struggles' must be an array.")
    if not isinstance(top_strengths, list):
        raise SchemaValidationError("Field 'top_strengths' must be an array.")
    _require_string_array(top_struggles, "top_struggles")
    _require_string_array(top_strengths, "top_strengths")
    return data


def _require_keys(obj: Dict[str, Any], keys: List[str]) -> None:
    missing = [k for k in keys if k not in obj]
    if missing:
        raise SchemaValidationError(f"Missing required keys: {', '.join(missing)}")


def _require_string(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise SchemaValidationError(f"Field '{field_name}' must be a non-empty string.")


def _require_string_array(values: Any, field_name: str) -> None:
    if not isinstance(values, list):
        raise SchemaValidationError(f"Field '{field_name}' must be an array.")
    for i, v in enumerate(values):
        if not isinstance(v, str) or not v.strip():
            raise SchemaValidationError(f"Field '{field_name}[{i}]' must be a non-empty string.")


def _extract_first_json_object(text: str) -> str | None:
    start = text.find("{")
    if start == -1:
        return None

    depth = 0
    in_string = False
    escape = False

    for i in range(start, len(text)):
        ch = text[i]

        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
            continue

        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]

    return None

