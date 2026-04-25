import json
import os
from typing import Any, Dict

import requests
from anthropic import Anthropic
from dotenv import load_dotenv


load_dotenv()

MODEL_NAME = "claude-3-5-sonnet-20241022"
VALID_STATUSES = {"ACTIONABLE", "MARKETING", "INSUFFICIENT PARAMETERS"}
VALID_DIRECTIONS = {"LONG", "SHORT", "UNKNOWN"}


def _build_prompt(raw_text: str, source_type: str) -> str:
    return f"""
You are No Noise Signals Truth Engine.
Task: Extract a deterministic JSON object from the input content.

Rules:
1) Return JSON only. No markdown.
2) Required JSON keys exactly:
   - urgency_score (integer 1-10)
   - status (ACTIONABLE | MARKETING | INSUFFICIENT PARAMETERS)
   - asset_ticker (string or null)
   - direction (LONG | SHORT | UNKNOWN)
   - supporting_quote (short direct quote from source text)
3) If the content is vague, speculative, or missing enough specifics to act on:
   status must be "INSUFFICIENT PARAMETERS"
   urgency_score should be low (1-3)
   asset_ticker should be null unless explicitly stated
4) If clearly promotional/non-actionable, use status "MARKETING".
5) supporting_quote must be copied from the text exactly (or as close as possible).
6) Be deterministic and conservative.

Source type: {source_type}
Content:
\"\"\"
{raw_text}
\"\"\"
""".strip()


def _normalize_result(data: Dict[str, Any]) -> Dict[str, Any]:
    urgency = int(data.get("urgency_score", 1))
    urgency = max(1, min(10, urgency))

    status = str(data.get("status", "INSUFFICIENT PARAMETERS")).upper()
    if status not in VALID_STATUSES:
        status = "INSUFFICIENT PARAMETERS"

    asset_ticker = data.get("asset_ticker")
    if asset_ticker is not None:
        asset_ticker = str(asset_ticker).strip().upper() or None

    direction = str(data.get("direction", "UNKNOWN")).upper()
    if direction not in VALID_DIRECTIONS:
        direction = "UNKNOWN"

    supporting_quote = str(data.get("supporting_quote", "")).strip()
    if not supporting_quote:
        supporting_quote = "Insufficient clear signal."

    # Compliance rule: vague signals must be insufficient parameters.
    if status == "INSUFFICIENT PARAMETERS":
        urgency = min(urgency, 3)
        if not asset_ticker:
            asset_ticker = None
        direction = "UNKNOWN"

    return {
        "urgency_score": urgency,
        "status": status,
        "asset_ticker": asset_ticker,
        "direction": direction,
        "supporting_quote": supporting_quote,
    }


def extract_signal(raw_text: str, source_type: str) -> Dict[str, Any]:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set in environment.")

    client = Anthropic(api_key=api_key)
    prompt = _build_prompt(raw_text=raw_text, source_type=source_type)

    response = client.messages.create(
        model=MODEL_NAME,
        max_tokens=300,
        temperature=0,
        messages=[{"role": "user", "content": prompt}],
    )

    text = ""
    for block in response.content:
        if getattr(block, "type", None) == "text":
            text += block.text

    if not text.strip():
        raise RuntimeError("Truth Engine returned an empty response.")

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Truth Engine returned non-JSON output: {text}") from exc

    return _normalize_result(parsed)


def send_telegram_alert_if_needed(result: Dict[str, Any], ingestion_id: int) -> bool:
    urgency = int(result["urgency_score"])
    if urgency < 9:
        return False

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        return False

    message = (
        "No Noise Signals Alert\n"
        f"Ingestion ID: {ingestion_id}\n"
        f"Urgency: {result['urgency_score']}/10\n"
        f"Status: {result['status']}\n"
        f"Ticker: {result.get('asset_ticker')}\n"
        f"Direction: {result.get('direction')}\n"
        f"Quote: {result['supporting_quote']}"
    )

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        return True
    except requests.RequestException:
        return False
