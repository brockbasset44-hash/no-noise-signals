# No Noise Signals API

FastAPI service for ingesting creator content (emails/transcripts), extracting structured trade signals with Claude 3.5 Sonnet, storing outputs in SQLite, and sending high-urgency Telegram alerts.

## Setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create a `.env` file from `.env.example` and fill in secrets.

## Run

```bash
uvicorn main:app --reload
```

## Endpoints

- `GET /health`
- `POST /ingest`

### Sample `/ingest` payload

```json
{
  "source_type": "manual_transcript",
  "raw_text": "Buy NVDA now. Target move in 3 days, this is urgent.",
  "metadata": {
    "creator": "Example Creator",
    "video_id": "abc123"
  }
}
```

### Response fields

- `urgency_score`: integer from 1 to 10
- `status`: `ACTIONABLE`, `MARKETING`, or `INSUFFICIENT PARAMETERS`
- `asset_ticker`: uppercased ticker or `null`
- `direction`: `LONG`, `SHORT`, or `UNKNOWN`
- `supporting_quote`: quoted evidence from source content

If urgency is `9` or `10`, the API attempts to send a Telegram alert using configured bot credentials.
