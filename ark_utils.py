import os
import time
from openai import OpenAI
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# BytePlus / Ark Configuration (from environment variables)
BYTEPLUS_API_KEY = os.getenv("BYTEPLUS_API_KEY")
BYTEPLUS_BASE_URL = os.getenv("BYTEPLUS_BASE_URL", "https://ark.ap-southeast.bytepluses.com/api/v3")
MODEL_NAME = os.getenv("MODEL_NAME")

if not BYTEPLUS_API_KEY:
    raise ValueError("BYTEPLUS_API_KEY not set. Please create a .env file with your API key.")
if not MODEL_NAME:
    raise ValueError("MODEL_NAME not set. Please create a .env file with your model endpoint.")

def get_client():
    return OpenAI(
        api_key=BYTEPLUS_API_KEY,
        base_url=BYTEPLUS_BASE_URL
    )

def upload_video_to_ark(client, video_path, fps=2.0):
    """
    Uploads the video to BytePlus/Ark via OpenAI compatible Files API.
    Waits for processing to complete.
    Returns the File ID.

    Args:
        client: OpenAI-compatible client
        video_path: Path to video file
        fps: Frames per second to extract (0.2-5.0). Higher = more detail, more tokens.
             Recommended: 2-5 for fast sports like soccer.
    """
    try:
        print(f"Uploading {video_path} to Ark (fps={fps})...")
        with open(video_path, "rb") as f:
            # Upload with purpose="user_data" and set fps for video processing
            file_object = client.files.create(
                file=f,
                purpose="user_data",
                extra_body={
                    "preprocess_configs": {
                        "video": {
                            "fps": fps
                        }
                    }
                }
            )
            
        file_id = file_object.id
        print(f"Upload initiated. File ID: {file_id}")
        
        # Wait for processing
        print("Waiting for file processing...")
        while True:
            file_info = client.files.retrieve(file_id)
            status = file_info.status
            # print(f"File Status: {status}")
            
            if status in ["processed", "succeeded", "active"]:
                print(f"File processed: {file_info.id} (Status: {status})")
                break
            elif status == "error":
                print("File processing failed.")
                return None
            
            # Wait for 'uploaded' or 'processing' states
            time.sleep(2)
            
        return file_id
            
    except Exception as e:
        print(f"Upload failed via SDK: {e}")
        return None
