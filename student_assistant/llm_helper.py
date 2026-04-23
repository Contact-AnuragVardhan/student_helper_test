"""
Centralized OpenAI-compatible LLM calls; returns validated structured dicts.
"""

from typing import Any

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
    LLMResponseParseError,
    LLMResponseValidationError,
    parse_json_response,
    validate_answer_evaluation_response,
    validate_explanation_response,
    validate_practice_response,
    validate_progress_summary_response,
    validate_teacher_insight_response,
)


class LLMConfigurationError(RuntimeError):
    """Missing or invalid LLM configuration (API key, base URL, etc.)."""


class LLMTransportError(RuntimeError):
    """Network, HTTP, or empty response from the LLM API."""


def _ensure_llm_config() -> None:
    if not getattr(config, "USE_LLM", True):
        raise LLMConfigurationError("LLM is disabled (USE_LLM is false).")
    if not (config.LLM_API_KEY or "").strip():
        raise LLMConfigurationError("LLM_API_KEY is not set.")
    if not (config.LLM_BASE_URL or "").strip():
        raise LLMConfigurationError("LLM_BASE_URL is not set.")


def _chat_completions_url() -> str:
    base = (config.LLM_BASE_URL or "").strip().rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/chat/completions"
    return f"{base}/v1/chat/completions"


def _extract_message_content(payload: dict[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMTransportError("LLM response missing choices.")
    first = choices[0]
    if not isinstance(first, dict):
        raise LLMTransportError("Invalid LLM choice shape.")
    msg = first.get("message")
    if not isinstance(msg, dict):
        raise LLMTransportError("LLM response missing message.")
    content = msg.get("content")
    if content is None or not str(content).strip():
        raise LLMTransportError("LLM returned empty content.")
    return str(content).strip()


def _call_llm(user_prompt: str) -> str:
    """Send a single user message; return raw assistant text."""
    _ensure_llm_config()
    url = _chat_completions_url()
    headers = {
        "Authorization": f"Bearer {config.LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": config.LLM_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a helpful tutor assistant. "
                    "Follow the user instructions exactly and reply with JSON only."
                ),
            },
            {"role": "user", "content": user_prompt},
        ],
        "temperature": config.LLM_TEMPERATURE,
        "max_tokens": config.LLM_MAX_TOKENS,
    }
    timeout = float(config.LLM_TIMEOUT)
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise LLMTransportError("LLM request timed out.") from exc
    except httpx.RequestError as exc:
        raise LLMTransportError(f"LLM request failed: {exc}") from exc

    if response.status_code != 200:
        snippet = (response.text or "")[:500]
        raise LLMTransportError(
            f"LLM HTTP {response.status_code}: {snippet}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise LLMTransportError("LLM returned invalid JSON body.") from exc

    if not isinstance(payload, dict):
        raise LLMTransportError("LLM JSON root must be an object.")

    return _extract_message_content(payload)


def _validate_hint_response(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise LLMResponseValidationError("Hint response must be a JSON object.")
    for key in ("hint_text", "encourage"):
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            raise LLMResponseValidationError(
                f'Expected non-empty string for "{key}".'
            )
    return data


def generate_explanation(lesson: dict[str, Any]) -> dict[str, Any]:
    raw = _call_llm(build_explanation_prompt(lesson))
    data = parse_json_response(raw)
    return validate_explanation_response(data)


def generate_practice_questions(
    lesson: dict[str, Any],
    difficulty: str,
    recent_performance: str | None = None,
) -> dict[str, Any]:
    raw = _call_llm(
        build_practice_prompt(lesson, difficulty, recent_performance)
    )
    data = parse_json_response(raw)
    return validate_practice_response(data)


def evaluate_answers(
    lesson: dict[str, Any],
    questions: list[dict[str, Any]],
    student_answer_text: str,
) -> dict[str, Any]:
    raw = _call_llm(
        build_answer_evaluation_prompt(lesson, questions, student_answer_text)
    )
    data = parse_json_response(raw)
    return validate_answer_evaluation_response(data)


def generate_hint(
    lesson: dict[str, Any],
    question_text: str,
    student_answer_text: str,
    evaluation_feedback: str | None = None,
) -> dict[str, Any]:
    raw = _call_llm(
        build_hint_prompt(
            lesson, question_text, student_answer_text, evaluation_feedback
        )
    )
    data = parse_json_response(raw)
    return _validate_hint_response(data)


def generate_progress_summary(
    lesson: dict[str, Any] | None,
    progress_data: dict[str, Any],
) -> dict[str, Any]:
    raw = _call_llm(build_progress_summary_prompt(lesson, progress_data))
    data = parse_json_response(raw)
    return validate_progress_summary_response(data)


def generate_teacher_insight(
    class_or_cohort_data: dict[str, Any],
) -> dict[str, Any]:
    raw = _call_llm(build_teacher_insight_prompt(class_or_cohort_data))
    data = parse_json_response(raw)
    return validate_teacher_insight_response(data)
