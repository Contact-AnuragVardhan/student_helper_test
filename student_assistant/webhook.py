import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

import config
import router
import whatsapp_client


app = FastAPI()


def _setup_logging() -> None:
    log_path = Path(config.LOG_FILE_PATH)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    if root.handlers:
        return

    root.setLevel(logging.INFO)
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    handler.setFormatter(formatter)
    root.addHandler(handler)


_setup_logging()
logger = logging.getLogger(__name__)


@app.get("/")
async def health_check():
    return {"status": "ok"}


@app.post("/test-message")
async def test_message(request: Request):
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON body.")

    phone = str(payload.get("phone") or "").strip()
    text = str(payload.get("text") or "").strip()
    if not phone or not text:
        raise HTTPException(status_code=400, detail="Fields 'phone' and 'text' are required.")

    reply_text = router.handle_message(phone, text)
    return {"reply": reply_text}


@app.get("/webhook")
async def verify_webhook(request: Request):
    params = dict(request.query_params)
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")

    if mode == "subscribe" and token == config.VERIFY_TOKEN and challenge is not None:
        return PlainTextResponse(str(challenge))

    raise HTTPException(status_code=403, detail="Verification failed.")


@app.post("/webhook")
async def receive_webhook(request: Request):
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"status": "ignored"}, status_code=200)

    phone, text = _extract_phone_and_text(payload)
    if not phone or not text:
        return JSONResponse({"status": "ignored"}, status_code=200)

    try:
        reply_text = router.handle_message(phone, text)
    except Exception as e:
        logger.exception("router_failed phone=%s error=%s", phone, str(e))
        reply_text = "Sorry, something went wrong. Please try again."

    try:
        whatsapp_client.send_text_message(to=phone, text=reply_text)
    except Exception as e:
        logger.exception("whatsapp_send_failed phone=%s error=%s", phone, str(e))

    return JSONResponse({"status": "ok"}, status_code=200)


def _extract_phone_and_text(payload: Any) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract the first WhatsApp message phone number and text body from the webhook payload.
    """
    if not isinstance(payload, dict):
        return (None, None)

    entry = payload.get("entry")
    if not isinstance(entry, list) or not entry:
        return (None, None)

    changes = entry[0].get("changes") if isinstance(entry[0], dict) else None
    if not isinstance(changes, list) or not changes:
        return (None, None)

    value = changes[0].get("value") if isinstance(changes[0], dict) else None
    if not isinstance(value, dict):
        return (None, None)

    messages = value.get("messages")
    if not isinstance(messages, list) or not messages:
        return (None, None)

    msg = messages[0]
    if not isinstance(msg, dict):
        return (None, None)

    phone = msg.get("from")
    phone_s = str(phone).strip() if isinstance(phone, str) else None

    text_body = None
    text_obj = msg.get("text")
    if isinstance(text_obj, dict):
        body = text_obj.get("body")
        if isinstance(body, str):
            text_body = body.strip()

    # Support basic interactive replies later (fallback to id/title if present).
    if not text_body:
        interactive = msg.get("interactive")
        if isinstance(interactive, dict):
            button_reply = interactive.get("button_reply")
            if isinstance(button_reply, dict):
                for k in ("title", "id"):
                    v = button_reply.get(k)
                    if isinstance(v, str) and v.strip():
                        text_body = v.strip()
                        break
            list_reply = interactive.get("list_reply")
            if not text_body and isinstance(list_reply, dict):
                for k in ("title", "id"):
                    v = list_reply.get(k)
                    if isinstance(v, str) and v.strip():
                        text_body = v.strip()
                        break

    return (phone_s, text_body or None)

