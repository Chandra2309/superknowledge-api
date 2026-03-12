import boto3
import os
import logging
import time
from app.config import settings

logger = logging.getLogger(__name__)


def get_r2_client():
    """Create an S3-compatible client for Cloudflare R2."""
    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        region_name="auto",
    )


def upload_clip(local_path: str, filename: str, video_id: str) -> str:
    """
    Upload a single clip to Cloudflare R2.
    Returns a presigned URL valid for 7 days (604800 seconds).
    Retries up to 3 times on failure.
    """
    client = get_r2_client()
    bucket = settings.R2_BUCKET_NAME
    key = f"clips/{video_id}/{filename}"

    for attempt in range(3):
        try:
            client.upload_file(
                local_path,
                bucket,
                key,
                ExtraArgs={
                    "ContentType": "video/mp4",
                    "CacheControl": "public, max-age=604800",
                },
            )
            # Generate presigned URL valid for 7 days
            presigned_url = client.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=604800,  # 7 days in seconds
            )
            logger.info(f"Uploaded clip to R2: {key}")
            return presigned_url
        except Exception as e:
            logger.warning(f"R2 upload attempt {attempt + 1} failed: {e}")
            if attempt < 2:
                time.sleep(2 ** attempt)
            else:
                raise Exception(f"R2 upload failed after 3 attempts: {e}")

    raise Exception("R2 upload failed")


def upload_all_clips(clips: list[dict], video_id: str) -> list[dict]:
    """Upload all clips to R2. Returns clips with clip_url added."""
    for clip in clips:
        clip["clip_url"] = upload_clip(
            local_path=clip["local_path"],
            filename=clip["filename"],
            video_id=video_id,
        )
    return clips
