"""MinkVoice — máy chủ web nội bộ + cửa sổ ứng dụng Windows."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import sys
import threading
import time
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, cloud, config, importer, offline, pipeline, tasks
from . import voices as voice_catalog
from .audio import FFmpegError, video_encoder
from .engines import TTSError, available_engines
from .normalize import apply_custom_dict, normalize as normalize_text
from .paths import DATA_DIR, FROZEN, IS_WINDOWS, LOG_FILE, STATIC_DIR, VIDEOS_DIR, create_desktop_shortcut, open_in_explorer
from .script import PAUSE_RE, Voice
from .subtitles import looks_like_subtitles
from .video import SubStyle, merge_into_video, video_from_image

log = logging.getLogger("minkvoice")
app = FastAPI(title="MinkVoice", docs_url=None, redoc_url=None)

_last_seen = {"t": 0.0}  # nhịp tim từ giao diện (để tự tắt khi đóng trình duyệt)


class VoiceIn(BaseModel):
    engine: str = "edge"
    voice: str = "vi-VN-HoaiMyNeural"
    rate: int = Field(0, ge=-50, le=100)
    pitch: int = Field(0, ge=-50, le=50)
    volume: int = Field(0, ge=-50, le=50)
    fx: str = Field("", max_length=30)


class SpeakerIn(VoiceIn):
    name: str


class DictEntry(BaseModel):
    model_config = {"populate_by_name": True}
    src: str = Field("", alias="from")
    to: str = ""


class TTSIn(BaseModel):
    text: str = Field(..., max_length=300_000)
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
    dub: str = Field("auto", pattern="^(auto|on|off)$")
    dub_max_speed: float = Field(1.35, ge=1.0, le=2.0)


class BatchItem(BaseModel):
    title: str = Field("", max_length=200)
    text: str = Field(..., max_length=300_000)


class BatchIn(TTSIn):
    text: str = ""
    items: list[BatchItem] = Field(..., min_length=1, max_length=200)


class NormalizeIn(BaseModel):
    text: str = Field(..., max_length=300_000)
    custom_dict: list[DictEntry] = []
    normalize: bool = True


class OpenIn(BaseModel):
    job_id: str = ""
    video_id: str = ""


def _dict(entries: list[DictEntry]) -> list[dict]:
    return [{"from": e.src, "to": e.to} for e in entries]


def _error(exc: Exception) -> JSONResponse:
    status = 400 if isinstance(exc, (ValueError, TTSError, FFmpegError)) else 500
    if status == 500:
        log.exception("Lỗi máy chủ")
    return JSONResponse({"error": str(exc)}, status_code=status)


def _local_only(request: Request) -> None:
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(403, "Chỉ dùng được trên máy này")


# ---------------------------------------------------------------------------
@app.get("/api/info")
def info():
    return {"app": "MinkVoice", "version": __version__, "data_dir": DATA_DIR,
            "can_shortcut": FROZEN and IS_WINDOWS}


@app.post("/api/shortcut")
def shortcut(request: Request):
    _local_only(request)
    try:
        return {"ok": True, "path": create_desktop_shortcut()}
    except Exception as exc:  # noqa: BLE001
        return _error(ValueError(f"Không tạo được lối tắt: {exc}"))


@app.get("/api/voices")
def voices():
    return {"engines": available_engines(), "voices": voice_catalog.catalog(), "fx": voice_catalog.fx_list(),
            "ages": voice_catalog.AGE, "regions": voice_catalog.REGION}


@app.get("/api/keys")
def get_keys():
    return {"services": config.masked_keys()}


class KeyIn(BaseModel):
    service: str
    key: str = Field("", max_length=400)


@app.post("/api/keys")
def set_key(body: KeyIn):
    if body.service not in config.KEY_SERVICES:
        return JSONResponse({"error": "Dịch vụ không hợp lệ"}, status_code=400)
    config.set_key(body.service, body.key)
    voice_catalog.clear_cache()
    if not body.key.strip():
        return {"ok": True, "message": "Đã xoá API key."}
    try:  # kiểm tra key ngay để báo cho người dùng
        if body.service == "google":
            n = len(cloud.google_voices(body.key.strip()))
            msg = f"Key hợp lệ — {n} giọng tiếng Việt."
        elif body.service == "elevenlabs":
            n = len(cloud.eleven_voices(body.key.strip()))
            msg = f"Key hợp lệ — {n} giọng trong tài khoản."
        else:
            cloud.fpt_synth("Xin chào.", "banmai", body.key.strip(), poll_timeout=40)
            msg = "Key hợp lệ — đã tạo thử giọng Ban Mai."
        return {"ok": True, "message": msg}
    except cloud.CloudError as exc:
        return {"ok": False, "message": f"Đã lưu, nhưng kiểm tra chưa được: {exc}"}


@app.get("/api/offline")
def offline_status():
    return offline.status()


class OfflineIn(BaseModel):
    model: str = Field("vais1000", pattern="^(vais1000)$")


@app.post("/api/offline/install")
async def offline_install(body: OfflineIn = OfflineIn()):
    if offline.model_installed(body.model):
        return JSONResponse({"error": "Giọng này đã được cài rồi."}, status_code=400)

    async def work(task: tasks.Task):
        def progress(frac: float, msg: str) -> None:
            task.progress, task.message = frac, msg
        return await asyncio.to_thread(offline.install, progress, task.cancel, body.model)

    return {"task_id": tasks.start("offline", work).id}


@app.delete("/api/offline")
def offline_remove(model: str | None = None):
    if model is not None and model not in offline.MODELS:
        return JSONResponse({"error": "Mô hình không hợp lệ."}, status_code=400)
    return offline.uninstall(model)


@app.post("/api/import")
async def import_file(file: UploadFile = File(...)):
    data = await file.read(importer.MAX_BYTES + 1)
    try:
        text = importer.extract_text(file.filename or "", data)
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return {"text": text, "name": file.filename, "subtitles": looks_like_subtitles(text)}


@app.post("/api/ping")
def ping():
    _last_seen["t"] = time.time()
    return {"ok": True}


@app.post("/api/normalize")
def preview_normalize(body: NormalizeIn):
    d = _dict(body.custom_dict)
    fn = (lambda t: normalize_text(t, d)) if body.normalize else (lambda t: apply_custom_dict(t, d))
    lines = []
    subs = looks_like_subtitles(body.text)
    for line in body.text.split("\n"):
        if subs and ("-->" in line or line.strip().isdigit() or line.strip() == "WEBVTT"):
            lines.append(line)  # giữ nguyên số thứ tự / mốc thời gian phụ đề
            continue
        parts, pos = [], 0
        for m in PAUSE_RE.finditer(line):  # giữ nguyên thẻ [ngắt ...]
            parts += [fn(line[pos:m.start()]), m.group(0)]
            pos = m.end()
        parts.append(fn(line[pos:]))
        lines.append(" ".join(p for p in parts if p))
    return {"text": "\n".join(lines)}


def _tts_request(body: TTSIn) -> pipeline.TTSRequest:
    return pipeline.TTSRequest(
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
        dub=body.dub,
        dub_max_speed=body.dub_max_speed,
    )


async def _cancellable(task: tasks.Task, coro):
    fut = asyncio.ensure_future(coro)
    while not fut.done():
        await asyncio.wait({fut}, timeout=0.3)
        if task.cancel.is_set() and not fut.done():
            fut.cancel()
    return fut.result()


@app.post("/api/tts")
async def tts(body: TTSIn):
    req = _tts_request(body)
    if body.preview:  # nghe thử: ngắn, trả kết quả ngay
        try:
            return await pipeline.generate(req)
        except Exception as exc:  # noqa: BLE001
            return _error(exc)

    async def work(task: tasks.Task):
        def progress(frac: float, msg: str) -> None:
            task.progress, task.message = frac, msg
        return await _cancellable(task, pipeline.generate(req, progress, task.cancel))

    return {"task_id": tasks.start("tts", work).id}


@app.post("/api/batch")
async def batch(body: BatchIn):
    if sum(len(it.text) for it in body.items) > 2_000_000:
        return JSONResponse({"error": "Tổng văn bản quá dài (tối đa 2 triệu ký tự mỗi lượt)."}, status_code=400)
    base = _tts_request(body)
    items = [(it.title, it.text) for it in body.items]

    async def work(task: tasks.Task):
        def progress(frac: float, msg: str) -> None:
            task.progress, task.message = frac, msg
        return await _cancellable(task, pipeline.generate_batch(base, items, progress, task.cancel))

    return {"task_id": tasks.start("batch", work).id}


@app.get("/api/tasks/{task_id}")
def task_status(task_id: str):
    t = tasks.get(task_id)
    if not t:
        raise HTTPException(404, "Không tìm thấy tác vụ")
    return t.public()


@app.post("/api/tasks/{task_id}/cancel")
def task_cancel(task_id: str):
    return {"ok": tasks.cancel(task_id)}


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


@app.post("/api/open-folder")
def open_folder(body: OpenIn, request: Request):
    _local_only(request)
    if body.job_id:
        path = pipeline.job_dir(body.job_id)
    elif body.video_id and re.fullmatch(r"[\w\-]+", body.video_id):
        path = os.path.join(VIDEOS_DIR, body.video_id)
    else:
        path = DATA_DIR
    if not os.path.isdir(path):
        raise HTTPException(404, "Thư mục không còn")
    try:
        open_in_explorer(path)
    except Exception as exc:  # noqa: BLE001
        return _error(ValueError(f"Không mở được thư mục: {exc}"))
    return {"ok": True, "path": path}


@app.post("/api/shutdown")
def shutdown(request: Request):
    _local_only(request)
    threading.Timer(0.3, lambda: os._exit(0)).start()
    return {"ok": True}


def _safe_file(path: str) -> str:
    full = os.path.abspath(path)
    if not full.startswith(DATA_DIR + os.sep) or not os.path.isfile(full):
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


# ---------------------------------------------------------------------------
# Video
# ---------------------------------------------------------------------------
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


def _cleanup(work: str, keep: str):
    """Xoá file đầu vào sau khi xuất xong (tiết kiệm ổ đĩa); xoá cả thư mục nếu thất bại."""
    def run() -> None:
        out = os.path.join(work, keep)
        if not os.path.exists(out):
            shutil.rmtree(work, ignore_errors=True)
            return
        for n in os.listdir(work):
            if n != keep:
                try:
                    os.remove(os.path.join(work, n))
                except OSError:
                    pass
    return run


def _style(mode: str, size: int, color: str, box: bool, position: str, line_chars: int) -> SubStyle:
    return SubStyle(mode=mode, size_px=size, color=color, box=box, position=position, line_chars=line_chars)


def _video_task(vid: str, work: str, out_name: str, fn, *args, **kwargs) -> dict:
    async def job(task: tasks.Task):
        task.message = "Đang xuất video…"

        def progress(frac: float) -> None:
            task.progress = 0.02 + 0.96 * frac
            task.message = f"Đang xuất video… {int(frac * 100)}%"

        result = await asyncio.to_thread(fn, *args, progress=progress, cancel=task.cancel, **kwargs)
        return {"url": f"/files/videos/{vid}/{result['file']}", "duration": result["duration"], "video_id": vid}

    return {"task_id": tasks.start("video", job, cleanup=_cleanup(work, out_name)).id}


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
    max_height: int = Form(0),
    sub_mode: str = Form("burn"),
    sub_size: int = Form(0),
    sub_color: str = Form("#FFFFFF"),
    sub_box: bool = Form(False),
    sub_position: str = Form("bottom"),
    sub_line_chars: int = Form(0),
):
    work = None
    try:
        vid, work, meta = _prepare_work(job_id)
        video_name = "input" + _ext(video.filename, ".mp4")
        await _save_upload(video, os.path.join(work, video_name))
        music_name = None
        if music is not None and music.filename:
            music_name = "music" + _ext(music.filename, ".mp3")
            await _save_upload(music, os.path.join(work, music_name))
        out = "video-long-tieng.mp4"
        return _video_task(
            vid, work, out, merge_into_video, work, video_name, meta["voice_name"], meta.get("cues", []), out,
            voice_volume=voice_volume, original_volume=original_volume, duck=duck,
            music_name=music_name, music_volume=music_volume, voice_delay=voice_delay, fit=fit,
            max_height=max_height,
            style=_style(sub_mode, sub_size, sub_color, sub_box, sub_position, sub_line_chars),
        )
    except Exception as exc:  # noqa: BLE001
        if work:
            shutil.rmtree(work, ignore_errors=True)
        return _error(exc)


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
    work = None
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
        out = "video-tu-anh.mp4"
        return _video_task(
            vid, work, out, video_from_image, work, meta["voice_name"], meta.get("cues", []), out,
            image_name=image_name, aspect=aspect, bg_color=bg_color, zoom=zoom,
            music_name=music_name, music_volume=music_volume,
            style=_style(sub_mode, sub_size, sub_color, sub_box, sub_position, sub_line_chars),
        )
    except Exception as exc:  # noqa: BLE001
        if work:
            shutil.rmtree(work, ignore_errors=True)
        return _error(exc)


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"), headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
async def _warmup() -> None:
    # Dò bộ mã hoá card đồ hoạ trong nền để lần xuất video đầu tiên không phải chờ
    asyncio.get_running_loop().run_in_executor(None, _safe_detect)


def _safe_detect() -> None:
    try:
        log.info("Bộ mã hoá video: %s", video_encoder())
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# Khởi động
# ---------------------------------------------------------------------------
def setup_logging() -> None:
    from logging.handlers import RotatingFileHandler

    # Bản exe không có cửa sổ console: sys.stdout/err là None -> chuyển vào file log
    if sys.stdout is None or sys.stderr is None:
        stream = open(LOG_FILE + ".console", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream
    # Cửa sổ dòng lệnh Windows mặc định cp1252/cp437 -> chuyển sang UTF-8 để in được tiếng Việt
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    handler = RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    root = logging.getLogger("minkvoice")
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def _port_free(host: str, port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def _is_minkvoice(url: str) -> bool:
    import json
    import urllib.request

    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url + "/api/info", timeout=1.5) as r:
            return json.load(r).get("app") == "MinkVoice"
    except Exception:  # noqa: BLE001
        return False


def _make_server(host: str, port: int):
    import uvicorn

    config = uvicorn.Config(app, host=host, port=port, log_level="warning", log_config=None,
                            access_log=False, timeout_keep_alive=5)
    return uvicorn.Server(config)


def _watchdog(server, idle_s: int = 90) -> None:
    """Chế độ trình duyệt: tự tắt khi đã đóng hết tab (không còn nhịp tim) và không còn việc đang chạy."""
    while not server.should_exit:
        time.sleep(10)
        seen = _last_seen["t"]
        if seen and time.time() - seen > idle_s and not tasks.any_running():
            log.info("Không còn cửa sổ nào mở, tự tắt.")
            server.should_exit = True


def _run_window(url: str, server) -> bool:
    """Mở cửa sổ ứng dụng riêng (Edge WebView2 có sẵn trên Windows 10/11). Trả False nếu không mở được."""
    try:
        import webview  # pywebview
    except ImportError:
        return False
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:  # noqa: BLE001
        pass
    try:
        webview.create_window("MinkVoice — Giọng nói tiếng Việt", url, width=1360, height=900,
                              min_size=(960, 640), text_select=True)
        webview.start(gui="edgechromium" if os.name == "nt" else None, private_mode=False,
                      storage_path=os.path.join(DATA_DIR, "webview"))
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Không mở được cửa sổ ứng dụng (%s), chuyển sang trình duyệt.", exc)
        return False


def main(argv: list[str] | None = None) -> None:
    import argparse

    from .certs import use_system_certs
    import webbrowser

    parser = argparse.ArgumentParser(description="MinkVoice — tạo giọng nói tiếng Việt")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--browser", action="store_true", help="mở bằng trình duyệt thay vì cửa sổ riêng")
    parser.add_argument("--no-browser", action="store_true", help="chỉ chạy máy chủ (không mở giao diện)")
    parser.add_argument("--selftest", action="store_true", help="tự kiểm tra rồi thoát")
    parser.add_argument("--online", action="store_true", help="(với --selftest) thử cả giọng đọc thật qua mạng")
    args = parser.parse_args(argv)

    setup_logging()
    use_system_certs()
    try:
        offline.remove_legacy()  # dọn bộ giọng offline cũ (đọc sai dấu) của bản 1.4–1.5
    except Exception:  # noqa: BLE001
        pass
    if args.selftest:
        from .selftest import run_selftest

        sys.exit(run_selftest(online=args.online))

    port = args.port
    url = f"http://127.0.0.1:{port}"
    if not _port_free(args.host, port):
        if _is_minkvoice(url):  # đã mở rồi -> chỉ hiện lại giao diện
            if not args.no_browser:
                webbrowser.open(url)
            return
        port = next(p for p in range(port + 1, port + 50) if _port_free(args.host, p))
        url = f"http://127.0.0.1:{port}"

    server = _make_server(args.host, port)
    log.info("MinkVoice %s chạy tại %s (dữ liệu: %s)", __version__, url, DATA_DIR)
    print(f"\n  MinkVoice đang chạy: {url}\n  Dữ liệu lưu tại: {DATA_DIR}\n  (Đóng cửa sổ hoặc nhấn Ctrl+C để tắt)\n")

    if args.no_browser:
        server.run()
        return

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):  # chờ máy chủ sẵn sàng (tối đa 10 giây)
        if server.started:
            break
        time.sleep(0.1)

    if not args.browser and _run_window(url, server):
        server.should_exit = True  # đóng cửa sổ = tắt hẳn ứng dụng, giải phóng tài nguyên
        thread.join(timeout=5)
        return

    webbrowser.open(url)
    threading.Thread(target=_watchdog, args=(server,), daemon=True).start()
    try:
        while thread.is_alive():
            thread.join(0.5)
    except KeyboardInterrupt:
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
