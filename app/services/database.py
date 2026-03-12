from supabase import create_client, Client
from app.config import settings
import logging

logger = logging.getLogger(__name__)


def get_client() -> Client:
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_KEY)


def check_video_exists(youtube_id: str) -> dict | None:
    """Check if a video has already been processed. Returns video record or None."""
    try:
        client = get_client()
        result = client.table("videos").select("id, status, error_message").eq("youtube_id", youtube_id).execute()
        if result.data:
            return result.data[0]
        return None
    except Exception as e:
        logger.error(f"Database error checking video existence: {e}")
        return None


def create_video(data: dict) -> str:
    """Insert a new video record. Returns the new video UUID."""
    client = get_client()
    result = client.table("videos").insert(data).execute()
    return result.data[0]["id"]


def delete_video(video_id: str):
    """Delete a video record (and cascade its clips)."""
    client = get_client()
    client.table("videos").delete().eq("id", video_id).execute()


def update_video_status(video_id: str, status: str, error_message: str | None = None):
    """Update the processing status of a video."""
    client = get_client()
    update_data = {"status": status}
    if error_message is not None:
        update_data["error_message"] = error_message
    client.table("videos").update(update_data).eq("id", video_id).execute()


def update_video_completed(video_id: str, total_concepts: int, optimized_duration: int):
    """Mark a video as completed with final stats."""
    client = get_client()
    client.table("videos").update({
        "status": "completed",
        "total_concepts": total_concepts,
        "optimized_duration_seconds": optimized_duration,
    }).eq("id", video_id).execute()


def insert_clip(clip_data: dict):
    """Insert a single clip record."""
    client = get_client()
    client.table("clips").insert(clip_data).execute()


def get_video(video_id: str) -> dict | None:
    """Get a video record with all its clips ordered by sequence."""
    try:
        client = get_client()
        video_result = client.table("videos").select("*").eq("id", video_id).execute()
        if not video_result.data:
            return None
        video = video_result.data[0]
        clips_result = client.table("clips").select("*").eq("video_id", video_id).order("sequence").execute()
        video["clips"] = clips_result.data or []
        return video
    except Exception as e:
        logger.error(f"Database error fetching video {video_id}: {e}")
        return None


def get_video_status(video_id: str) -> dict | None:
    """Get just the status fields for a video."""
    try:
        client = get_client()
        result = client.table("videos").select(
            "id, status, title, channel_name, thumbnail_url, duration_seconds, "
            "total_concepts, optimized_duration_seconds, error_message"
        ).eq("id", video_id).execute()
        if result.data:
            return result.data[0]
        return None
    except Exception as e:
        logger.error(f"Database error fetching status for {video_id}: {e}")
        return None


def get_recent_videos(limit: int = 10) -> list[dict]:
    """Get recently completed videos for the home page."""
    try:
        client = get_client()
        result = client.table("videos").select(
            "id, title, channel_name, thumbnail_url, total_concepts, "
            "duration_seconds, optimized_duration_seconds, created_at"
        ).eq("status", "completed").order("created_at", desc=True).limit(limit).execute()
        return result.data or []
    except Exception as e:
        logger.error(f"Database error fetching recent videos: {e}")
        return []
