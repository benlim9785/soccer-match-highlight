import yt_dlp
import os

def download_video(url, output_path="downloads"):
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    # Configure yt-dlp options
    ydl_opts = {
        'format': 'best',  # Relax format to best available
        # 'merge_output_format': 'mp4',  # Merge video and audio into mp4
        'outtmpl': os.path.join(output_path, '%(title)s.%(ext)s'),
        'noplaylist': True,
        # 'force_ipv4': True,  # Force IPv4 connection
        'extractor_args': {
            'youtube': {
                'player_client': ['android_creator'], # Try android_creator client
            }
        }
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            print(f"Downloading video from: {url}")
            ydl.download([url])
            print("Download completed successfully!")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    video_url = "https://www.youtube.com/watch?v=X0we8220k74"
    download_video(video_url)
