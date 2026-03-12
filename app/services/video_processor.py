import subprocess
import os
import logging
from app.services.gemini import timestamp_to_seconds

logger = logging.getLogger(__name__)


def cut_clip(
    input_path: str,
    output_path: str,
    start_time: str,
    end_time: str,
    buffer_before: float = 1.5,
    buffer_after: float = 0.5,
) -> str:
    """
    Cut a single clip from the video using ffmpeg.
    Re-encodes for precise cuts. Adds small buffers around timestamps.
    """
    start_sec = max(0.0, timestamp_to_seconds(start_time) - buffer_before)
    end_sec = timestamp_to_seconds(end_time) + buffer_after

    command = [
        "ffmpeg",
        "-ss", str(start_sec),
        "-to", str(end_sec),
        "-i", input_path,
        "-c:v", "libx264",
        "-c:a", "aac",
        "-preset", "fast",
        "-crf", "23",
        "-movflags", "+faststart",
        "-y",
        output_path,
    ]

    result = subprocess.run(command, capture_output=True, text=True, timeout=120)

    if result.returncode != 0:
        raise Exception(f"ffmpeg cut failed for {start_time}-{end_time}: {result.stderr[-500:]}")

    return output_path


def cut_all_clips(
    input_path: str,
    output_dir: str,
    video_id: str,
    concepts: list[dict],
) -> list[dict]:
    """
    Cut all clips from a video based on concept timestamps.
    Returns list of clip info dicts with local_path and file_size_bytes.
    """
    os.makedirs(output_dir, exist_ok=True)
    clips = []

    for concept in concepts:
        clip_filename = f"{video_id}_clip_{concept['sequence']:03d}.mp4"
        clip_path = os.path.join(output_dir, clip_filename)

        logger.info(f"Cutting clip {concept['sequence']}: {concept['title']} ({concept['start_time']}-{concept['end_time']})")

        cut_clip(
            input_path=input_path,
            output_path=clip_path,
            start_time=concept["start_time"],
            end_time=concept["end_time"],
        )

        file_size = os.path.getsize(clip_path)
        logger.info(f"Clip {concept['sequence']} cut: {file_size} bytes")

        clips.append({
            "sequence": concept["sequence"],
            "title": concept["title"],
            "start_time": concept["start_time"],
            "end_time": concept["end_time"],
            "duration_seconds": concept["duration_seconds"],
            "local_path": clip_path,
            "filename": clip_filename,
            "file_size_bytes": file_size,
        })

    return clips
