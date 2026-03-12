import os
import tempfile
import shutil
import logging
from app.services.gemini import analyze_video, validate_analysis
from app.services.youtube import get_video_metadata, download_video
from app.services.video_processor import cut_all_clips
from app.services.storage import upload_all_clips
from app.services import database

logger = logging.getLogger(__name__)


def cleanup_temp_files(temp_dir: str):
    """Remove all temporary files after processing."""
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)
        logger.info(f"Cleaned up temp dir: {temp_dir}")


async def process_video_pipeline(youtube_url: str, video_id: str, youtube_id: str):
    """
    Full video processing pipeline. Called as a background task.

    Steps:
    1. AI Analysis (Gemini)
    2. Download video (yt-dlp)
    3. Cut clips (ffmpeg)
    4. Upload to R2
    5. Save clips to database
    6. Mark as completed
    """
    temp_dir = tempfile.mkdtemp(prefix="sk_")
    logger.info(f"Starting pipeline for video {video_id}, temp dir: {temp_dir}")

    try:
        # Get video duration for validation
        metadata = database.get_video_status(video_id)
        video_duration = metadata.get("duration_seconds", 0) if metadata else 0

        # Step 1: AI Analysis
        logger.info(f"[{video_id}] Step 1: Gemini analysis")
        database.update_video_status(video_id, "analyzing")
        analysis = analyze_video(youtube_url, video_duration)

        is_valid, error = validate_analysis(analysis, video_duration)
        if not is_valid:
            raise Exception(f"Analysis validation failed: {error}")

        concepts = analysis["concepts"]
        logger.info(f"[{video_id}] Found {len(concepts)} concepts")

        # Step 2: Download
        logger.info(f"[{video_id}] Step 2: Downloading video")
        database.update_video_status(video_id, "downloading")
        video_path = download_video(youtube_url, temp_dir, youtube_id)

        # Step 3: Cut clips
        logger.info(f"[{video_id}] Step 3: Cutting {len(concepts)} clips")
        database.update_video_status(video_id, "cutting")
        clips_dir = os.path.join(temp_dir, "clips")
        clips = cut_all_clips(video_path, clips_dir, youtube_id, concepts)

        # Step 4: Upload to R2
        logger.info(f"[{video_id}] Step 4: Uploading to R2")
        database.update_video_status(video_id, "uploading")
        clips = upload_all_clips(clips, youtube_id)

        # Step 5: Save clips to database
        logger.info(f"[{video_id}] Step 5: Saving to database")
        total_optimized = 0
        for clip in clips:
            database.insert_clip({
                "video_id": video_id,
                "sequence": clip["sequence"],
                "title": clip["title"],
                "start_time": clip["start_time"],
                "end_time": clip["end_time"],
                "duration_seconds": clip["duration_seconds"],
                "clip_url": clip["clip_url"],
                "file_size_bytes": clip["file_size_bytes"],
            })
            total_optimized += clip["duration_seconds"]

        # Step 6: Mark as completed
        database.update_video_completed(video_id, len(clips), total_optimized)
        logger.info(f"[{video_id}] Pipeline complete! {len(clips)} clips, {total_optimized}s total")

    except Exception as e:
        logger.error(f"[{video_id}] Pipeline failed: {e}")
        database.update_video_status(video_id, "failed", error_message=str(e)[:500])
        raise

    finally:
        cleanup_temp_files(temp_dir)
