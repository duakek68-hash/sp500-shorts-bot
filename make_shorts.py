import os
import json
import textwrap
import requests
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (
    AudioFileClip,
    ImageClip,
    CompositeVideoClip,
    ColorClip,
)
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# 1. Make.com에서 전달받은 데이터 파싱
payload = json.loads(os.environ.get("CLIENT_PAYLOAD", "{}"))
image_url = payload.get("image_url")
audio_url = payload.get("audio_url")
script_data = payload.get("script_data", {})

youtube_title = script_data.get("youtube_title", "S&P 500 Daily Market Recap 📈 #Shorts")
youtube_desc = script_data.get("youtube_description", "Daily US Stock Market Update #SP500 #Shorts")
full_script = script_data.get("full_script", "")

# 2. 이미지 및 오디오 다운로드
with open("map.png", "wb") as f:
    f.write(requests.get(image_url).content)

with open("voice.mp3", "wb") as f:
    f.write(requests.get(audio_url).content)

# 3. 자막 이미지 생성 함수
def create_text_image(text, width=960, font_size=48, color="white", bg_color=(0, 0, 0, 180)):
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
    wrapped_text = textwrap.fill(text, width=32)
    lines = wrapped_text.split("\n")
    
    line_height = font_size + 14
    img_height = len(lines) * line_height + 40
    img = Image.new("RGBA", (width, img_height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    draw.rounded_rectangle([10, 0, width - 10, img_height], radius=20, fill=bg_color)
    
    y_text = 20
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        draw.text(((width - text_w) / 2, y_text), line, font=font, fill=color)
        y_text += line_height
        
    return np.array(img)

# 4. 9:16 (1080x1920) 숏폼 영상 조립
audio = AudioFileClip("voice.mp3")
duration = audio.duration

bg_clip = ColorClip(size=(1080, 1920), color=(15, 23, 42)).set_duration(duration)

header_img = create_text_image("S&P 500 MARKET RECAP 📊", width=980, font_size=54, color="#38BDF8", bg_color=(30, 41, 59, 230))
header_clip = ImageClip(header_img).set_position(("center", 180)).set_duration(duration)

map_clip = (
    ImageClip("map.png")
    .resize(width=1040)
    .resize(lambda t: 1 + 0.08 * (t / duration))
    .set_position(("center", 520))
    .set_duration(duration)
)

sentences = [s.strip() for s in full_script.replace("!", ".").replace("?", ".").split(".") if s.strip()]
total_chars = sum(len(s) for s in sentences) if sentences else 1

subtitle_clips = []
current_time = 0.0
for sentence in sentences:
    seg_duration = (len(sentence) / total_chars) * duration
    sub_img = create_text_image(sentence + ".", width=980, font_size=46)
    sub_clip = (
        ImageClip(sub_img)
        .set_position(("center", 1320))
        .set_start(current_time)
        .set_duration(seg_duration)
    )
    subtitle_clips.append(sub_clip)
    current_time += seg_duration

final_video = CompositeVideoClip([bg_clip, header_clip, map_clip] + subtitle_clips).set_audio(audio)
final_video.write_videofile("shorts.mp4", fps=24, codec="libx264", audio_codec="aac")

# 5. 유튜브 자동 업로드
creds = Credentials(
    token=None,
    refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
    token_uri="https://googleapis.com",
    client_id=os.environ["YOUTUBE_CLIENT_ID"],
    client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
)
youtube = build("youtube", "v3", credentials=creds)

request_body = {
    "snippet": {
        "title": youtube_title[:95],
        "description": youtube_desc,
        "tags": ["SP500", "StockMarket", "Finviz", "Finance", "Shorts"],
        "categoryId": "25",
    },
    "status": {
        "privacyStatus": "public",
        "selfDeclaredMadeForKids": False,
    },
}

media = MediaFileUpload("shorts.mp4", chunksize=-1, resumable=True)
response = youtube.videos().insert(part="snippet,status", body=request_body, media_body=media).execute()
print("Uploaded Video ID:", response.get("id"))
