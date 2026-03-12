from fastapi import APIRouter, BackgroundTasks, Request, HTTPException, Query
from collections import defaultdict
from datetime import datetime, timedelta
import logging

from app.models.schemas import (
    ProcessVideoRequest, ProcessVideoResponse,
    VideoStatusResponse, VideoDetailResponse,
    ClipResponse, ClipsListResponse,
    RecentVideosListResponse, RecentVideoResponse,
)
from app.services.youtube import extract_youtube_id, get_video_metadata
from app.services import database
from app.pipeline.processor import process_video_pipeline

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory rate limiter: 5 requests per IP per hour
_rate_limit_store: dict[str, list] = defaultdict(list)


def _check_rate_limit(ip: str, max_requests: int = 5, window_seconds: int = 3600) -> bool:
    now = datetime.utcnow()
    cutoff = now - timedelta(seconds=window_seconds)
    _rate_limit_store[ip] = [t for t in _rate_limit_store[ip] if t > cutoff]
    if len(_rate_limit_store[ip]) >= max_requests:
        return False
    _rate_limit_store[ip].append(now)
    return True


@router.post("/videos/process", response_model=ProcessVideoResponse)
async def process_video(
    request: Request,
    body: ProcessVideoRequest,
    background_tasks: BackgroundTasks,
):
    client_ip = request.client.host if request.client else "unknown"

    # Rate limit
    if not _check_rate_limit(client_ip):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again in a moment.")

    # Validate YouTube URL
    youtube_id = extract_youtube_id(body.youtube_url)
    if not youtube_id:
        raise HTTPException(status_code=400, detail="Please provide a valid YouTube video URL")

    # Check cache
    existing = database.check_video_exists(youtube_id)
    if existing:
        status = existing["status"]
        video_id = existing["id"]

        if status == "completed":
            return ProcessVideoResponse(
                video_id=str(video_id),
                status="completed",
                message="Video already processed",
                cached=True,
            )
        elif status in ("processing", "analyzing", "downloading", "cutting", "uploading"):
            return ProcessVideoResponse(
                video_id=str(video_id),
                status=status,
                message="Video is already being processed",
                cached=False,
            )
        elif status == "failed":
            # Delete failed record and reprocess
            database.delete_video(video_id)
            logger.info(f"Deleted failed record for {youtube_id}, reprocessing")

    # Fetch YouTube metadata
    try:
        metadata = get_video_metadata(youtube_id)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Could not fetch video metadata: {str(e)}")

    # Create video record
    video_id = database.create_video({
        "youtube_url": body.youtube_url,
        "youtube_id": youtube_id,
        "title": metadata["title"],
        "channel_name": metadata["channel_name"],
        "duration_seconds": metadata["duration_seconds"],
        "thumbnail_url": metadata["thumbnail_url"],
        "status": "processing",
    })

    # Start background processing
    background_tasks.add_task(process_video_pipeline, body.youtube_url, video_id, youtube_id)

    return ProcessVideoResponse(
        video_id=str(video_id),
        status="processing",
        message="Video processing started",
        cached=False,
    )


@router.get("/videos/recent", response_model=RecentVideosListResponse)
async def get_recent_videos(limit: int = Query(default=10, le=20)):
    videos = database.get_recent_videos(limit)
    return RecentVideosListResponse(
        videos=[
            RecentVideoResponse(
                video_id=str(v["id"]),
                title=v["title"],
                channel_name=v["channel_name"],
                thumbnail_url=v["thumbnail_url"],
                total_concepts=v["total_concepts"] or 0,
                duration_seconds=v["duration_seconds"],
                optimized_duration_seconds=v["optimized_duration_seconds"] or 0,
                created_at=str(v["created_at"]),
            )
            for v in videos
        ]
    )


@router.get("/videos/{video_id}/status", response_model=VideoStatusResponse)
async def get_video_status(video_id: str):
    video = database.get_video_status(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="No video with this ID exists")

    return VideoStatusResponse(
        video_id=str(video["id"]),
        status=video["status"],
        title=video.get("title"),
        channel_name=video.get("channel_name"),
        thumbnail_url=video.get("thumbnail_url"),
        duration_seconds=video.get("duration_seconds"),
        total_concepts=video.get("total_concepts"),
        optimized_duration_seconds=video.get("optimized_duration_seconds"),
        error_message=video.get("error_message"),
    )


@router.get("/videos/{video_id}/clips", response_model=ClipsListResponse)
async def get_video_clips(video_id: str):
    video = database.get_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="No video with this ID exists")

    clips = video.get("clips", [])
    return ClipsListResponse(
        video_id=str(video["id"]),
        total_clips=len(clips),
        clips=[
            ClipResponse(
                id=str(c["id"]),
                sequence=c["sequence"],
                title=c["title"],
                start_time=c.get("start_time"),
                end_time=c.get("end_time"),
                duration_seconds=c["duration_seconds"],
                clip_url=c["clip_url"],
            )
            for c in clips
        ],
    )


@router.get("/videos/{video_id}", response_model=VideoDetailResponse)
async def get_video(video_id: str):
    video = database.get_video(video_id)
    if not video:
        raise HTTPException(status_code=404, detail="No video with this ID exists")

    if video["status"] != "completed":
        raise HTTPException(
            status_code=202,
            detail=f"Video is still processing: {video['status']}",
        )

    clips = video.get("clips", [])
    return VideoDetailResponse(
        video_id=str(video["id"]),
        youtube_url=video["youtube_url"],
        youtube_id=video["youtube_id"],
        title=video["title"],
        channel_name=video["channel_name"],
        thumbnail_url=video["thumbnail_url"],
        duration_seconds=video["duration_seconds"],
        total_concepts=video["total_concepts"] or 0,
        optimized_duration_seconds=video["optimized_duration_seconds"] or 0,
        status=video["status"],
        created_at=str(video["created_at"]),
        clips=[
            ClipResponse(
                id=str(c["id"]),
                sequence=c["sequence"],
                title=c["title"],
                start_time=c.get("start_time"),
                end_time=c.get("end_time"),
                duration_seconds=c["duration_seconds"],
                clip_url=c["clip_url"],
            )
            for c in clips
        ],
    )
