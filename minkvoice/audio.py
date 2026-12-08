"""Xử lý âm thanh/video bằng ffmpeg.

Tối ưu cho máy yếu:
- ffmpeg chạy ở mức ưu tiên thấp (máy vẫn mượt khi đang xuất video), không bật cửa sổ đen trên Windows.
- Tự dùng bộ mã hoá video của card đồ hoạ (NVIDIA / Intel / AMD) nếu có, nhẹ CPU hơn nhiều.
- Có tiến độ (%) và huỷ giữa chừng.
"""

from __future__ import annotations

import functools
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from typing import Callable

from .paths import IS_WINDOWS, bundled_tool

log = logging.getLogger("minkvoice")

SAMPLE_RATE = 24000
BYTES_PER_SAMPLE = 2  # s16le mono


class FFmpegError(RuntimeError):
    pass


class Cancelled(Exception):
    """Người dùng bấm Huỷ."""


def _tool(name: str) -> str:
    exe = bundled_tool(name) or shutil.which(name)
    if not exe:
        raise FFmpegError(
            f"Không tìm thấy {name}. Bản cài đặt Windows đã có sẵn ffmpeg; nếu chạy từ mã nguồn hãy cài ffmpeg "
            "(Windows: winget install ffmpeg)."
        )
    return exe


def ffmpeg_bin() -> str:
    return _tool("ffmpeg")


def _popen_kwargs(low_priority: bool) -> dict:
    kw: dict = {}
    if IS_WINDOWS:
        flags = 0x08000000  # CREATE_NO_WINDOW
        if low_priority:
            flags |= 0x00004000  # BELOW_NORMAL_PRIORITY_CLASS
        kw["creationflags"] = flags
    elif low_priority:
        kw["preexec_fn"] = lambda: os.nice(10)
    return kw


def run_ffmpeg(
    args: list[str],
    input_bytes: bytes | None = None,
    cwd: str | None = None,
    *,
    low_priority: bool = False,
    total_s: float | None = None,
    progress: Callable[[float], None] | None = None,
    cancel: threading.Event | None = None,
) -> bytes:
    """Chạy ffmpeg. Nếu có total_s + progress thì báo tiến độ 0..1; cancel để dừng giữa chừng."""
    base = [ffmpeg_bin(), "-hide_banner", "-nostdin", "-v", "error", "-y"]
    if progress is None and cancel is None:
        proc = subprocess.run(base + args, input=input_bytes, capture_output=True, cwd=cwd,
                              **_popen_kwargs(low_priority))
        if proc.returncode != 0:
            raise FFmpegError(_err(proc.stderr))
        return proc.stdout

    # Chế độ có tiến độ: đọc "-progress pipe:1"
    with tempfile.TemporaryFile() as errf:
        proc = subprocess.Popen(base + ["-progress", "pipe:1", "-nostats"] + args, cwd=cwd,
                                stdout=subprocess.PIPE, stderr=errf, stdin=subprocess.DEVNULL,
                                **_popen_kwargs(low_priority))
        done = threading.Event()
        if cancel is not None:
            def watch():
                while not done.wait(0.25):
                    if cancel.is_set():
                        if proc.poll() is None:
                            proc.kill()
                        return
            threading.Thread(target=watch, daemon=True).start()
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if progress and total_s and line.startswith("out_time_us="):
                try:
                    progress(min(1.0, int(line.split("=", 1)[1]) / 1e6 / total_s))
                except ValueError:
                    pass
        proc.wait()
        done.set()
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if proc.returncode != 0:
            errf.seek(0)
            raise FFmpegError(_err(errf.read()))
    return b""


def _err(stderr: bytes) -> str:
    msg = stderr.decode("utf-8", "replace").strip().splitlines()
    return "ffmpeg lỗi: " + (" | ".join(msg[-4:]) or "không rõ")


# ---------------------------------------------------------------------------
# Bộ mã hoá video: ưu tiên card đồ hoạ
# ---------------------------------------------------------------------------
ENCODERS: dict[str, list[str]] = {
    "h264_nvenc": ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "23", "-pix_fmt", "yuv420p"],
    "h264_qsv": ["-c:v", "h264_qsv", "-global_quality", "23", "-pix_fmt", "nv12"],
    "h264_amf": ["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "22", "-qp_p", "24",
                 "-pix_fmt", "yuv420p"],
    "libx264": ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"],
}


