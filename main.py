import datetime
import json
import os
import re
import subprocess
import time
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CHANNELS = {
    "PowerPoint": "https://www.tiktok.com/@Jacobppt",
    "Excel": "https://www.tiktok.com/@excelcamp",
    "Canva": "https://www.tiktok.com/@simpleas.off",
}

HISTORY_FILE = "uploaded_ids.txt"

# 1. Client ID
P1 = "918969644957-"
P2 = "vic2irpk47ciupb198svocmu4p0d5v6n"
P3 = ".apps.googleusercontent.com"
CLIENT_ID = P1 + P2 + P3

# 2. Client Secret
S1 = "GOCSPX-"
S2 = "MFP5j0u3l6zC7ENEFy0i9uYMv5_D"
CLIENT_SECRET = S1 + S2

# 3. Refresh Token
T1 = "1//03doyQayOb55rCgYIARAAGAMSSQF-L9IrxS3dzn6P"
T2 = "FrdmxLk7LCCa0QvwbuLcQT9u8yaOjcz2_sVpOLVkDCty"
T3 = "osKuMWS1me-mihXQjrP3kUGpyXM86TnLOXzt5Wo"
REFRESH_TOKEN = T1 + T2 + T3

TOKEN_DATA = {
    "refresh_token": REFRESH_TOKEN,
    "token_uri": "https://oauth2.googleapis.com/token",
    "client_id": CLIENT_ID,
    "client_secret": CLIENT_SECRET,
    "scopes": ["https://www.googleapis.com/auth/youtube.upload"],
}


def load_history():
    if not os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "w") as f:
            pass
        return set()

    with open(HISTORY_FILE, "r") as f:
        return set(line.strip() for line in f if line.strip())


def save_to_history(video_id):
    with open(HISTORY_FILE, "a") as f:
        f.write(f"{video_id}\n")


def get_next_unuploaded_video(channel_url, uploaded_ids):
    print(f"TikTok profile scan ho rahi hai: {channel_url}...")

    cmd_dump = [
        "yt-dlp",
        "--impersonate", "chrome",
        "--flat-playlist",
        "--playlist-end", "20",
        "-J",
        channel_url,
    ]

    res = subprocess.run(cmd_dump, capture_output=True, text=True)

    entries = []
    if res.returncode == 0 and res.stdout:
        try:
            data = json.loads(res.stdout)
            entries = data.get("entries", [])
        except Exception as e:
            print(f"yt-dlp parse notice: {e}")

    # Fallback: Agar dump fail ho to web scraper use karna
    if not entries:
        print("Primary dump fail hua, Web scraping fallback use ho raha hai...")
        import requests
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }
        try:
            r = requests.get(channel_url, headers=headers, timeout=25)
            video_ids = re.findall(r'video\/(\d{15,22})', r.text)
            unique_ids = list(dict.fromkeys(video_ids))
            base_url = channel_url.rstrip("/")
            for vid in unique_ids[:20]:
                entries.append({
                    "id": vid,
                    "url": f"{base_url}/video/{vid}",
                    "title": f"Educational Short #{vid[-4:]}",
                })
        except Exception as e:
            print(f"Fallback scraping error: {e}")

    for item in entries:
        v_id = str(item.get("id", ""))
        if not v_id:
            continue

        if v_id in uploaded_ids:
            print(f"[Already Uploaded] Video {v_id} skip ki ja rahi hai...")
            continue

        print(f"[Fresh Video Found] ID: {v_id}")
        base_url = channel_url.rstrip("/")
        return {
            "id": v_id,
            "url": item.get("url") or f"{base_url}/video/{v_id}",
            "title": (item.get("title") or "").strip() or f"Educational Short #{v_id[-4:]}",
        }

    return None


def download_tiktok_video(video_url, output_path):
    if os.path.exists(output_path):
        os.remove(output_path)

    dl_cmd = [
        "yt-dlp",
        "--impersonate", "chrome",
        "-f", "best[ext=mp4]/best",
        "-o", output_path,
        video_url,
    ]
    print(f"Video Download ho rahi hai: {video_url}...")
    try:
        subprocess.run(dl_cmd, check=True)
        if os.path.exists(output_path):
            file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
            print(f"Download successful ({file_size_mb:.2f} MB): {output_path}")
            return True
    except subprocess.CalledProcessError as e:
        print(f"Download error: {e}")
    return False


def get_youtube_service():
    creds = Credentials.from_authorized_user_info(TOKEN_DATA)
    if creds.expired or not creds.valid:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def get_same_day_schedule_time(minute_offset=0):
    pkt_tz = datetime.timezone(datetime.timedelta(hours=5))
    now_pkt = datetime.datetime.now(pkt_tz)

    target_pkt_time = datetime.datetime.combine(
        now_pkt.date(),
        datetime.time(21, 30 + minute_offset),
        tzinfo=pkt_tz,
    )

    if target_pkt_time <= now_pkt:
        target_pkt_time += datetime.timedelta(days=1)

    return target_pkt_time.astimezone(datetime.timezone.utc).isoformat()


def upload_and_schedule(
    youtube, file_path, title, category_name, video_id, minute_offset
):
    schedule_iso = get_same_day_schedule_time(minute_offset)

    clean_title = re.sub(r'[\r\n]+', ' ', title).strip()[:60]
    video_title = f"{clean_title} #{category_name} #Shorts"

    description = (
        f"Daily {category_name} tips & tutorial.\n\n"
        f"Source ID: {video_id}\n\n"
        f"#Shorts #{category_name}"
    )

    body = {
        "snippet": {
            "title": video_title,
            "description": description,
            "tags": [category_name, "Tutorial", "Shorts", "Tips"],
            "categoryId": "27",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": schedule_iso,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        file_path, chunksize=-1, resumable=True, mimetype="video/mp4"
    )

    print(f"Uploading '{video_title}' (Schedule: {schedule_iso})...")
    request = youtube.videos().insert(
        part="snippet,status", body=body, media_body=media
    )
    response = request.execute()
    print(f"Video uploaded successfully! Link: https://youtube.com/shorts/{response.get('id')}")
    return response.get("id")


def main():
    uploaded_ids = load_history()
    youtube = get_youtube_service()

    for idx, (category, url) in enumerate(CHANNELS.items()):
        print("\n" + "=" * 50)
        print(f"Scanning channel for: {category}")
        print("=" * 50)

        video_info = get_next_unuploaded_video(url, uploaded_ids)

        if not video_info:
            print(f"No fresh videos found in {category}. All videos have been uploaded.")
            continue

        temp_filename = f"temp_{category}.mp4"

        success = download_tiktok_video(video_info["url"], temp_filename)
        if success:
            try:
                upload_and_schedule(
                    youtube=youtube,
                    file_path=temp_filename,
                    title=video_info["title"],
                    category_name=category,
                    video_id=video_info["id"],
                    minute_offset=idx,
                )
                uploaded_ids.add(video_info["id"])
                save_to_history(video_info["id"])
                print(f"History updated: {video_info['id']} saved to {HISTORY_FILE}")
            except Exception as e:
                print(f"Upload failed: {e}")
            finally:
                if os.path.exists(temp_filename):
                    os.remove(temp_filename)
        time.sleep(3)


if __name__ == "__main__":
    main()
