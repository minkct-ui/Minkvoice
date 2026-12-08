"""Các dịch vụ giọng đọc cần API key: Google Cloud TTS, FPT.AI, ElevenLabs.

Chỉ dùng thư viện chuẩn (urllib) -> không thêm dung lượng cho bản Windows.
Tôn trọng proxy hệ thống (HTTPS_PROXY) như các engine khác.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("minkvoice.cloud")

TIMEOUT = 45


class CloudError(RuntimeError):
    pass


def _opener() -> urllib.request.OpenerDirector:
    proxy = os.environ.get("MINKVOICE_PROXY")
    if proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()  # tự đọc HTTPS_PROXY / cấu hình proxy Windows


def _friendly(service: str, code: int, body: str) -> str:
    detail = body.strip().replace("\n", " ")[:300]
    if code in (401, 403):
        return f"{service}: API key không đúng hoặc chưa bật dịch vụ ({code}). Kiểm tra lại trong Cài đặt → API key. {detail}"
    if code == 429:
        return f"{service}: gửi quá nhanh hoặc đã hết hạn mức miễn phí (429). Thử lại sau ít phút. {detail}"
    if code == 402:
        return f"{service}: tài khoản đã hết ký tự/credit (402). {detail}"
    return f"{service}: lỗi {code}. {detail}"


def http(method: str, url: str, *, service: str, headers: dict | None = None, data: bytes | None = None,
         timeout: float = TIMEOUT) -> tuple[int, bytes, dict]:
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    req.add_header("User-Agent", "MinkVoice")
    try:
        with _opener().open(req, timeout=timeout) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace") if exc.fp else ""
        raise CloudError(_friendly(service, exc.code, body)) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CloudError(f"{service}: không kết nối được ({exc}). Kiểm tra Internet.") from exc


def _json(raw: bytes, service: str) -> dict:
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise CloudError(f"{service}: phản hồi không hợp lệ") from exc


# ---------------------------------------------------------------------------
# Google Cloud Text-to-Speech
# ---------------------------------------------------------------------------
GOOGLE_API = "https://texttospeech.googleapis.com/v1"


def google_voices(key: str) -> list[dict]:
    _code, raw, _h = http("GET", f"{GOOGLE_API}/voices?languageCode=vi-VN&key={key}", service="Google Cloud")
    voices = []
    for v in _json(raw, "Google Cloud").get("voices", []):
        if "vi-VN" not in v.get("languageCodes", []):
            continue
        voices.append({"id": v["name"], "gender": (v.get("ssmlGender") or "").upper()})
    return voices


def google_synth(text: str, voice_name: str, key: str) -> bytes:
    """Trả về MP3. Tốc độ/cao độ được chỉnh sau (giống mọi engine cloud khác)."""
    body = {
        "input": {"text": text},
        "voice": {"languageCode": "vi-VN", "name": voice_name},
        "audioConfig": {"audioEncoding": "MP3", "sampleRateHertz": 24000},
    }
    url = f"{GOOGLE_API}/text:synthesize?key={key}"
    try:
        _c, raw, _h = http("POST", url, service="Google Cloud", headers={"Content-Type": "application/json"},
                           data=json.dumps(body).encode("utf-8"))
    except CloudError as exc:
        if "400" not in str(exc):
            raise
        # một số loại giọng mới chưa hỗ trợ MP3/sampleRate -> thử LINEAR16 (WAV)
        body["audioConfig"] = {"audioEncoding": "LINEAR16"}
        _c, raw, _h = http("POST", url, service="Google Cloud", headers={"Content-Type": "application/json"},
                           data=json.dumps(body).encode("utf-8"))
    content = _json(raw, "Google Cloud").get("audioContent")
    if not content:
        raise CloudError("Google Cloud: không trả về âm thanh")
    return base64.b64decode(content)


# ---------------------------------------------------------------------------
# FPT.AI (TTS v5): trả về đường dẫn file, file sẵn sàng sau vài giây
# ---------------------------------------------------------------------------
FPT_API = "https://api.fpt.ai/hmi/tts/v5"


def fpt_synth(text: str, voice: str, key: str, *, poll_timeout: float = 90, sleep=time.sleep) -> bytes:
    if len(text.strip()) < 3:
        text = text.strip() + " ."  # FPT yêu cầu tối thiểu 3 ký tự
    headers = {"api-key": key, "api_key": key, "voice": voice, "speed": "0",
               "Content-Type": "text/plain; charset=utf-8"}
    _c, raw, _h = http("POST", FPT_API, service="FPT.AI", headers=headers, data=text.encode("utf-8"))
    res = _json(raw, "FPT.AI")
    if res.get("error") not in (0, "0", None):
        raise CloudError("FPT.AI: " + str(res.get("message") or res))
    url = res.get("async")
    if not url:
        raise CloudError("FPT.AI: không nhận được đường dẫn âm thanh")
    deadline = time.monotonic() + poll_timeout
    delay = 0.8
    while True:
        try:
            _c, audio, hdr = http("GET", url, service="FPT.AI", timeout=30)
            ctype = str(hdr.get("Content-Type", hdr.get("content-type", "")))
            if len(audio) > 512 and "html" not in ctype and "json" not in ctype:
                return audio
        except CloudError as exc:  # file chưa sẵn sàng (404/403) -> chờ thêm
            if time.monotonic() > deadline:
                raise CloudError("FPT.AI: chờ file âm thanh quá lâu. " + str(exc)) from exc
        if time.monotonic() > deadline:
            raise CloudError("FPT.AI: chờ file âm thanh quá lâu")
        sleep(delay)
        delay = min(3.0, delay * 1.4)


# ---------------------------------------------------------------------------
# ElevenLabs
# ---------------------------------------------------------------------------
ELEVEN_API = "https://api.elevenlabs.io/v1"
ELEVEN_MODELS = ("eleven_v3", "eleven_flash_v2_5")  # cả hai đều hỗ trợ tiếng Việt


def eleven_voices(key: str) -> list[dict]:
    _c, raw, _h = http("GET", f"{ELEVEN_API}/voices", service="ElevenLabs", headers={"xi-api-key": key})
    out = []
    for v in _json(raw, "ElevenLabs").get("voices", []):
        labels = v.get("labels") or {}
        out.append({
            "id": v.get("voice_id"),
            "name": v.get("name") or v.get("voice_id"),
            "gender": str(labels.get("gender", "")).lower(),
            "age": str(labels.get("age", "")).lower().replace(" ", "_"),
            "desc": ", ".join(str(labels[k]) for k in ("description", "accent", "use_case") if labels.get(k)),
            "category": v.get("category", ""),
        })
    return [v for v in out if v["id"]]


def eleven_synth(text: str, voice_id: str, key: str) -> bytes:
    last: Exception | None = None
    for model in ELEVEN_MODELS:
        body = {"text": text, "model_id": model, "language_code": "vi"}
        try:
            _c, raw, _h = http(
                "POST", f"{ELEVEN_API}/text-to-speech/{voice_id}?output_format=mp3_44100_128",
                service="ElevenLabs", headers={"xi-api-key": key, "Content-Type": "application/json",
                                               "Accept": "audio/mpeg"},
                data=json.dumps(body).encode("utf-8"))
            if raw:
                return raw
        except CloudError as exc:
            last = exc
            if not any(c in str(exc) for c in ("400", "404", "422")):
                raise  # lỗi key/hạn mức: thử model khác cũng vô ích
            log.info("ElevenLabs model %s lỗi, thử model khác: %s", model, exc)
    raise last or CloudError("ElevenLabs: không tạo được giọng")
