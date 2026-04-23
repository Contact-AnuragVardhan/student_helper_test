## Student Assistant (LLM-first)

### Run locally (text-only)

From the `student_assistant/` folder:

```bash
python -m pip install -r requirements.txt
uvicorn webhook:app --reload --port 8000
```

Test with:

```bash
curl -X POST http://127.0.0.1:8000/test-message -H "Content-Type: application/json" -d "{\"phone\":\"+14155550123\",\"text\":\"Hi\"}"
```

### Environment variables

- `LLM_API_KEY`
- `LLM_BASE_URL` (OpenAI-compatible)
- `LLM_MODEL` (default: `gpt-4.1-mini`)
- `VERIFY_TOKEN` (default: `student_bot_token`)
- `WHATSAPP_TOKEN`
- `PHONE_NUMBER_ID`

