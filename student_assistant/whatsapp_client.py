import json
from typing import Any, Dict

import httpx

import config


class WhatsAppClientError(Exception):
    pass


def send_text_message(to: str, text: str) -> Dict[str, Any]:
    """
    Sends a plain text WhatsApp message via WhatsApp Cloud API.
    Returns the API JSON response.
    """
    if not config.WHATSAPP_TOKEN:
        raise WhatsAppClientError("WHATSAPP_TOKEN is not set.")
    if not config.PHONE_NUMBER_ID:
        raise WhatsAppClientError("PHONE_NUMBER_ID is not set.")

    to_s = str(to or "").strip()
    text_s = str(text or "").strip()
    if not to_s:
        raise WhatsAppClientError("'to' is required.")
    if not text_s:
        raise WhatsAppClientError("'text' is required.")

    url = _messages_url(config.PHONE_NUMBER_ID)
    headers = {"Authorization": f"Bearer {config.WHATSAPP_TOKEN}", "Content-Type": "application/json"}

    payload = {
        "messaging_product": "whatsapp",
        "to": to_s,
        "type": "text",
        "text": {"body": text_s},
    }

    try:
        with httpx.Client(timeout=httpx.Timeout(30.0)) as client:
            resp = client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as e:
        raise WhatsAppClientError("WhatsApp send timed out.") from e
    except httpx.HTTPError as e:
        raise WhatsAppClientError(f"WhatsApp send failed: {str(e)}") from e

    if resp.status_code >= 400:
        raise WhatsAppClientError(f"WhatsApp API error ({resp.status_code}): {_safe_error_detail(resp)}")

    try:
        data = resp.json()
        if not isinstance(data, dict):
            return {"raw": data}
        return data
    except json.JSONDecodeError:
        return {"raw_text": resp.text}


def _messages_url(phone_number_id: str) -> str:
    # Keep version configurable via env without changing config.py.
    api_version = (config.__dict__.get("WHATSAPP_API_VERSION") or "").strip()
    if not api_version:
        api_version = "v20.0"
    return f"https://graph.facebook.com/{api_version}/{phone_number_id}/messages"


def _safe_error_detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and isinstance(err.get("message"), str):
                return err["message"]
            return json.dumps(data)[:500]
        return str(data)[:500]
    except Exception:
        return (resp.text or "").strip()[:500] or "Unknown error"

