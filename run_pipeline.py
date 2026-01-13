import os
import json
import time
import math
import re
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from moviepy import VideoFileClip
from ark_utils import get_client, upload_video_to_ark, MODEL_NAME

# --- Configuration ---
# VIDEO_PATH = "downloads/sample.mp4"
VIDEO_PATH = "downloads/sample_2x_slow.mp4"
OUTPUT_DIR = "output_highlights"
REJECT_HIGHLIGHT_THRESHOLD_DURATION = 5
CHUNK_DURATION = 60  # 10 minutes (in processed video time)
OVERLAP_DURATION = 30 # 3 minutes (in processed video time)
VIDEO_FPS = 5  # Frames per second for video analysis (0.2-5.0)
MAX_THREADS = 1  # Maximum parallel threads for processing chunks
VIDEO_SPEED = 0.5  # Speed of processed video relative to original
                   # 0.5 = 2x slower (use sample_2x_slow.mp4)
                   # 1.0 = normal speed (use sample.mp4)
                   # Output timestamps will be converted to original video time

# Thread-safe locks
highlights_lock = threading.Lock()
file_ids_lock = threading.Lock()

# File ID cache path
FILE_IDS_CACHE_PATH = os.path.join(OUTPUT_DIR, "chunk_file_ids.json")

def time_to_seconds(time_str):
    """Converts HH:MM:SS to seconds."""
    try:
        parts = time_str.split(':')
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return 0
    except:
        return 0

def seconds_to_time(seconds):
    """Converts seconds to HH:MM:SS."""
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    return "{:02d}:{:02d}:{:02d}".format(int(h), int(m), int(s))

def clean_json_response(response_text):
    """Extracts JSON from markdown code blocks if present."""
    match = re.search(r'```json\n(.*?)\n```', response_text, re.DOTALL)
    if match:
        return match.group(1)
    match = re.search(r'```\n(.*?)\n```', response_text, re.DOTALL)
    if match:
        return match.group(1)
    return response_text

def analyze_chunk(client, file_id, chunk_start_offset, chunk_index, chunk_duration):
    """
    Analyzes a video chunk using the VLM.
    Returns a list of highlights with adjusted timestamps.
    """
    print(f"[Chunk {chunk_index}] Analyzing File ID {file_id}...")

    # Calculate time context for the prompt
    chunk_start_time = seconds_to_time(chunk_start_offset)
    chunk_end_time = seconds_to_time(chunk_start_offset + chunk_duration)
    max_minutes = int(chunk_duration / 60) + 1

    prompt = f"""
Analyze this soccer match video between Manchester United (RED jerseys) and Manchester City (LIGHT BLUE jerseys).

VIDEO CONTEXT:
- This video clip is {int(chunk_duration)} seconds long (approximately {max_minutes} minutes)
- Report timestamps as SECONDS from the start of this clip (0 to {int(chunk_duration)})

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
- 'start_seconds' (integer, 0 to {int(chunk_duration)})
- 'end_seconds' (integer, 0 to {int(chunk_duration)})
- 'event' (ONLY: "Goal", "Shot attempt", "Yellow card", or "Red card")
- 'visual_evidence' (describe what you saw: for Goal = ball in net + celebration; for Shot attempt = what happened to the shot)
- 'team' (Manchester United or Manchester City)
- 'confidence' (float, only include if >= 0.90)

Return empty array [] if no events found.
    """
    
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

        print(f"[Chunk {chunk_index}] Raw VLM Response: {content_text[:300]}...")

        json_str = clean_json_response(content_text)
        highlights = json.loads(json_str)

        # Validate and calculate timestamps
        valid_highlights = []
        for h in highlights:
            # Get seconds from model (relative to chunk start)
            start_sec = int(h.get('start_seconds', 0))
            end_sec = int(h.get('end_seconds', start_sec + 10))  # Default 10s duration

            # VALIDATION: Reject timestamps that exceed chunk duration (with 30s buffer)
            max_valid_time = chunk_duration + 30
            if start_sec > max_valid_time or end_sec > max_valid_time:
                print(f"[Chunk {chunk_index}] REJECTED: {start_sec}s - {end_sec}s exceeds chunk duration ({int(chunk_duration)}s)")
                continue

            # VALIDATION: Reject negative values
            if start_sec < 0 or end_sec < 0:
                print(f"[Chunk {chunk_index}] REJECTED: negative timestamp")
                continue

            # VALIDATION: Reject if start > end
            if start_sec > end_sec:
                print(f"[Chunk {chunk_index}] REJECTED: start_seconds > end_seconds")
                continue

            # Calculate absolute times in processed (slowed) video
            abs_start_slowed = start_sec + chunk_start_offset
            abs_end_slowed = end_sec + chunk_start_offset

            # Convert to original video time (multiply by VIDEO_SPEED)
            # e.g., if VIDEO_SPEED=0.5 (2x slower), 60s in slowed video = 30s in original
            abs_start_original = int(abs_start_slowed * VIDEO_SPEED)
            abs_end_original = int(abs_end_slowed * VIDEO_SPEED)

            duration_original = abs_end_original - abs_start_original
            if duration_original <= REJECT_HIGHLIGHT_THRESHOLD_DURATION:
                print(f"[Chunk {chunk_index}] REJECTED: duration {duration_original}s <= x seconds in original video")
                continue
            # Post-process: Add formatted times (in ORIGINAL video time)
            h['abs_start_seconds'] = abs_start_original
            h['abs_end_seconds'] = abs_end_original
            h['start_time'] = seconds_to_time(abs_start_original)
            h['end_time'] = seconds_to_time(abs_end_original)
            h['chunk_index'] = chunk_index

            # Also store slowed video times for reference
            if VIDEO_SPEED != 1.0:
                h['slowed_start_seconds'] = abs_start_slowed
                h['slowed_end_seconds'] = abs_end_slowed
                h['video_speed'] = VIDEO_SPEED

            valid_highlights.append(h)

        rejected_count = len(highlights) - len(valid_highlights)
        if rejected_count > 0:
            print(f"[Chunk {chunk_index}] Rejected {rejected_count} highlights with invalid timestamps")

        return valid_highlights

    except Exception as e:
        print(f"[Chunk {chunk_index}] Analysis failed: {e}")
        return []

