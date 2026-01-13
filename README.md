# Soccer Match Highlight Generator

Automatically generate highlight videos from full soccer match recordings using BytePlus ModelArk's Vision Language Model (VLM).

## Features

- Detects key moments: Goals, Shot attempts, Yellow/Red cards
- Processes long videos by chunking into analyzable segments
- Supports slowed-down video analysis for better frame capture
- Parallel processing with configurable thread limits
- Automatic highlight video compilation

## Prerequisites

- **Python 3.12.12**
- **ffmpeg** (for video processing)
- **BytePlus ModelArk API key**

### Install ffmpeg

**macOS:**
```bash
brew install ffmpeg
```

**Ubuntu/Debian:**
```bash
sudo apt update && sudo apt install ffmpeg
```

**Windows:**
Download from [ffmpeg.org](https://ffmpeg.org/download.html) and add to PATH.

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/yourusername/soccer-match-highlight.git
cd soccer-match-highlight
```

### 2. Create virtual environment

```bash
python3.12 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` with your BytePlus credentials:

```env
BYTEPLUS_API_KEY=your_api_key_here
BYTEPLUS_BASE_URL=https://ark.ap-southeast.bytepluses.com/api/v3
MODEL_NAME=your_model_endpoint_or_model_id
```

**Get your API key:** [BytePlus Console](https://console.byteplus.com/ark/region:ark+ap-southeast-1/apiKey)

### 5. Prepare your video

Place your soccer match video in the `downloads/` folder:

```bash
mkdir -p downloads
# Copy your video file to downloads/sample.mp4
```

## Usage

### Run the full analysis pipeline

```bash
python run_pipeline.py
```

This will:
1. Split the video into chunks
2. Upload each chunk to BytePlus ModelArk
3. Analyze for highlights using VLM
4. Save results to `output_highlights/full_match_report.json`

### Generate highlight video

After running the pipeline:

```bash
python create_highlights.py
```

This will:
1. Deduplicate detected events
2. Extend clip boundaries (10s before, 3s after)
3. Extract and merge clips into `output_highlights/highlights.mp4`

### Test with a single prompt

For testing/debugging prompts:

```bash
python test_prompt.py
```

### Manage uploaded files

If you hit the file quota limit:

```bash
# List all uploaded files
python delete_files.py list

# Delete all files
python delete_files.py delete-all

# Delete specific file
python delete_files.py delete <file_id>
```

## Configuration

Edit the configuration section in `run_pipeline.py`:

```python
VIDEO_PATH = "downloads/sample.mp4"      # Input video path
OUTPUT_DIR = "output_highlights"          # Output directory
CHUNK_DURATION = 120                      # Chunk length in seconds
OVERLAP_DURATION = 60                     # Overlap between chunks
VIDEO_FPS = 2.5                           # Frames per second for analysis (0.2-5.0)
MAX_THREADS = 10                          # Parallel processing threads
VIDEO_SPEED = 0.5                         # Video speed (0.5 = 2x slowed)
REJECT_HIGHLIGHT_THRESHOLD_DURATION = 6   # Min highlight duration in seconds
```

### Video Speed Setting

If analyzing a slowed-down video:
- `VIDEO_SPEED = 1.0` - Normal speed video
- `VIDEO_SPEED = 0.5` - 2x slowed video (recommended for fast action)

To create a 2x slowed video:
```bash
ffmpeg -i downloads/sample.mp4 -filter:v "setpts=2.0*PTS" -filter:a "atempo=0.5" downloads/sample_2x_slow.mp4
```

## Project Structure

```
soccer-match-highlight/
├── run_pipeline.py       # Main analysis pipeline
├── create_highlights.py  # Generate highlight video from results
├── test_prompt.py        # Test prompts on single video
├── delete_files.py       # Manage uploaded files
├── ark_utils.py          # BytePlus API utilities
├── requirements.txt      # Python dependencies
├── .env.example          # Environment variables template
├── .env                  # Your credentials (gitignored)
├── downloads/            # Input videos (gitignored)
└── output_highlights/    # Output files (gitignored)
    ├── full_match_report.json
    ├── chunk_file_ids.json
    ├── clips/
    └── highlights.mp4
```

## API Limits

BytePlus ModelArk video understanding limits:
- **Max frames per video:** 640
- **FPS range:** 0.2 - 5.0
- **Max file size:** 50 MB per chunk
- **Token usage:** 10k - 80k per video

## Troubleshooting

### FileQuotaExceeded Error

```
Error code: 403 - OperationDenied.FileQuotaExceeded
```

Delete uploaded files to free up quota:
```bash
python delete_files.py delete-all
```

### Missing API Key Error

```
ValueError: BYTEPLUS_API_KEY not set
```

Make sure you've created `.env` file with your credentials:
```bash
cp .env.example .env
# Edit .env with your API key
```

### ffmpeg not found

Make sure ffmpeg is installed and in your PATH:
```bash
ffmpeg -version
```

## License

MIT License
