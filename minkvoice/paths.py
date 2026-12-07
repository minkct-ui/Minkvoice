"""Đường dẫn dùng chung: thư mục chương trình, dữ liệu, ffmpeg đi kèm."""

from __future__ import annotations

import os
import sys

FROZEN = getattr(sys, "frozen", False)  # chạy từ MinkVoice.exe (PyInstaller)
IS_WINDOWS = os.name == "nt"

if FROZEN:
    APP_DIR = os.path.dirname(sys.executable)
    RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)
else:
    APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RES_DIR = APP_DIR

STATIC_DIR = os.path.join(RES_DIR, "minkvoice", "static")


def _default_data_dir() -> str:
    if os.environ.get("MINKVOICE_DATA"):
        return os.environ["MINKVOICE_DATA"]
    if FROZEN:
        # bản portable: có file "portable.txt" cạnh exe -> lưu ngay cạnh exe
        if os.path.exists(os.path.join(APP_DIR, "portable.txt")):
            return os.path.join(APP_DIR, "data")
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MinkVoice")
    return os.path.join(os.getcwd(), "data")


DATA_DIR = os.path.abspath(_default_data_dir())
JOBS_DIR = os.path.join(DATA_DIR, "jobs")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
VIDEOS_DIR = os.path.join(DATA_DIR, "videos")
LOG_FILE = os.path.join(DATA_DIR, "minkvoice.log")

for _d in (JOBS_DIR, CACHE_DIR, VIDEOS_DIR):
    os.makedirs(_d, exist_ok=True)


def bundled_tool(name: str) -> str | None:
    """ffmpeg/ffprobe đi kèm bản Windows (thư mục ffmpeg/ cạnh exe)."""
    exe = name + (".exe" if IS_WINDOWS else "")
    for base in (APP_DIR, RES_DIR):
        for sub in ("ffmpeg", os.path.join("ffmpeg", "bin"), ""):
            p = os.path.join(base, sub, exe)
            if os.path.isfile(p):
                return p
    return None


def open_in_explorer(path: str) -> None:
    """Mở thư mục trong File Explorer / Finder."""
    import subprocess

    if IS_WINDOWS:
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])