@functools.lru_cache(maxsize=1)
def video_encoder() -> str:
    if os.environ.get("MINKVOICE_HWENC", "1") == "0":
        return "libx264"
    try:
        listing = run_ffmpeg(["-encoders"]).decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return "libx264"
    for name in ("h264_nvenc", "h264_qsv", "h264_amf"):
        if name not in listing:
            continue
        try:
            run_ffmpeg(["-f", "lavfi", "-i", "color=c=black:s=320x240:d=0.2", *ENCODERS[name], "-f", "null", "-"])
            log.info("Dùng bộ mã hoá phần cứng %s", name)
            return name
        except FFmpegError:
            continue
    return "libx264"


def encoder_args(name: str | None = None, still: bool = False) -> list[str]:
    name = name or video_encoder()
    args = list(ENCODERS[name])
    if name == "libx264" and still:
        args += ["-tune", "stillimage"]
    return args


def run_video(args_before_codec: list[str], args_after_codec: list[str], cwd: str, **kw) -> None:
    """Chạy lệnh xuất video; nếu mã hoá bằng card đồ hoạ lỗi thì tự chuyển sang CPU."""
    still = kw.pop("still", False)
    enc = video_encoder()
    try:
        run_ffmpeg(args_before_codec + encoder_args(enc, still) + args_after_codec, cwd=cwd, low_priority=True, **kw)
    except FFmpegError:
        if enc == "libx264":
            raise
        log.warning("Bộ mã hoá %s lỗi, chuyển sang libx264", enc)
        video_encoder.cache_clear()
        os.environ["MINKVOICE_HWENC"] = "0"
        run_ffmpeg(args_before_codec + encoder_args("libx264", still) + args_after_codec, cwd=cwd,
                   low_priority=True, **kw)


# ---------------------------------------------------------------------------
# Âm thanh
# ---------------------------------------------------------------------------
def tempo_filters(rate_pct: int, pitch_hz: int) -> list[str]:
    """Bộ lọc chỉnh tốc độ / cao độ cho engine không tự hỗ trợ (Google)."""
    filters: list[str] = []
    if pitch_hz:
        factor = max(0.5, min(2.0, (200 + pitch_hz) / 200))
        filters += [f"asetrate={int(SAMPLE_RATE * factor)}", f"aresample={SAMPLE_RATE}"]
        tempo_fix = 1 / factor
    else:
        tempo_fix = 1.0
    tempo = max(0.5, min(3.0, (1 + rate_pct / 100) * tempo_fix))
    while tempo > 2.0:
        filters.append("atempo=2.0")
        tempo /= 2.0
    if abs(tempo - 1.0) > 1e-3:
        filters.append(f"atempo={tempo:.4f}")
    return filters


def _shift(k: float) -> list[str]:
    """Dịch cao độ + khoang miệng (formant) theo hệ số k, giữ nguyên tốc độ nói.

    k > 1: giọng nhỏ/trẻ hơn (trẻ em), k < 1: giọng to/già/trầm hơn."""
    return [f"asetrate={round(SAMPLE_RATE * k)}", f"aresample={SAMPLE_RATE}", f"atempo={1 / k:.5f}"]


