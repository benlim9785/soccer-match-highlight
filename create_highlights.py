"""
Simple highlight video creator.
- Deduplicates events within 20-second window
- Extends clips: 10 seconds before, 3 seconds after
- Merges all clips into final highlight video
"""
import json
import os
import subprocess

# --- Configuration ---
REPORT_PATH = "output_highlights/full_match_report.json"
VIDEO_PATH = "downloads/sample.mp4"
OUTPUT_DIR = "output_highlights/clips"
FINAL_OUTPUT = "output_highlights/highlights.mp4"

DEDUP_WINDOW = 20  # Merge events within 20 seconds
EXTEND_BEFORE = 10  # Add 10 seconds before event
EXTEND_AFTER = 3    # Add 3 seconds after event


def get_video_duration(video_path):
    """Get video duration in seconds using ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def load_events(report_path):
    """Load events from JSON report."""
    with open(report_path, "r") as f:
        return json.load(f)


def deduplicate_events(events, window_seconds=20):
    """Merge events that are within window_seconds of each other."""
    if not events:
        return []

    # Sort by start time
    sorted_events = sorted(events, key=lambda e: e.get('abs_start_seconds', 0))

    merged = []
    current_group = [sorted_events[0]]

    for event in sorted_events[1:]:
        current_start = event.get('abs_start_seconds', 0)
        group_start = current_group[0].get('abs_start_seconds', 0)

        # Check if within window of the group's first event
        if current_start - group_start <= window_seconds:
            current_group.append(event)
        else:
            # Merge current group and start new one
            merged.append(merge_event_group(current_group))
            current_group = [event]

    # Don't forget last group
    merged.append(merge_event_group(current_group))

    return merged


def merge_event_group(events):
    """Merge a group of events into one."""
    if len(events) == 1:
        return events[0]

    # Take union of time range
    start = min(e.get('abs_start_seconds', 0) for e in events)
    end = max(e.get('abs_end_seconds', 0) for e in events)

    # Keep highest confidence event's details
    best = max(events, key=lambda e: e.get('confidence', 0))

    merged = best.copy()
    merged['abs_start_seconds'] = start
    merged['abs_end_seconds'] = end
    merged['merged_count'] = len(events)

    return merged


def extend_boundaries(events, video_duration, before=10, after=3):
    """Extend event boundaries."""
    for event in events:
        start = event.get('abs_start_seconds', 0)
        end = event.get('abs_end_seconds', start + 10)

        # Extend with clamping
        event['clip_start'] = max(0, start - before)
        event['clip_end'] = min(video_duration, end + after)
        event['clip_duration'] = event['clip_end'] - event['clip_start']

    return events


def resolve_overlaps(events):
    """Merge overlapping clips."""
    if len(events) <= 1:
        return events

    resolved = [events[0]]

    for event in events[1:]:
        last = resolved[-1]

        # Check for overlap
        if event['clip_start'] < last['clip_end']:
            # Merge: extend last clip's end
            last['clip_end'] = max(last['clip_end'], event['clip_end'])
            last['clip_duration'] = last['clip_end'] - last['clip_start']
            last['merged_events'] = last.get('merged_events', 1) + 1
        else:
            resolved.append(event)

    return resolved


def extract_clip(video_path, start, duration, output_path):
    """Extract a clip using ffmpeg."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start),
        "-i", video_path,
        "-t", str(duration),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "22",
        "-c:a", "aac",
        "-b:a", "128k",
        output_path
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error extracting clip: {e.stderr.decode()[:200]}")
        return False


def concatenate_clips(clip_paths, output_path):
    """Concatenate clips into final video."""
    # Create file list
    list_file = os.path.join(os.path.dirname(output_path), "clips_list.txt")

    with open(list_file, "w") as f:
        for clip in clip_paths:
            # Use absolute path
            abs_path = os.path.abspath(clip)
            f.write(f"file '{abs_path}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", list_file,
        "-c", "copy",
        output_path
    ]

    try:
        subprocess.run(cmd, check=True, capture_output=True)
        print(f"Final highlight saved: {output_path}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error concatenating: {e.stderr.decode()[:200]}")
        return False


def format_time(seconds):
    """Format seconds to HH:MM:SS."""
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def main():
    print("=" * 60)
    print("HIGHLIGHT VIDEO CREATOR")
    print("=" * 60)

    # Check inputs exist
    if not os.path.exists(REPORT_PATH):
        print(f"Error: Report not found: {REPORT_PATH}")
        return

    if not os.path.exists(VIDEO_PATH):
        print(f"Error: Video not found: {VIDEO_PATH}")
        return

    # Create output directory
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Get video duration
    print(f"\nSource video: {VIDEO_PATH}")
    video_duration = get_video_duration(VIDEO_PATH)
    print(f"Video duration: {format_time(video_duration)} ({video_duration:.1f}s)")

    # Load events
    events = load_events(REPORT_PATH)
    print(f"\nLoaded {len(events)} raw events")

    # Deduplicate
    events = deduplicate_events(events, DEDUP_WINDOW)
    print(f"After dedup ({DEDUP_WINDOW}s window): {len(events)} events")

    # Extend boundaries
    events = extend_boundaries(events, video_duration, EXTEND_BEFORE, EXTEND_AFTER)
    print(f"Extended boundaries: -{EXTEND_BEFORE}s / +{EXTEND_AFTER}s")

    # Resolve overlaps
    events = resolve_overlaps(events)
    print(f"After overlap resolution: {len(events)} clips")

    # Show clip summary
    print("\n" + "-" * 60)
    print("CLIPS TO EXTRACT:")
    print("-" * 60)

    total_duration = 0
    for i, event in enumerate(events):
        duration = event['clip_duration']
        total_duration += duration
        print(f"  {i+1:2d}. {format_time(event['clip_start'])} - {format_time(event['clip_end'])} "
              f"({duration:.1f}s) [{event.get('event', 'Unknown')}]")

    print("-" * 60)
    print(f"Total highlight duration: {format_time(total_duration)} ({total_duration:.1f}s)")
    print("-" * 60)

    # Extract clips
    print("\nExtracting clips...")
    clip_paths = []

    for i, event in enumerate(events):
        clip_name = f"clip_{i+1:03d}.mp4"
        clip_path = os.path.join(OUTPUT_DIR, clip_name)

        print(f"  [{i+1}/{len(events)}] Extracting {clip_name}...", end=" ")

        if extract_clip(VIDEO_PATH, event['clip_start'], event['clip_duration'], clip_path):
            clip_paths.append(clip_path)
            print("OK")
        else:
            print("FAILED")

    # Concatenate
    print(f"\nConcatenating {len(clip_paths)} clips...")

    if concatenate_clips(clip_paths, FINAL_OUTPUT):
        print("\n" + "=" * 60)
        print("DONE!")
        print(f"Highlight video: {FINAL_OUTPUT}")
        print(f"Total duration: ~{format_time(total_duration)}")
        print("=" * 60)
    else:
        print("Failed to create final highlight video.")


if __name__ == "__main__":
    main()
