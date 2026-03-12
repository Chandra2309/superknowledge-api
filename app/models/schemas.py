from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from uuid import UUID


# --- Request Models ---

class ProcessVideoRequest(BaseModel):
    youtube_url: str


# --- Response Models ---

class ProcessVideoResponse(BaseModel):
    video_id: str
    status: str
    message: str
    cached: bool


class VideoStatusResponse(BaseModel):
    video_id: str
    status: str
    title: Optional[str] = None
    channel_name: Optional[str] = None
    thumbnail_url: Optional[str] = None
    duration_seconds: Optional[int] = None
    total_concepts: Optional[int] = None
    optimized_duration_seconds: Optional[int] = None
    error_message: Optional[str] = None


class ClipResponse(BaseModel):
    id: Optional[str] = None
    sequence: int
    title: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    duration_seconds: int
    clip_url: str


class VideoDetailResponse(BaseModel):
    video_id: str
    youtube_url: str
    youtube_id: str
    title: str
    channel_name: str
    thumbnail_url: str
    duration_seconds: int
    total_concepts: int
    optimized_duration_seconds: int
    status: str
    created_at: str
    clips: list[ClipResponse]


class ClipsListResponse(BaseModel):
    video_id: str
    total_clips: int
    clips: list[ClipResponse]


class RecentVideoResponse(BaseModel):
    video_id: str
    title: str
    channel_name: str
    thumbnail_url: str
    total_concepts: int
    duration_seconds: int
    optimized_duration_seconds: int
    created_at: str


class RecentVideosListResponse(BaseModel):
    videos: list[RecentVideoResponse]


class ErrorResponse(BaseModel):
    error: str
    detail: str