# Hiệu ứng giọng: id -> (tên hiển thị, bộ lọc ffmpeg). Đều giữ nguyên độ dài câu
# (để phụ đề vẫn khớp) và chạy cực nhẹ (chỉ vài ms CPU cho mỗi câu).
FX: dict[str, tuple[str, list[str]]] = {
    "": ("Không hiệu ứng", []),
    "tre_em": ("Giọng trẻ em", _shift(1.22) + ["equalizer=f=3200:t=q:w=1:g=2"]),
    "trong_treo": ("Trong trẻo, trẻ trung", _shift(1.06) + ["equalizer=f=5000:t=q:w=1.5:g=2"]),
    "tram_am": ("Trầm ấm", _shift(0.93) + ["equalizer=f=160:t=q:w=1:g=3"]),
    "rat_tram": ("Rất trầm, quyền lực", _shift(0.86) + ["equalizer=f=120:t=q:w=1:g=4"]),
    "gia": ("Người lớn tuổi (hơi run)", _shift(0.95) + [
        "vibrato=f=5.5:d=0.07", "tremolo=f=4.5:d=0.1", "highpass=f=120", "lowpass=f=6500"]),
    "phat_thanh": ("Phát thanh viên (rõ, chắc tiếng)", [
        "highpass=f=80", "acompressor=threshold=0.125:ratio=3:attack=10:release=150:makeup=1.6",
        "equalizer=f=3500:t=q:w=1:g=3"]),
    "radio": ("Radio cũ", [
        "highpass=f=400", "lowpass=f=3800", "acompressor=threshold=0.1:ratio=4:makeup=2",
        "asoftclip=type=tanh"]),
    "dien_thoai": ("Nói qua điện thoại", [
        "highpass=f=300", "lowpass=f=3400", "aresample=8000", f"aresample={SAMPLE_RATE}",
        "acompressor=threshold=0.1:ratio=3:makeup=1.8"]),
    "loa_phuong": ("Loa phường", [
        "highpass=f=500", "lowpass=f=4000", "equalizer=f=1800:t=q:w=1:g=8", "asoftclip=type=atan",
        "aecho=0.8:0.6:180|360:0.35|0.2"]),
    "hoi_truong": ("Hội trường, sân khấu", ["aecho=0.8:0.85:60|120|180:0.35|0.25|0.15"]),
    "hang_dong": ("Tiếng vọng hang động", ["aecho=0.8:0.9:500|1000:0.4|0.25"]),
    "thi_tham": ("Thì thầm", [
        "afftfilt=real='hypot(re,im)*cos((random(0)*2-1)*2*3.14)'"
        ":imag='hypot(re,im)*sin((random(1)*2-1)*2*3.14)':win_size=128:overlap=0.8",
        "highpass=f=200"]),
    "robot": ("Người máy (robot)", [
        "afftfilt=real='hypot(re,im)*cos(0)':imag='hypot(re,im)*sin(0)':win_size=512:overlap=0.75",
        "highpass=f=100"]),
    "soc_chuot": ("Hoạt hình, sóc chuột", _shift(1.5)),
    "quai_vat": ("Quái vật, phản diện", _shift(0.72) + ["aecho=0.8:0.7:40:0.3"]),
    "ma_quai": ("Kể chuyện ma", _shift(0.9) + ["aecho=0.8:0.88:90|200:0.4|0.3", "tremolo=f=3:d=0.2"]),
}


def fx_filters(fx: str | None) -> list[str]:
    return list(FX.get(fx or "", ("", []))[1])


def decode_to_pcm(data: bytes, filters: list[str] | None = None) -> bytes:
    args = ["-i", "pipe:0"]
    if filters:
        args += ["-af", ",".join(filters)]
    args += ["-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"]
    pcm = run_ffmpeg(args, input_bytes=data)
    if len(pcm) % 2:
        pcm = pcm[:-1]
    return pcm


def retime_pcm(pcm: bytes, factor: float) -> bytes:
    """Đọc nhanh/chậm lại (giữ cao độ) một đoạn PCM."""
    filters = []
    f = factor
    while f > 2.0:
        filters.append("atempo=2.0")
        f /= 2.0
    filters.append(f"atempo={f:.4f}")
    out = run_ffmpeg(["-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0", "-af", ",".join(filters),
                      "-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"],
                     input_bytes=pcm)
    return out[:-1] if len(out) % 2 else out


def silence(ms: int) -> bytes:
    return b"\x00\x00" * int(SAMPLE_RATE * ms / 1000)


def pcm_ms(pcm: bytes) -> int:
    return int(len(pcm) / BYTES_PER_SAMPLE / SAMPLE_RATE * 1000)


LOUDNESS_TARGET = -16.0  # LUFS, chuẩn phổ biến cho video mạng xã hội / podcast


def measure_loudness(wav_path: str) -> float | None:
    """Đo độ to tích hợp (LUFS) bằng ebur128 — chỉ đọc 1 lượt, rất nhanh (~850x thời gian thực)."""
    import re

    proc = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-i", wav_path,
                           "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                          capture_output=True, **_popen_kwargs(True))
    text = proc.stderr.decode("utf-8", "replace")
    m = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", text)
    if proc.returncode != 0 or not m:
        return None
    value = float(m[-1])
    return value if value > -70 else None  # gần như im lặng -> không chỉnh


