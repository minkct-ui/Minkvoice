"""Xử lý âm thanh bằng ffmpeg: giải mã, ghép, chèn khoảng lặng, xuất file."""

from __future__ import annotations

import json
import shutil
import subprocess

SAMPLE_RATE = 24000
BYTES_PER_SAMPLE = 2  # s16le mono


class FFmpegError(RuntimeError):
    pass


def ffmpeg_bin() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise FFmpegError(
            "Không tìm thấy ffmpeg. Cài ffmpeg rồi chạy lại "
            "(Windows: winget install ffmpeg, macOS: brew install ffmpeg, Ubuntu: sudo apt install ffmpeg)."
        )
    return exe


def run_ffmpeg(args: list[str], input_bytes: bytes | None = None, cwd: str | None = None) -> bytes:
    cmd = [ffmpeg_bin(), "-hide_banner", "-v", "error", "-y", *args]
    proc = subprocess.run(cmd, input=input_bytes, capture_output=True, cwd=cwd)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise FFmpegError("ffmpeg lỗi: " + " | ".join(msg[-5:]))
    return proc.stdout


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


def decode_to_pcm(data: bytes, filters: list[str] | None = None) -> bytes:
    args = ["-i", "pipe:0"]
    if filters:
        args += ["-af", ",".join(filters)]
    args += ["-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "pipe:1"]
    pcm = run_ffmpeg(args, input_bytes=data)
    if len(pcm) % 2:
        pcm = pcm[:-1]
    return pcm


def silence(ms: int) -> bytes:
    return b"\x00\x00" * int(SAMPLE_RATE * ms / 1000)


def pcm_ms(pcm: bytes) -> int:
    return int(len(pcm) / BYTES_PER_SAMPLE / SAMPLE_RATE * 1000)


def export(pcm: bytes, out_path: str, fmt: str = "mp3", loudnorm: bool = False) -> None:
    args = ["-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-i", "pipe:0"]
    if loudnorm:
        args += ["-af", "loudnorm=I=-16:TP=-1.5:LRA=11"]
    if fmt == "wav":
        args += ["-ar", "48000", "-acodec", "pcm_s16le", out_path]
    elif fmt == "m4a":
        args += ["-ar", "48000", "-c:a", "aac", "-b:a", "192k", out_path]
    else:
        args += ["-ar", "48000", "-c:a", "libmp3lame", "-b:a", "192k", out_path]
    run_ffmpeg(args, input_bytes=pcm)


def probe(path: str) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        raise FFmpegError("Không tìm thấy ffprobe (đi kèm ffmpeg).")
    proc = subprocess.run(
        [exe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise FFmpegError("Không đọc được file media: " + proc.stderr.decode("utf-8", "replace")[-300:])
    info = json.loads(proc.stdout or b"{}")
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    return {
        "duration": float(info.get("format", {}).get("duration") or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "has_video": video is not None,
        "width": int(video.get("width", 0)) if video else 0,
        "height": int(video.get("height", 0)) if video else 0,
    }
