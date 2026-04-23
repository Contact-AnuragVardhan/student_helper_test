import json
from typing import Any, Dict, List, Optional

import httpx

import config
from prompt_builder import (
    build_answer_evaluation_prompt,
    build_explanation_prompt,
    build_hint_prompt,
    build_practice_prompt,
    build_progress_summary_prompt,
    build_teacher_insight_prompt,
)
from response_parser import (
    JSONParseError,
    SchemaValidationError,
    parse_json_response,
    validate_answer_evaluation_response,
    validate_explanation_response,
    validate_practice_response,
    validate_progress_summary_response,
    validate_teacher_insight_response,
)


class LLMHelperError(Exception):
    pass


class LLMDisabledError(LLMHelperError):
    pass


class LLMCallError(LLMHelperError):
    pass


def generate_explanation(lesson: Dict[str, Any], student_state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    prompt = build_explanation_prompt(lesson=lesson, student_state=student_state)
    raw_text = _call_llm(prompt)
    data = parse_json_response(raw_text)
    return validate_explanation_response(data)


def generate_practice_questions(
    lesson: Dict[str, Any],
    difficulty: str,
    student_state: Optional[Dict[str, Any]] = None,
    num_questions: int = 2,
) -> Dict[str, Any]:
    prompt = build_practice_prompt(
        lesson=lesson, difficulty=difficulty, student_state=student_state, num_questions=num_questions
    )
    raw_text = _call_llm(prompt)
    data = parse_json_response(raw_text)
    return validate_practice_response(data)


def evaluate_answers(
    lesson: Dict[str, Any],
    questions: List[Dict[str, Any]],
    student_answer_text: str,
    difficulty: str,
    student_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    prompt = build_answer_evaluation_prompt(
        lesson=lesson,
        questions=questions,
        student_answer_text=student_answer_text,
        difficulty=difficulty,
        student_state=student_state,
    )
    raw_text = _call_llm(prompt)
    data = parse_json_response(raw_text)
    return validate_answer_evaluation_response(data)


def generate_hint(
    lesson: Dict[str, Any],
    question: Dict[str, Any],
    student_answer_text: str,
    difficulty: str,
    student_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    prompt = build_hint_prompt(
        lesson=lesson,
        question=question,
        student_answer_text=student_answer_text,
        difficulty=difficulty,
        student_state=student_state,
    )
    raw_text = _call_llm(prompt)
    data = parse_json_response(raw_text)
    # Hint schema is intentionally simple; validate minimally here to keep parser module aligned to spec items.
    if "hint_text" not in data or not isinstance(data.get("hint_text"), str) or not data["hint_text"].strip():
        raise SchemaValidationError("Hint response must include non-empty 'hint_text'.")
    return data


def generate_progress_summary(
    lesson: Dict[str, Any],
    progress_summary_data: Dict[str, Any],
    student_state: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    prompt = build_progress_summary_prompt(
        lesson=lesson, progress_summary_data=progress_summary_data, student_state=student_state
    )
    raw_text = _call_llm(prompt)
    data = parse_json_response(raw_text)
    return validate_progress_summary_response(data)


def generate_teacher_insight(aggregate_progress_data: Dict[str, Any]) -> Dict[str, Any]:
    prompt = build_teacher_insight_prompt(aggregate_progress_data=aggregate_progress_data)
    raw_text = _call_llm(prompt)
    data = parse_json_response(raw_text)
    return validate_teacher_insight_response(data)


def _call_llm(prompt: str) -> str:
    if not config.USE_LLM:
        raise LLMDisabledError("LLM is disabled (USE_LLM=false).")

    if not config.LLM_BASE_URL:
        raise LLMCallError("LLM_BASE_URL is not set.")

    if not config.LLM_API_KEY:
        raise LLMCallError("LLM_API_KEY is not set.")

    url = _chat_completions_url(str(config.LLM_BASE_URL))
    headers = {
        "Authorization": f"Bearer {config.LLM_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": config.LLM_MODEL,
        "messages": [
            {"role": "system", "content": "You are a helpful educational assistant."},
            {"role": "user", "content": prompt},
        ],
        "temperature": config.LLM_TEMPERATURE,
        "max_tokens": config.LLM_MAX_TOKENS,
    }

    timeout = httpx.Timeout(config.LLM_TIMEOUT)

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as e:
        raise LLMCallError("LLM request timed out.") from e
    except httpx.HTTPError as e:
        raise LLMCallError(f"LLM request failed: {str(e)}") from e

    if resp.status_code >= 400:
        detail = _safe_error_detail(resp)
        raise LLMCallError(f"LLM API error ({resp.status_code}): {detail}")

    try:
        data = resp.json()
    except json.JSONDecodeError as e:
        raise LLMCallError("LLM API returned non-JSON response.") from e

    content = _extract_message_content(data)
    if not content or not str(content).strip():
        raise LLMCallError("LLM API returned empty content.")
    return str(content)


def _chat_completions_url(base_url: str) -> str:
    b = base_url.rstrip("/")
    # Accept either ".../v1" base or a root base.
    if b.endswith("/v1"):
        return f"{b}/chat/completions"
    return f"{b}/v1/chat/completions"


def _extract_message_content(api_json: Dict[str, Any]) -> str:
    """
    OpenAI-compatible schema:
      choices[0].message.content
    Some providers may return:
      choices[0].text
    """
    choices = api_json.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            msg = first.get("message")
            if isinstance(msg, dict) and isinstance(msg.get("content"), str):
                return msg["content"]
            if isinstance(first.get("text"), str):
                return first["text"]
    return ""


def _safe_error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            # Common OpenAI error: {"error": {"message": "..."}}
            err = data.get("error")
            if isinstance(err, dict) and isinstance(err.get("message"), str):
                return err["message"]
            # Otherwise keep short.
            return json.dumps(data)[:500]
        return str(data)[:500]
    except Exception:
        return (resp.text or "").strip()[:500] or "Unknown error"

