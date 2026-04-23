"""
FastAPI entry: health check, local test endpoint, WhatsApp Cloud API webhooks.
"""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

import config
import router
import whatsapp_client

logger = logging.getLogger("student_assistant.webhook")

app = FastAPI(title="Student Assistant", version="1.0.0")


class TestMessagePayload(BaseModel):
    phone: str = Field(..., min_length=1)
    text: str = ""


@app.get("/")
async def health_check():
    return {"status": "ok"}


@app.post("/test-message")
async def test_message(payload: TestMessagePayload):
    reply = router.handle_message(payload.phone.strip(), payload.text)
    return {"reply": reply}


@app.get("/webhook")
async def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    if hub_mode == "subscribe" and hub_verify_token == config.VERIFY_TOKEN:
        return PlainTextResponse(content=str(hub_challenge or ""))
    raise HTTPException(status_code=403, detail="Verification failed")


def _parse_whatsapp_messages(body: Any) -> list[tuple[str, str]]:
    """Extract (from_phone, text_body) for each inbound text message."""
    out: list[tuple[str, str]] = []
    if not isinstance(body, dict):
        return out
    entries = body.get("entry")
    if not isinstance(entries, list):
        return out
    for ent in entries:
        if not isinstance(ent, dict):
            continue
        changes = ent.get("changes")
        if not isinstance(changes, list):
            continue
        for ch in changes:
            if not isinstance(ch, dict):
                continue
            value = ch.get("value")
            if not isinstance(value, dict):
                continue
            messages = value.get("messages")
            if not isinstance(messages, list):
                continue
            for msg in messages:
                if not isinstance(msg, dict):
                    continue
                if msg.get("type") != "text":
                    continue
                text_obj = msg.get("text")
                if not isinstance(text_obj, dict):
                    continue
                body_text = text_obj.get("body")
                frm = msg.get("from")
                if frm is not None and body_text is not None:
                    out.append((str(frm).strip(), str(body_text)))
    return out


@app.post("/webhook")
async def whatsapp_webhook(request: Request):
    try:
        body = await request.json()
    except Exception:
        logger.exception("WhatsApp webhook: invalid JSON body")
        return JSONResponse({"status": "ignored"})

    pairs = _parse_whatsapp_messages(body)
    if not pairs:
        return JSONResponse({"status": "ok"})

    for phone, text in pairs:
        try:
            reply = router.handle_message(phone, text)
        except Exception:
            logger.exception("router.handle_message failed for %s", phone)
            continue
        try:
            whatsapp_client.send_text_message(phone, reply)
        except whatsapp_client.WhatsAppConfigurationError:
            logger.warning("WhatsApp not configured; reply not sent.")
        except whatsapp_client.WhatsAppSendError as exc:
            logger.error("WhatsApp send failed: %s", exc)

    return JSONResponse({"status": "ok"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("webhook:app", host="0.0.0.0", port=8000)
