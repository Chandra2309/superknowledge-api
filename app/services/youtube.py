import re
import subprocess
import os
import logging
from googleapiclient.discovery import build
from app.config import settings

logger = logging.getLogger(__name__)


def extract_youtube_id(url: str) -> str | None:
    """Extract the YouTube video ID from various URL formats."""
    patterns = [
        r'(?:youtube\.com/watch\?v=)([a-zA-Z0-9_-]{11})',
        r'(?:youtu\.be/)([a-zA-Z0-9_-]{11})',
        r'(?:youtube\.com/embed/)([a-zA-Z0-9_-]{11})',
        r'(?:youtube\.com/v/)([a-zA-Z0-9_-]{11})',
        r'(?:youtube\.com/shorts/)([a-zA-Z0-9_-]{11})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def get_video_metadata(youtube_id: str) -> dict:
    """Fetch video metadata from YouTube Data API v3."""
    youtube = build("youtube", "v3", developerKey=settings.YOUTUBE_API_KEY)
    request = youtube.videos().list(
        part="snippet,contentDetails",
        id=youtube_id,
    )
    response = request.execute()

    if not response.get("items"):
        raise Exception(f"Video not found or unavailable: {youtube_id}")

    item = response["items"][0]
    snippet = item["snippet"]
    content_details = item["contentDetails"]

    # Parse ISO 8601 duration (e.g. PT1H23M45S) to seconds
    duration_str = content_details["duration"]
    duration_seconds = _parse_iso_duration(duration_str)

    # Best available thumbnail
    thumbnails = snippet.get("thumbnails", {})
    thumbnail_url = (
        thumbnails.get("maxres", {}).get("url")
        or thumbnails.get("high", {}).get("url")
        or thumbnails.get("medium", {}).get("url")
        or f"https://img.youtube.com/vi/{youtube_id}/hqdefault.jpg"
    )

    return {
        "title": snippet.get("title", "Unknown Title"),
        "channel_name": snippet.get("channelTitle", "Unknown Channel"),
        "duration_seconds": duration_seconds,
        "thumbnail_url": thumbnail_url,
    }


def _parse_iso_duration(duration: str) -> int:
    """Parse ISO 8601 duration string to seconds. e.g. PT1H23M45S → 5025"""
    pattern = r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?'
    match = re.match(pattern, duration)
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


def download_video(youtube_url: str, output_dir: str, video_id: str) -> str:
    """
    Download YouTube video at 720p using yt-dlp.
    Returns the path to the downloaded MP4 file.
    """
    output_path = os.path.join(output_dir, f"{video_id}.mp4")

    command = [
        "yt-dlp",
        "-f", "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/best[height<=720][ext=mp4]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", output_path,
        "--no-playlist",
        "--no-warnings",
        "--quiet",
        youtube_url,
    ]

    result = subprocess.run(command, capture_output=True, text=True, timeout=600)

    if result.returncode != 0:
        raise Exception(f"yt-dlp download failed: {result.stderr}")

    if not os.path.exists(output_path):
        raise Exception("Download completed but file not found")

    logger.info(f"Video downloaded: {output_path} ({os.path.getsize(output_path)} bytes)")
    return output_path
