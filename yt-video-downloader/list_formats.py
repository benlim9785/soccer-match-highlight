import yt_dlp
import os

def list_formats(url):
    ydl_opts = {
        'force_ipv4': True,
        'noplaylist': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            ydl.list_formats(ydl.extract_info(url, download=False))
        except Exception as e:
            print(f"Error listing formats: {e}")

if __name__ == "__main__":
    video_url = "https://www.youtube.com/watch?v=X0we8220k74"
    list_formats(video_url)
