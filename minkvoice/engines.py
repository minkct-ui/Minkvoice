"""Các bộ máy đọc (TTS engine).

- edge   : Giọng neural của Microsoft Edge (miễn phí, chất lượng cao, cần Internet)
- google : Google Translate TTS qua gTTS (dự phòng, cần Internet)
- espeak : eSpeak NG (offline, giọng máy) nếu máy có cài espeak-ng
- piper  : giọng offline Piper (tải về một lần trong Cài đặt, xem offline.py)
- demo   : âm báo giả lập, chỉ bật khi MINKVOICE_FAKE=1 (để thử app không cần mạng)
"""

from __future__ import annotations

import asyncio
import io
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from .script import Voice


class TTSError(RuntimeError):
    pass


class TTSFatal(TTSError):
    """Lỗi không nên thử lại (thiếu/sai API key, hết hạn mức)."""


@dataclass
class SynthResult:
    audio: bytes
    words: list[tuple[int, int, str]] = field(default_factory=list)  # (start_ms, end_ms, word)
    needs_post: bool = False  # True: cần chỉnh tốc độ/cao độ bằng ffmpeg sau khi tổng hợp


EDGE_VOICES = [
    {"id": "vi-VN-HoaiMyNeural", "name": "Hoài My — Nữ miền Nam (khuyên dùng)", "gender": "Nữ"},
    {"id": "vi-VN-NamMinhNeural", "name": "Nam Minh — Nam miền Nam (khuyên dùng)", "gender": "Nam"},
    {"id": "en-US-AvaMultilingualNeural", "name": "Ava đa ngôn ngữ — Nữ (thử nghiệm)", "gender": "Nữ"},
    {"id": "en-US-EmmaMultilingualNeural", "name": "Emma đa ngôn ngữ — Nữ (thử nghiệm)", "gender": "Nữ"},
    {"id": "en-US-AndrewMultilingualNeural", "name": "Andrew đa ngôn ngữ — Nam (thử nghiệm)", "gender": "Nam"},
    {"id": "en-US-BrianMultilingualNeural", "name": "Brian đa ngôn ngữ — Nam (thử nghiệm)", "gender": "Nam"},
]

GOOGLE_VOICES = [
    {"id": "vi", "name": "Google — Nữ miền Bắc", "gender": "Nữ"},
    {"id": "vi-slow", "name": "Google — Nữ miền Bắc (đọc chậm)", "gender": "Nữ"},
]

ESPEAK_VOICES = [
    {"id": "vi", "name": "eSpeak — miền Bắc (offline)", "gender": "Máy"},
    {"id": "vi-vn-x-central", "name": "eSpeak — miền Trung (offline)", "gender": "Máy"},
    {"id": "vi-vn-x-south", "name": "eSpeak — miền Nam (offline)", "gender": "Máy"},
]

DEMO_VOICES = [
    {"id": "beep-low", "name": "Demo — âm trầm", "gender": "Demo"},
    {"id": "beep-high", "name": "Demo — âm cao", "gender": "Demo"},
]


def _espeak_bin() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


def available_engines() -> list[dict]:
    engines = [
        {"id": "edge", "name": "Microsoft Edge Neural (miễn phí, hay nhất)", "voices": EDGE_VOICES,
         "supports_pitch": True, "word_timing": True},
        {"id": "google", "name": "Google (dự phòng)", "voices": GOOGLE_VOICES,
         "supports_pitch": True, "word_timing": False},
    ]
    if _espeak_bin():
        engines.append({"id": "espeak", "name": "eSpeak NG (offline)", "voices": ESPEAK_VOICES,
                        "supports_pitch": True, "word_timing": False})
    if os.environ.get("MINKVOICE_FAKE") == "1":
        engines.append({"id": "demo", "name": "Demo (không cần mạng)", "voices": DEMO_VOICES,
                        "supports_pitch": False, "word_timing": True})
    return engines


def _proxy() -> str | None:
    return os.environ.get("MINKVOICE_PROXY") or os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or None


