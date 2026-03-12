# SuperKnowledge API

Python FastAPI backend for SuperKnowledge.

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill in .env with your API keys
uvicorn app.main:app --reload
```

## Endpoints

- `GET /api/health` — Health check
- `POST /api/videos/process` — Start processing a YouTube video
- `GET /api/videos/{id}/status` — Poll processing status
- `GET /api/videos/{id}` — Get video + clips
- `GET /api/videos/{id}/clips` — Get clips only
- `GET /api/videos/recent` — Recent processed videos

## Deploy

```bash
docker build -t superknowledge-api .
docker run -p 8000:8000 --env-file .env superknowledge-api
```
