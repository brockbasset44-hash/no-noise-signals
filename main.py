import json
from typing import Any, Dict, Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from database import init_db, insert_engine_result, insert_ingestion
from engine import extract_signal, send_telegram_alert_if_needed


load_dotenv()

app = FastAPI(title="No Noise Signals API", version="0.1.0")


class IngestRequest(BaseModel):
    source_type: Literal["email", "manual_transcript"] = Field(
        ..., description="Source of the content: email or manual_transcript"
    )
    raw_text: str = Field(..., min_length=1, description="Email body or transcript text")
    metadata: Optional[Dict[str, Any]] = Field(
        default=None, description="Optional source metadata"
    )


class IngestResponse(BaseModel):
    ingestion_id: int
    result_id: int
    urgency_score: int
    status: str
    asset_ticker: Optional[str]
    direction: str
    supporting_quote: str
    telegram_alert_sent: bool


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/ingest", response_model=IngestResponse)
def ingest(payload: IngestRequest) -> IngestResponse:
    try:
        metadata_json = json.dumps(payload.metadata) if payload.metadata else None
        ingestion_id = insert_ingestion(
            source_type=payload.source_type,
            raw_text=payload.raw_text,
            metadata_json=metadata_json,
        )

        result = extract_signal(raw_text=payload.raw_text, source_type=payload.source_type)
        result_id = insert_engine_result(ingestion_id=ingestion_id, result=result)
        telegram_alert_sent = send_telegram_alert_if_needed(
            result=result, ingestion_id=ingestion_id
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unexpected failure: {exc}") from exc

    return IngestResponse(
        ingestion_id=ingestion_id,
        result_id=result_id,
        urgency_score=result["urgency_score"],
        status=result["status"],
        asset_ticker=result.get("asset_ticker"),
        direction=result["direction"],
        supporting_quote=result["supporting_quote"],
        telegram_alert_sent=telegram_alert_sent,
    )
