"""Chạy MinkVoice ở chế độ chụp ảnh minh hoạ: môi trường không có mạng thì giọng Edge/Google được thay bằng âm demo.

Dùng:  MINKVOICE_DATA=/tmp/mv-shot python tools/screenshot_server.py   (mặc định cổng 8790)
rồi chụp bằng Playwright (Chromium, viewport 1360x900, deviceScaleFactor 2) vào http://127.0.0.1:8790/.
Giọng offline Piper (nếu đã cài) và giọng demo vẫn chạy thật.
"""
import dataclasses
import os
import sys

os.environ["MINKVOICE_FAKE"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from minkvoice import engines  # noqa: E402

_orig = engines._synthesize_once


async def fake(text, voice):
    if voice.engine in ("edge", "google"):
        voice = dataclasses.replace(
            voice, engine="demo", voice="beep-high" if "HoaiMy" in voice.voice or "female" in voice.voice else "beep-low")
    return await _orig(text, voice)


engines._synthesize_once = fake
from minkvoice import server  # noqa: E402

sys.argv = ["x", "--no-browser", "--port", os.environ.get("PORT", "8790")]
server.main()