def net_hint(exc: BaseException) -> str:
    """Giải thích lỗi mạng bằng lời dễ hiểu (người dùng không chuyên kỹ thuật)."""
    msg = f"{type(exc).__name__}: {exc}"
    low = msg.lower()
    if "certificate" in low or "ssl" in low:
        why = ("Kết nối bảo mật bị chặn — thường do phần mềm diệt virus / tường lửa đang quét HTTPS. "
               "Thử tắt tạm tính năng quét web (HTTPS scanning) hoặc thêm MinkVoice vào danh sách tin cậy.")
    elif "403" in low or "forbidden" in low:
        why = ("Máy chủ từ chối yêu cầu — thường do đồng hồ máy tính lệch giờ. "
               "Vào Cài đặt Windows → Thời gian → bật 'Đặt giờ tự động', rồi thử lại.")
    elif "429" in low or "too many" in low:
        why = "Máy chủ đang giới hạn vì gửi quá nhiều yêu cầu. Chờ vài phút rồi thử lại."
    elif any(w in low for w in ("timeout", "timed out", "cannot connect", "getaddrinfo", "name resolution",
                                "connection", "network", "unreachable", "proxy")):
        why = "Không kết nối được Internet (hoặc mạng đang chặn máy chủ giọng đọc). Kiểm tra mạng rồi thử lại."
    else:
        why = "Lỗi không rõ khi gọi máy chủ giọng đọc."
    return f"{why} (Chi tiết: {msg[:300]})"


async def _edge(text: str, voice: Voice) -> SynthResult:
    try:
        import edge_tts
    except ImportError as exc:  # pragma: no cover
        raise TTSError("Chưa cài edge-tts. Chạy: pip install -r requirements.txt") from exc

    communicate = edge_tts.Communicate(
        text,
        voice.voice,
        rate=f"{int(voice.rate):+d}%",
        pitch=f"{int(voice.pitch):+d}Hz",
        volume=f"{int(voice.volume):+d}%",
        boundary="WordBoundary",
        proxy=_proxy(),
    )
    audio = bytearray()
    words: list[tuple[int, int, str]] = []
    try:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 10_000
                end = (chunk["offset"] + chunk["duration"]) / 10_000
                words.append((int(start), int(end), chunk["text"]))
    except Exception as exc:
        raise TTSError("Giọng Microsoft (Hoài My / Nam Minh) lỗi: " + net_hint(exc)) from exc
    if not audio:
        raise TTSError("Máy chủ Edge không trả về âm thanh. Thử lại hoặc đổi giọng.")
    return SynthResult(bytes(audio), words, needs_post=False)


def _google_sync(text: str, voice: Voice) -> SynthResult:
    try:
        from gtts import gTTS
    except ImportError as exc:  # pragma: no cover
        raise TTSError("Chưa cài gTTS. Chạy: pip install -r requirements.txt") from exc
    buf = io.BytesIO()
    try:
        gTTS(text, lang="vi", slow=voice.voice == "vi-slow").write_to_fp(buf)
    except Exception as exc:
        raise TTSError("Giọng Google lỗi: " + net_hint(exc)) from exc
    return SynthResult(buf.getvalue(), [], needs_post=True)


def _espeak_sync(text: str, voice: Voice) -> SynthResult:
    exe = _espeak_bin()
    if not exe:
        raise TTSError("Máy chưa cài espeak-ng.")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "o.wav")
        speed = max(80, min(450, int(160 * (1 + voice.rate / 100))))
        pitch = max(0, min(99, 50 + int(voice.pitch)))
        subprocess.run([exe, "-v", voice.voice, "-s", str(speed), "-p", str(pitch), "-w", out, text],
                       check=True, capture_output=True, creationflags=0x08000000 if os.name == "nt" else 0)
        with open(out, "rb") as f:
            return SynthResult(f.read(), [], needs_post=False)


