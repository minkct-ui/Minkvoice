"""Cấu hình người dùng lưu trên máy (API key các dịch vụ giọng đọc...).

Lưu ở <thư mục dữ liệu>/config.json — chỉ nằm trên máy người dùng, không gửi đi đâu
ngoài chính dịch vụ tương ứng khi tạo giọng.
"""

from __future__ import annotations

import json
import os
import threading

from .paths import DATA_DIR

CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
_lock = threading.Lock()

# Dịch vụ cần API key: id -> mô tả hiển thị
KEY_SERVICES = {
    "google": {
        "name": "Google Cloud Text-to-Speech",
        "hint": "Khoảng 40 giọng tiếng Việt (Chirp 3 HD, Neural2, WaveNet). Miễn phí 1 triệu ký tự/tháng cho WaveNet/Neural2.",
        "url": "https://console.cloud.google.com/apis/library/texttospeech.googleapis.com",
    },
    "fpt": {
        "name": "FPT.AI Text to Speech",
        "hint": "9 giọng Việt bản xứ 3 miền Bắc – Trung – Nam. Gói miễn phí 100.000 ký tự/tháng.",
        "url": "https://console.fpt.ai",
    },
    "elevenlabs": {
        "name": "ElevenLabs",
        "hint": "Kho giọng lớn (có giọng già, trẻ, trẻ em) và giọng nhân bản của riêng bạn. Gói miễn phí 10.000 ký tự/tháng.",
        "url": "https://elevenlabs.io/app/settings/api-keys",
    },
}


def load() -> dict:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict) -> None:
    with _lock:
        tmp = CONFIG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, CONFIG_FILE)


def get_key(service: str) -> str:
    env = os.environ.get(f"MINKVOICE_{service.upper()}_KEY")
    if env:
        return env.strip()
    return str(load().get("keys", {}).get(service, "")).strip()


def set_key(service: str, key: str) -> None:
    if service not in KEY_SERVICES:
        raise ValueError("Dịch vụ không hợp lệ")
    data = load()
    keys = data.setdefault("keys", {})
    if key.strip():
        keys[service] = key.strip()
    else:
        keys.pop(service, None)
    save(data)


def masked_keys() -> dict:
    out = {}
    for sid, info in KEY_SERVICES.items():
        k = get_key(sid)
        out[sid] = {**info, "set": bool(k), "masked": (k[:4] + "…" + k[-4:]) if len(k) > 10 else ("••••" if k else "")}
    return out
