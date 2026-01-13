import json
import re
from ark_utils import get_client, upload_video_to_ark, MODEL_NAME

# --- Configuration ---
# Option 1: Reuse existing uploaded file (set to None to upload new)
FILE_ID = None

# Option 2: Upload a new video with custom fps
VIDEO_PATH = "output_highlights/test_chunk_2min.mp4"  # Path to video if uploading new
VIDEO_FPS = 3  # Frames per second (0.2-5.0). Higher = more detail for fast action

# Easy to modify prompt for testing
# Note: Update VIDEO_DURATION_SECONDS based on your test video length
VIDEO_DURATION_SECONDS = 120  # 10 minutes

PROMPT = f"""
Analyze this soccer match video between Manchester United (RED jerseys) and Manchester City (LIGHT BLUE jerseys).

VIDEO CONTEXT:
- This video clip is {VIDEO_DURATION_SECONDS} seconds long ({VIDEO_DURATION_SECONDS // 60} minutes)
- Report timestamps as SECONDS from the start of this clip (0 to {VIDEO_DURATION_SECONDS})

TEAM ORIENTATION:
- First half: Man United attacks LEFT goal, Man City attacks RIGHT goal
- Second half: Teams switch sides

=== CRITICAL: GOAL vs SHOT ATTEMPT ===

A "Goal" is ONLY when ALL of these are true:
1. The ball is INSIDE the goal net (you can see the ball in or passing through the net)
2. The net BULGES or MOVES from the ball hitting it
3. Players CELEBRATE (arms raised, running to hug teammates, sliding on knees)
4. Play RESTARTS from center circle

A "Shot attempt" is when:
- Player kicks/heads toward goal but goalkeeper SAVES it
- Player kicks toward goal but ball goes WIDE (misses the goal)
- Player kicks toward goal but ball goes OVER the crossbar
- Player kicks toward goal but ball hits POST or CROSSBAR and bounces OUT
- Player kicks toward goal but defender BLOCKS it
- ANY shot where the ball does NOT end up in the net

⚠️ IMPORTANT: If you see a shot but are UNSURE if it went in, report it as "Shot attempt", NOT "Goal"

REPORT THESE EVENTS:
1. "Goal" - Ball visibly in net + celebration + restart from center
2. "Shot attempt" - Player shoots but ball does NOT go in (saved, wide, over, blocked, post)
3. "Yellow card" - Referee holding up yellow card
4. "Red card" - Referee holding up red card

DO NOT REPORT: passes, corners, free kicks, fouls without cards, general play

Return a JSON array of objects with keys:
- 'start_seconds' (integer, 0 to {VIDEO_DURATION_SECONDS})
- 'end_seconds' (integer, 0 to {VIDEO_DURATION_SECONDS})
- 'event' (ONLY: "Goal", "Shot attempt", "Yellow card", or "Red card")
- 'visual_evidence' (describe what you saw: for Goal = ball in net + celebration; for Shot attempt = what happened to the shot)
- 'team' (Manchester United or Manchester City)
- 'confidence' (float, only include if >= 0.90)

Return empty array [] if no events found.
"""

def clean_json_response(response_text):
    """Extracts JSON from markdown code blocks if present."""
    match = re.search(r'```json\n(.*?)\n```', response_text, re.DOTALL)
    if match:
        return match.group(1)
    match = re.search(r'```\n(.*?)\n```', response_text, re.DOTALL)
    if match:
        return match.group(1)
    return response_text

def test_prompt(file_id, prompt):
    """Test a prompt against an already-uploaded video file."""
    client = get_client()

    print(f"Using File ID: {file_id}")
    print(f"Model: {MODEL_NAME}")
    print("-" * 50)
    print("PROMPT:")
    print(prompt[:200] + "..." if len(prompt) > 200 else prompt)
    print("-" * 50)

    try:
        response = client.responses.create(
            model=MODEL_NAME,
            input=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_video",
                            "file_id": file_id
                        },
                        {
                            "type": "input_text",
                            "text": prompt
                        }
                    ]
                }
            ]
        )

        # Parse Response
        content_text = ""
        if hasattr(response, 'output'):
            for item in response.output:
                if hasattr(item, 'content') and isinstance(item.content, list):
                    for content_item in item.content:
                        if hasattr(content_item, 'text'):
                            content_text = content_item.text
                            break
                if hasattr(item, 'message') and hasattr(item.message, 'content'):
                    if isinstance(item.message.content, list):
                        content_text = item.message.content[0].text
                    else:
                        content_text = item.message.content
                    break

        # Fallback
        if not content_text and hasattr(response, 'choices'):
            content_text = response.choices[0].message.content[0].text

        print("\nRAW RESPONSE:")
        print(content_text)
        print("-" * 50)

        # Try to parse as JSON
        try:
            json_str = clean_json_response(content_text)
            highlights = json.loads(json_str)
            print("\nPARSED JSON:")
            print(json.dumps(highlights, indent=2))
            return highlights
        except json.JSONDecodeError as e:
            print(f"\nJSON Parse Error: {e}")
            return None

    except Exception as e:
        print(f"API Error: {e}")
        return None

if __name__ == "__main__":
    client = get_client()

    # Use existing FILE_ID or upload new video
    if FILE_ID:
        file_id = FILE_ID
        print(f"Using existing File ID: {file_id}")
    else:
        print(f"Uploading new video: {VIDEO_PATH} (fps={VIDEO_FPS})")
        file_id = upload_video_to_ark(client, VIDEO_PATH, fps=VIDEO_FPS)
        if not file_id:
            print("Upload failed!")
            exit(1)
        print(f"New File ID: {file_id}")
        print("(Save this FILE_ID to reuse later)")

    test_prompt(file_id, PROMPT)
