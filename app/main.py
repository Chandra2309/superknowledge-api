from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import videos

app = FastAPI(
    title="SuperKnowledge API",
    description="Convert YouTube lectures into scrollable video reels",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://superknowledge.vercel.app",
        "https://*.vercel.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(videos.router, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}
