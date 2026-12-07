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
FONTS_DIR = os.path.join(RES_DIR, "minkvoice", "fonts")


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


def create_desktop_shortcut() -> str:
    """Tạo lối tắt MinkVoice ngoài Desktop (chỉ bản exe trên Windows)."""
    import subprocess

    if not (FROZEN and IS_WINDOWS):
        raise RuntimeError("Chỉ dùng cho bản cài đặt trên Windows.")
    exe = sys.executable.replace("'", "''")
    folder = APP_DIR.replace("'", "''")
    ps = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'MinkVoice.lnk'));"
        f"$s.TargetPath='{exe}';$s.WorkingDirectory='{folder}';$s.IconLocation='{exe},0';"
        "$s.Description='MinkVoice - giọng nói tiếng Việt';$s.Save();Write-Output (Join-Path $d 'MinkVoice.lnk')"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                         capture_output=True, text=True, creationflags=0x08000000, timeout=30)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[-300:] or "PowerShell lỗi")
    return out.stdout.strip()