def _demo_sync(text: str, voice: Voice) -> SynthResult:
    """Âm báo thay cho giọng nói: mỗi từ ~ 280ms. Có mốc thời gian từng từ để thử phụ đề."""
    words = text.split()
    per_word = int(280 / (1 + voice.rate / 100))
    total_ms = max(300, len(words) * per_word + 200)
    freq = 330 if voice.voice == "beep-low" else 660
    from .audio import run_ffmpeg

    wav = run_ffmpeg(["-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=24000:duration={total_ms / 1000:.3f}",
                      "-af", "volume=0.25", "-f", "wav", "pipe:1"])
    timings = []
    t = 100
    for w in words:
        timings.append((t, t + per_word - 40, w))
        t += per_word
    return SynthResult(wav, timings, needs_post=False)


def _piper_sync(text: str, voice: Voice) -> SynthResult:
    from . import offline

    if voice.voice not in offline.MODELS:
        # id số ("8", "31"…) là bộ 24 giọng "vivos" của bản 1.4–1.5: đã bỏ vì đọc sai dấu thanh
        raise TTSFatal("Giọng offline này đã bị bỏ vì đọc sai dấu (huyền, hỏi, ngã, nặng). "
                       "Hãy chọn giọng khác, ví dụ \"Nữ miền Bắc offline\" hoặc \"Google — Nữ miền Bắc\".")
    # tốc độ / cao độ chỉnh bằng ffmpeg sau (như các engine cloud)
    return SynthResult(offline.synth_wav(text, 0, voice.voice), [], needs_post=True)


CLOUD_ENGINES = {"gcloud": ("google", "Google Cloud"), "fpt": ("fpt", "FPT.AI"), "eleven": ("elevenlabs", "ElevenLabs")}


def _cloud_sync(text: str, voice: Voice) -> SynthResult:
    from . import cloud, config

    service, label = CLOUD_ENGINES[voice.engine]
    key = config.get_key(service)
    if not key:
        raise TTSFatal(f"Chưa nhập API key {label}. Mở tab Giao diện → API key giọng đọc để thêm.")
    if not voice.voice:
        raise TTSFatal(f"Hãy chọn một giọng {label} cụ thể trong thư viện giọng.")
    try:
        if voice.engine == "gcloud":
            data = cloud.google_synth(text, voice.voice, key)
        elif voice.engine == "fpt":
            data = cloud.fpt_synth(text, voice.voice, key)
        else:
            data = cloud.eleven_synth(text, voice.voice, key)
    except cloud.CloudError as exc:
        msg = str(exc)
        fatal = any(c in msg for c in ("(401)", "(403)", "(402)", "API key"))
        raise (TTSFatal if fatal else TTSError)(msg) from exc
    # tốc độ / cao độ / âm lượng chỉnh tại máy bằng ffmpeg -> mọi dịch vụ đều chỉnh được như nhau
    return SynthResult(data, [], needs_post=True)


async def synthesize(text: str, voice: Voice, attempts: int = 3) -> SynthResult:
    """Tổng hợp giọng, tự thử lại khi mạng chập chờn (1.5s, 4s)."""
    delay = 1.5
    for i in range(attempts):
        try:
            return await _synthesize_once(text, voice)
        except TTSFatal:
            raise
        except TTSError:
            if i == attempts - 1 or voice.engine not in ("edge", "google", *CLOUD_ENGINES):
                raise
            await asyncio.sleep(delay)
            delay *= 2.5
    raise TTSError("Không tạo được giọng nói")  # pragma: no cover


async def _synthesize_once(text: str, voice: Voice) -> SynthResult:
    if voice.engine == "edge":
        return await _edge(text, voice)
    if voice.engine == "google":
        return await asyncio.to_thread(_google_sync, text, voice)
    if voice.engine == "espeak":
        return await asyncio.to_thread(_espeak_sync, text, voice)
    if voice.engine == "piper":
        return await asyncio.to_thread(_piper_sync, text, voice)
    if voice.engine == "demo":
        return await asyncio.to_thread(_demo_sync, text, voice)
    if voice.engine in CLOUD_ENGINES:
        return await asyncio.to_thread(_cloud_sync, text, voice)
    raise TTSError(f"Không biết engine '{voice.engine}'")
