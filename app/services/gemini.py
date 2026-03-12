from google import genai
from google.genai import types
import json
import logging
import time
from app.config import settings

logger = logging.getLogger(__name__)

ANALYSIS_PROMPT = """You are an expert educational content analyzer. Your task is to analyze this YouTube lecture video and identify every distinct teaching concept or knowledge segment.

INSTRUCTIONS:
1. Watch the entire video carefully — both the visual content and the audio.
2. Identify every distinct concept, topic, or teaching moment in the lecture.
3. For each concept, mark the PRECISE start and end timestamps.
4. Skip all filler content including: intros, outros, subscribe reminders, sponsor segments, tangential stories, excessive repetition, "welcome back" greetings, self-promotion, and any content that does not teach something new.
5. Each concept clip should be between 60-90 seconds long. If a concept takes longer, split it into logical sub-concepts.
6. Ensure clips start and end at natural speech boundaries — never cut mid-sentence.
7. Maintain the original teaching sequence — concept order must match the video order.
8. Give each concept a clear, concise title that describes what is being taught.

OUTPUT FORMAT:
Return ONLY valid JSON with this exact structure:
{
  "video_title": "Original video title",
  "total_concepts": <number>,
  "original_duration_seconds": <number>,
  "concepts": [
    {
      "sequence": 1,
      "title": "Clear concept title",
      "start_time": "MM:SS",
      "end_time": "MM:SS",
      "duration_seconds": <number>
    }
  ]
}

RULES:
- Timestamps must be in MM:SS format
- Each clip must be between 30 and 120 seconds
- There must be at least 2 concepts identified
- The sum of all clip durations should be significantly less than the original video duration
- Concepts must not overlap in timestamps
- Do not include any text outside the JSON object
"""


def timestamp_to_seconds(ts: str) -> int:
    """Convert MM:SS or HH:MM:SS to total seconds."""
    parts = ts.split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    elif len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    raise ValueError(f"Invalid timestamp format: {ts}")


def validate_analysis(analysis: dict, video_duration_seconds: int) -> tuple[bool, str]:
    """Validate the AI analysis output. Returns (is_valid, error_message)."""
    if "concepts" not in analysis or len(analysis["concepts"]) < 2:
        return False, "Too few concepts identified"

    for i, concept in enumerate(analysis["concepts"]):
        for field in ["sequence", "title", "start_time", "end_time", "duration_seconds"]:
            if field not in concept:
                return False, f"Concept {i+1} missing field: {field}"

        if concept["duration_seconds"] < 30 or concept["duration_seconds"] > 120:
            return False, f"Concept {i+1} duration out of range: {concept['duration_seconds']}s"

        for ts_field in ["start_time", "end_time"]:
            ts = concept[ts_field]
            parts = ts.split(":")
            if len(parts) < 2:
                return False, f"Concept {i+1} invalid timestamp format: {ts}"

        start_sec = timestamp_to_seconds(concept["start_time"])
        end_sec = timestamp_to_seconds(concept["end_time"])

        if start_sec >= end_sec:
            return False, f"Concept {i+1} start >= end"

        if end_sec > video_duration_seconds + 10:  # 10s tolerance
            return False, f"Concept {i+1} end time exceeds video duration"

    # Check no overlapping timestamps
    concepts_sorted = sorted(analysis["concepts"], key=lambda c: timestamp_to_seconds(c["start_time"]))
    for i in range(1, len(concepts_sorted)):
        prev_end = timestamp_to_seconds(concepts_sorted[i - 1]["end_time"])
        curr_start = timestamp_to_seconds(concepts_sorted[i]["start_time"])
        if curr_start < prev_end:
            return False, f"Overlapping timestamps between concept {i} and {i+1}"

    return True, "Valid"


def analyze_video(youtube_url: str, video_duration_seconds: int = 0) -> dict:
    """
    Send a YouTube URL to Gemini 2.5 Flash for lecture analysis.
    Returns structured concept data with timestamps.
    Retries up to 3 times on validation failure.
    """
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    prompt = ANALYSIS_PROMPT
    last_error = ""

    for attempt in range(3):
        if attempt > 0:
            logger.warning(f"Gemini retry attempt {attempt + 1}: {last_error}")
            time.sleep(2 ** attempt)  # exponential backoff
            prompt = ANALYSIS_PROMPT + f"\n\nIMPORTANT: Previous attempt had this error: {last_error}. Please ensure all timestamps are within the video duration and in MM:SS format."

        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    types.Part.from_uri(
                        file_uri=youtube_url,
                        mime_type="video/*",
                    ),
                    types.Part.from_text(text=prompt),
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                    max_output_tokens=8192,
                ),
            )

            result = json.loads(response.text)

            if video_duration_seconds > 0:
                is_valid, error = validate_analysis(result, video_duration_seconds)
                if not is_valid:
                    last_error = error
                    continue

            logger.info(f"Gemini analysis successful: {result.get('total_concepts', 0)} concepts found")
            return result

        except json.JSONDecodeError as e:
            last_error = f"Invalid JSON response: {e}"
        except Exception as e:
            last_error = str(e)
            if "429" in str(e) or "rate" in str(e).lower():
                logger.warning("Gemini rate limit hit, waiting 60s...")
                time.sleep(60)

    raise Exception(f"Gemini analysis failed after 3 attempts. Last error: {last_error}")
