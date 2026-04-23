"""
Send plain text via WhatsApp Cloud API (synchronous).
"""

import os
from typing import Any

import httpx

import config

# Graph API version for https://graph.facebook.com/{version}/{phone-number-id}/messages
_WHATSAPP_API_VERSION = os.environ.get("WHATSAPP_API_VERSION", "v21.0")
_GRAPH_BASE = os.environ.get("WHATSAPP_GRAPH_BASE", "https://graph.facebook.com").rstrip(
    "/"
)
_MAX_BODY = 4096


class WhatsAppConfigurationError(RuntimeError):
    """WHATSAPP_TOKEN or PHONE_NUMBER_ID is missing."""


class WhatsAppSendError(RuntimeError):
    """The Cloud API returned an error or the request failed."""


def send_text_message(to: str, text: str) -> dict[str, Any]:
    """
    Send a text message to one recipient.

    `to` should be the WhatsApp-enabled phone in international format (digits,
    often without a leading +, as required by Meta).

    Returns the JSON object from a successful API response.
    Raises WhatsAppConfigurationError or WhatsAppSendError on failure.
    """
    token = (config.WHATSAPP_TOKEN or "").strip()
    phone_id = (config.PHONE_NUMBER_ID or "").strip()
    if not token or not phone_id:
        raise WhatsAppConfigurationError(
            "WHATSAPP_TOKEN and PHONE_NUMBER_ID must be set to send messages."
        )

    recipient = (to or "").strip()
    if not recipient:
        raise WhatsAppSendError("Recipient phone number is empty.")

    body = (text or "")[:_MAX_BODY]

    url = f"{_GRAPH_BASE}/{_WHATSAPP_API_VERSION}/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "text",
        "text": {"preview_url": False, "body": body},
    }

    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.post(url, headers=headers, json=payload)
    except httpx.RequestError as exc:
        raise WhatsAppSendError(f"WhatsApp request failed: {exc}") from exc

    if r.status_code != 200:
        snippet = (r.text or "")[:800]
        raise WhatsAppSendError(f"WhatsApp HTTP {r.status_code}: {snippet}")

    try:
        data = r.json()
    except ValueError as exc:
        raise WhatsAppSendError("WhatsApp returned non-JSON body.") from exc

    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        raise WhatsAppSendError(f"WhatsApp API error: {err}")

    return data if isinstance(data, dict) else {}