def loudness_gain(wav_path: str) -> float:
    """Mức tăng/giảm (dB) để đưa file về LOUDNESS_TARGET."""
    lufs = measure_loudness(wav_path)
    if lufs is None:
        return 0.0
    return max(-20.0, min(24.0, LOUDNESS_TARGET - lufs))


def gain_filter(gain_db: float) -> str:
    """Chỉnh âm lượng tuyến tính + chặn đỉnh ở -1.5 dBFS.

    Nhanh hơn loudnorm động nhiều lần (loudnorm nâng mẫu lên 192 kHz) và giữ nguyên
    nhịp điệu tự nhiên của giọng đọc."""
    return f"volume={gain_db:.2f}dB,alimiter=limit=0.84:level=false:attack=5:release=50"


def export_file(wav_path: str, out_path: str, fmt: str = "mp3", loudnorm: bool = False,
                gain_db: float | None = None, *, total_s: float | None = None,
                progress: Callable[[float], None] | None = None,
                cancel: threading.Event | None = None) -> float | None:
    """Chuyển file WAV tạm thành định dạng cuối (đọc từ đĩa, không giữ cả bài trong RAM).

    loudnorm=True: đo độ to rồi chỉnh về -16 LUFS (trả về mức dB đã dùng để
    áp dụng y hệt cho các file con). gain_db: dùng mức có sẵn, khỏi đo lại."""
    if loudnorm and gain_db is None:
        gain_db = loudness_gain(wav_path)
    same = os.path.abspath(wav_path) == os.path.abspath(out_path)
    target = out_path + ".tmp." + fmt if same else out_path
    args = ["-i", wav_path]
    if gain_db is not None:
        args += ["-af", gain_filter(gain_db)]
    if fmt == "wav":
        args += ["-ar", "48000", "-acodec", "pcm_s16le"]
    elif fmt == "m4a":
        args += ["-ar", "48000", "-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-ar", "48000", "-c:a", "libmp3lame", "-b:a", "192k"]
    if same:
        args += ["-f", {"wav": "wav", "m4a": "ipod"}.get(fmt, "mp3")]
    run_ffmpeg(args + [target], low_priority=True, total_s=total_s, progress=progress, cancel=cancel)
    if same:
        os.replace(target, out_path)
    return gain_db


def export(pcm: bytes, out_path: str, fmt: str = "mp3", loudnorm: bool = False) -> None:
    import wave

    fd, tmp = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        with wave.open(tmp, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(pcm)
        export_file(tmp, out_path, fmt, loudnorm)
    finally:
        os.remove(tmp)


def _probe_with_ffmpeg(path: str) -> dict:
    """Đọc thông tin media chỉ bằng ffmpeg (khi không có ffprobe)."""
    import re

    proc = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-i", path], capture_output=True,
                          **_popen_kwargs(False))
    text = proc.stderr.decode("utf-8", "replace")
    if "Input #0" not in text:
        raise FFmpegError("Không đọc được file media: " + text.strip()[-300:])
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    duration = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0
    video = None
    for line in text.splitlines():
        if re.search(r"Stream #\S+.*: Video:", line) and "attached pic" not in line:
            video = re.search(r"[ ,](\d{2,5})x(\d{2,5})[ ,\[]", line)
            if video:
                break
    return {
        "duration": duration,
        "has_audio": re.search(r"Stream #\S+.*: Audio:", text) is not None,
        "has_video": video is not None,
        "width": int(video.group(1)) if video else 0,
        "height": int(video.group(2)) if video else 0,
    }


def probe(path: str) -> dict:
    exe = bundled_tool("ffprobe") or shutil.which("ffprobe")
    if not exe or os.environ.get("MINKVOICE_NO_FFPROBE") == "1":
        return _probe_with_ffmpeg(path)
    proc = subprocess.run(
        [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, **_popen_kwargs(False),
    )
    if proc.returncode != 0:
        raise FFmpegError("Không đọc được file media: " + proc.stderr.decode("utf-8", "replace")[-300:])
    info = json.loads(proc.stdout or b"{}")
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    duration = float(info.get("format", {}).get("duration") or 0)
    if not duration and video:
        duration = float(video.get("duration") or 0)
    return {
        "duration": duration,
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "has_video": video is not None,
        "width": int(video.get("width", 0)) if video else 0,
        "height": int(video.get("height", 0)) if video else 0,
    }