def save_highlights(highlights, output_path):
    """Save highlights to JSON file (thread-safe)."""
    with highlights_lock:
        # Sort by timestamp before saving
        highlights.sort(key=lambda x: x.get('abs_start_seconds', 0))
        with open(output_path, "w") as f:
            json.dump(highlights, f, indent=2)
        print(f"[Save] Total {len(highlights)} highlights saved to {output_path}")


def load_file_ids_cache():
    """Load cached file IDs from JSON file."""
    if os.path.exists(FILE_IDS_CACHE_PATH):
        try:
            with open(FILE_IDS_CACHE_PATH, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}


def save_file_id_to_cache(chunk_key, file_id, file_ids_cache):
    """Save a file ID to cache (thread-safe)."""
    with file_ids_lock:
        file_ids_cache[chunk_key] = {
            "file_id": file_id,
            "uploaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "fps": VIDEO_FPS
        }
        with open(FILE_IDS_CACHE_PATH, "w") as f:
            json.dump(file_ids_cache, f, indent=2)
        print(f"[Cache] Saved file_id {file_id} for {chunk_key}")


def process_chunk(chunk_info, all_highlights, report_path, file_ids_cache):
    """
    Process a single chunk: create, upload, analyze.
    Thread-safe function for parallel processing.
    """
    chunk_index = chunk_info['index']
    current_start = chunk_info['start']
    current_end = chunk_info['end']
    chunk_path = chunk_info['path']
    chunk_key = os.path.basename(chunk_path)  # Use filename as cache key

    print(f"[Chunk {chunk_index}] Starting: {seconds_to_time(current_start)} - {seconds_to_time(current_end)}")

    # Each thread gets its own client
    client = get_client()

    # 1. Create Chunk (if not exists)
    if not os.path.exists(chunk_path):
        print(f"[Chunk {chunk_index}] Creating chunk (fast copy)...")
        cmd = [
            "ffmpeg",
            "-ss", str(current_start),
            "-i", VIDEO_PATH,
            "-t", str(chunk_info['duration']),
            "-c", "copy",
            "-y",
            chunk_path
        ]
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"[Chunk {chunk_index}] Chunk created: {os.path.basename(chunk_path)}")
        except subprocess.CalledProcessError as e:
            print(f"[Chunk {chunk_index}] Error creating chunk: {e}")
            return []
    else:
        print(f"[Chunk {chunk_index}] Chunk already exists, skipping creation.")

    # 2. Check cache for existing file_id, or upload new
    cached = file_ids_cache.get(chunk_key)
    if cached and cached.get('fps') == VIDEO_FPS:
        file_id = cached['file_id']
        print(f"[Chunk {chunk_index}] Reusing cached file_id: {file_id}")
    else:
        # Upload new
        file_id = upload_video_to_ark(client, chunk_path, fps=VIDEO_FPS)
        if file_id:
            save_file_id_to_cache(chunk_key, file_id, file_ids_cache)

    if not file_id:
        print(f"[Chunk {chunk_index}] Upload failed, skipping analysis.")
        return []

    # 3. Analyze Chunk
    highlights = analyze_chunk(client, file_id, current_start, chunk_index, chunk_info['duration'])
    print(f"[Chunk {chunk_index}] Found {len(highlights)} valid highlights.")

    # 4. Thread-safe: add to all_highlights and save
    if highlights:
        with highlights_lock:
            all_highlights.extend(highlights)
        save_highlights(all_highlights, report_path)

    print(f"[Chunk {chunk_index}] Complete!")
    return highlights

