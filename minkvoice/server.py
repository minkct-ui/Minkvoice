"""Máy chủ web MinkVoice (FastAPI)."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import pipeline
from .audio import FFmpegError
from .engines import TTSError, available_engines
from .normalize import normalize as normalize_text, apply_custom_dict
from .script import PAUSE_RE, Voice
from .video import SubStyle, merge_into_video, video_from_image

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
VIDEOS_DIR = os.path.join(pipeline.DATA_DIR, "videos")

app = FastAPI(title="MinkVoice — Giọng nói tiếng Việt")


class VoiceIn(BaseModel):
    engine: str = "edge"
    voice: str = "vi-VN-HoaiMyNeural"
    rate: int = Field(0, ge=-50, le=100)
    pitch: int = Field(0, ge=-50, le=50)
    volume: int = Field(0, ge=-50, le=50)


class SpeakerIn(VoiceIn):
    name: str


class DictEntry(BaseModel):
    model_config = {"populate_by_name": True}
    src: str = Field("", alias="from")
    to: str = ""


class TTSIn(BaseModel):
    text: str = Field(..., max_length=100_000)
    title: str = ""
    voice: VoiceIn = VoiceIn()
    dialogue: bool = False
    speakers: list[SpeakerIn] = []
    normalize: bool = True
    custom_dict: list[DictEntry] = []
    paragraph_pause_ms: int = Field(350, ge=0, le=5000)
    fmt: str = "mp3"
    loudnorm: bool = True
    split_files: bool = False
    sub_max_chars: int = Field(80, ge=20, le=200)
    show_speaker: bool = False
    preview: bool = False


class NormalizeIn(BaseModel):
    text: str = Field(..., max_length=100_000)
    custom_dict: list[DictEntry] = []
    normalize: bool = True


def _dict(entries: list[DictEntry]) -> list[dict]:
    return [{"from": e.src, "to": e.to} for e in entries]


def _error(exc: Exception) -> JSONResponse:
    status = 400 if isinstance(exc, (ValueError, TTSError, FFmpegError)) else 500
    return JSONResponse({"error": str(exc)}, status_code=status)


@app.get("/api/voices")
def voices():
    return {"engines": available_engines()}


@app.post("/api/normalize")
def preview_normalize(body: NormalizeIn):
    d = _dict(body.custom_dict)
    fn = (lambda t: normalize_text(t, d)) if body.normalize else (lambda t: apply_custom_dict(t, d))
    lines = []
    for line in body.text.split("\n"):
        parts, pos = [], 0
        for m in PAUSE_RE.finditer(line):  # giữ nguyên thẻ [ngắt ...]
            parts += [fn(line[pos:m.start()]), m.group(0)]
            pos = m.end()
        parts.append(fn(line[pos:]))
        lines.append(" ".join(p for p in parts if p))
    return {"text": "\n".join(lines)}


@app.post("/api/tts")
async def tts(body: TTSIn):
    req = pipeline.TTSRequest(
        text=body.text,
        title=body.title,
        voice=Voice(**body.voice.model_dump()),
        speakers=[s.model_dump() for s in body.speakers] if body.dialogue else [],
        normalize=body.normalize,
        custom_dict=_dict(body.custom_dict),
        paragraph_pause_ms=body.paragraph_pause_ms,
        fmt=body.fmt,
        loudnorm=body.loudnorm,
        split_files=body.split_files,
        sub_max_chars=body.sub_max_chars,
        show_speaker=body.show_speaker,
        preview=body.preview,
    )
    try:
        meta = await pipeline.generate(req)
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    return meta


@app.get("/api/jobs")
def jobs():
    return {"jobs": pipeline.list_jobs()}


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    meta = pipeline.get_job(job_id)
    if not meta:
        raise HTTPException(404, "Không tìm thấy")
    return meta


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    if not pipeline.get_job(job_id):
        raise HTTPException(404, "Không tìm thấy")
    shutil.rmtree(pipeline.job_dir(job_id), ignore_errors=True)
    return {"ok": True}


def _safe_file(path: str) -> str:
    full = os.path.abspath(path)
    if not full.startswith(pipeline.DATA_DIR + os.sep) or not os.path.isfile(full):
        raise HTTPException(404, "Không tìm thấy file")
    return full


@app.get("/files/jobs/{job_id}/{name:path}")
def job_file(job_id: str, name: str, download: int = 0):
    full = _safe_file(os.path.join(pipeline.job_dir(job_id), name))
    return FileResponse(full, filename=os.path.basename(full) if download else None)


@app.get("/files/videos/{vid}/{name}")
def video_file(vid: str, name: str, download: int = 0):
    if not re.fullmatch(r"[\w\-]+", vid):
        raise HTTPException(404)
    full = _safe_file(os.path.join(VIDEOS_DIR, vid, name))
    return FileResponse(full, filename=name if download else None)


def _ext(filename: str | None, default: str) -> str:
    ext = os.path.splitext(filename or "")[1].lower()
    return ext if re.fullmatch(r"\.[a-z0-9]{1,5}", ext) else default


async def _save_upload(upload: UploadFile, path: str) -> None:
    with open(path, "wb") as f:
        while chunk := await upload.read(1024 * 1024):
            f.write(chunk)


def _prepare_work(job_id: str) -> tuple[str, str, dict]:
    meta = pipeline.get_job(job_id)
    if not meta:
        raise ValueError("Chưa chọn giọng nói (hoặc bản ghi đã bị xoá).")
    vid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    work = os.path.join(VIDEOS_DIR, vid)
    os.makedirs(work, exist_ok=True)
    src = os.path.join(pipeline.job_dir(job_id), meta["files"]["audio"])
    voice_name = "voice" + os.path.splitext(src)[1]
    shutil.copyfile(src, os.path.join(work, voice_name))
    return vid, work, {**meta, "voice_name": voice_name}


def _style(mode: str, size: int, color: str, box: bool, position: str, line_chars: int) -> SubStyle:
    return SubStyle(mode=mode, size_px=size, color=color, box=box, position=position, line_chars=line_chars)


@app.post("/api/video/merge")
async def video_merge(
    job_id: str = Form(...),
    video: UploadFile = File(...),
    music: UploadFile | None = File(None),
    voice_volume: float = Form(1.0),
    original_volume: float = Form(0.3),
    duck: bool = Form(True),
    music_volume: float = Form(0.15),
    voice_delay: float = Form(0.0),
    fit: str = Form("extend"),
    sub_mode: str = Form("burn"),
    sub_size: int = Form(0),
    sub_color: str = Form("#FFFFFF"),
    sub_box: bool = Form(False),
    sub_position: str = Form("bottom"),
    sub_line_chars: int = Form(0),
):
    try:
        vid, work, meta = _prepare_work(job_id)
        video_name = "input" + _ext(video.filename, ".mp4")
        await _save_upload(video, os.path.join(work, video_name))
        music_name = None
        if music is not None and music.filename:
            music_name = "music" + _ext(music.filename, ".mp3")
            await _save_upload(music, os.path.join(work, music_name))
        result = await asyncio.to_thread(
            merge_into_video, work, video_name, meta["voice_name"], meta.get("cues", []), "video-long-tieng.mp4",
            voice_volume=voice_volume, original_volume=original_volume, duck=duck,
            music_name=music_name, music_volume=music_volume, voice_delay=voice_delay, fit=fit,
            style=_style(sub_mode, sub_size, sub_color, sub_box, sub_position, sub_line_chars),
        )
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    return {"url": f"/files/videos/{vid}/{result['file']}", "duration": result["duration"]}


@app.post("/api/video/from-image")
async def video_image(
    job_id: str = Form(...),
    image: UploadFile | None = File(None),
    music: UploadFile | None = File(None),
    aspect: str = Form("9:16"),
    bg_color: str = Form("#111827"),
    zoom: bool = Form(True),
    music_volume: float = Form(0.12),
    sub_mode: str = Form("burn"),
    sub_size: int = Form(0),
    sub_color: str = Form("#FFFFFF"),
    sub_box: bool = Form(True),
    sub_position: str = Form("middle"),
    sub_line_chars: int = Form(0),
):
    try:
        vid, work, meta = _prepare_work(job_id)
        image_name = None
        if image is not None and image.filename:
            image_name = "image" + _ext(image.filename, ".jpg")
            await _save_upload(image, os.path.join(work, image_name))
        music_name = None
        if music is not None and music.filename:
            music_name = "music" + _ext(music.filename, ".mp3")
            await _save_upload(music, os.path.join(work, music_name))
        result = await asyncio.to_thread(
            video_from_image, work, meta["voice_name"], meta.get("cues", []), "video-tu-anh.mp4",
            image_name=image_name, aspect=aspect, bg_color=bg_color, zoom=zoom,
            music_name=music_name, music_volume=music_volume,
            style=_style(sub_mode, sub_size, sub_color, sub_box, sub_position, sub_line_chars),
        )
    except Exception as exc:  # noqa: BLE001
        return _error(exc)
    return {"url": f"/files/videos/{vid}/{result['file']}", "duration": result["duration"]}


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def main() -> None:
    import argparse
    import webbrowser

    import uvicorn

    parser = argparse.ArgumentParser(description="MinkVoice — tạo giọng nói tiếng Việt")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    url = f"http://{args.host}:{args.port}"
    print(f"\n  MinkVoice đang chạy: {url}\n  (Nhấn Ctrl+C để tắt)\n")
    if not args.no_browser:
        import threading

        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