def main():
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    report_path = os.path.join(OUTPUT_DIR, "full_match_report.json")

    # Load file IDs cache (for reusing uploads)
    file_ids_cache = load_file_ids_cache()
    if file_ids_cache:
        print(f"Loaded {len(file_ids_cache)} cached file IDs from previous runs.")

    # Load existing highlights if resuming
    all_highlights = []
    processed_chunks = set()
    if os.path.exists(report_path):
        try:
            with open(report_path, "r") as f:
                all_highlights = json.load(f)
            # Track which chunks were already processed
            for h in all_highlights:
                if 'chunk_index' in h:
                    processed_chunks.add(h['chunk_index'])
            print(f"Loaded {len(all_highlights)} existing highlights from previous run.")
            print(f"Already processed chunks: {sorted(processed_chunks)}")
        except:
            all_highlights = []

    print(f"Opening video: {VIDEO_PATH}")
    clip = VideoFileClip(VIDEO_PATH)
    duration = clip.duration
    clip.close()  # Close early, we only needed duration
    print(f"Total Duration: {seconds_to_time(duration)} ({duration}s)")

    step_size = CHUNK_DURATION - OVERLAP_DURATION

    # Generate all chunk info
    chunks_to_process = []
    current_start = 0
    chunk_index = 0

    while current_start < duration:
        chunk_index += 1
        current_end = min(current_start + CHUNK_DURATION, duration)
        chunk_duration = current_end - current_start

        chunk_filename = f"chunk_{chunk_index}_{int(current_start)}_{int(current_end)}.mp4"
        chunk_path = os.path.join(OUTPUT_DIR, chunk_filename)

        # Skip already processed chunks
        if chunk_index in processed_chunks:
            print(f"[Chunk {chunk_index}] Already processed, skipping.")
        else:
            chunks_to_process.append({
                'index': chunk_index,
                'start': current_start,
                'end': current_end,
                'duration': chunk_duration,
                'path': chunk_path
            })

        if current_end >= duration:
            break
        current_start += step_size

    total_chunks = chunk_index
    print(f"\n{'='*50}")
    print(f"Total chunks: {total_chunks}")
    print(f"Chunks to process: {len(chunks_to_process)}")
    print(f"Max parallel threads: {MAX_THREADS}")
    print(f"{'='*50}\n")

    if not chunks_to_process:
        print("All chunks already processed!")
    else:
        # Process chunks in parallel (limited to MAX_THREADS)
        start_time = time.time()

        with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
            # Submit all chunks
            futures = {
                executor.submit(process_chunk, chunk_info, all_highlights, report_path, file_ids_cache): chunk_info
                for chunk_info in chunks_to_process
            }

            # Wait for completion and track progress
            completed = 0
            for future in as_completed(futures):
                chunk_info = futures[future]
                completed += 1
                try:
                    highlights = future.result()
                    print(f"[Progress] {completed}/{len(chunks_to_process)} chunks complete")
                except Exception as e:
                    print(f"[Chunk {chunk_info['index']}] Exception: {e}")

        elapsed = time.time() - start_time
        print(f"\nProcessing time: {elapsed:.1f} seconds")

    # Final save
    save_highlights(all_highlights, report_path)

    print(f"\n{'='*50}")
    print(f"Analysis Complete! Found {len(all_highlights)} total highlights.")
    print(f"Report saved to {report_path}")

if __name__ == "__main__":
    main()
