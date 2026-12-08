"""Giọng đọc offline bằng Piper: tải một lần (~50 MB), sau đó đọc không cần Internet.

- Chương trình `piper` (bản dựng sẵn của dự án rhasspy/piper) + mô hình tiếng Việt `vi-vivos-x-low` (65 người đọc).
- Không đóng gói sẵn vào bản cài: người dùng bấm "Tải giọng offline" trong Cài đặt, file nằm ở <dữ liệu>/models/piper.
- Chất lượng ở mức "đủ dùng" (mô hình nhỏ 16 kHz): hợp khi mất mạng hoặc cần nhiều giọng khác nhau,
  không thay được Hoài My / Nam Minh / giọng cao cấp.
"""

from __future__ import annotations

import logging
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
import threading
import zipfile

from .audio import Cancelled
from .engines import TTSError, TTSFatal
from .paths import DATA_DIR

log = logging.getLogger("minkvoice.offline")

_REL = "https://github.com/rhasspy/piper/releases/download"
MODEL_URL = f"{_REL}/v0.0.2/voice-vi-vivos-x-low.tar.gz"
MODEL_NAME = "vi-vivos-x-low.onnx"
# (hệ điều hành, kiến trúc) -> (đường dẫn tải, tên chương trình). Chỉ liệt kê bản đã kiểm tra tải được.
PIPER_BUILDS = {
    ("windows", "amd64"): (f"{_REL}/2023.11.14-2/piper_windows_amd64.zip", "piper.exe"),
    ("linux", "x86_64"): (f"{_REL}/2023.11.14-2/piper_linux_x86_64.tar.gz", "piper"),
}
MIN_MODEL_BYTES = 10_000_000
MIN_PIPER_BYTES = 5_000_000

# Người đọc trong mô hình VIVOS (speaker_id) đã chọn lọc: nhiễu nền thấp nhất, giới tính suy ra từ cao độ
# trung bình của giọng (nam 134–190 Hz, nữ 239–320 Hz; không có người đọc nào nằm giữa hai nhóm).
#   (speaker_id, giới tính, cao độ Hz)
SPEAKERS = [
    (8, "nam", 134), (41, "nam", 134), (43, "nam", 138), (7, "nam", 151), (36, "nam", 154), (53, "nam", 162),
    (5, "nam", 163), (34, "nam", 167), (52, "nam", 174), (6, "nam", 182), (35, "nam", 184), (42, "nam", 190),
    (31, "nu", 239), (11, "nu", 258), (40, "nu", 262), (21, "nu", 262), (1, "nu", 267), (20, "nu", 267),
    (12, "nu", 267), (3, "nu", 276), (4, "nu", 281), (0, "nu", 291), (19, "nu", 308), (10, "nu", 320),
]

_busy = threading.BoundedSemaphore(2)  # tối đa 2 tiến trình Piper cùng lúc (mỗi cái đã dùng nhiều nhân CPU)
_install_lock = threading.Lock()


class OfflineError(TTSError):
    pass


def _platform_key() -> tuple[str, str]:
    system = platform.system().lower()
    machine = platform.machine().lower()
    if machine in ("amd64", "x86_64", "x64"):
        machine = "amd64" if system == "windows" else "x86_64"
    return system, machine


def build() -> tuple[str, str] | None:
    return PIPER_BUILDS.get(_platform_key())


def base_dir() -> str:
    return os.environ.get("MINKVOICE_PIPER_DIR") or os.path.join(DATA_DIR, "models", "piper")


def piper_exe() -> str | None:
    b = build()
    exe_name = b[1] if b else ("piper.exe" if os.name == "nt" else "piper")
    path = os.path.join(base_dir(), "piper", exe_name)
    return path if os.path.isfile(path) else None


def model_path() -> str | None:
    path = os.path.join(base_dir(), MODEL_NAME)
    return path if os.path.isfile(path) and os.path.isfile(path + ".json") else None


def installed() -> bool:
    return bool(piper_exe() and model_path())


def _dir_mb(path: str) -> float:
    total = 0
    for root, _d, files in os.walk(path):
        for n in files:
            try:
                total += os.path.getsize(os.path.join(root, n))
            except OSError:
                pass
    return round(total / 1e6, 1)


def status() -> dict:
    b = build()
    ok = installed()
    return {"supported": bool(b), "installed": ok, "size_mb": _dir_mb(base_dir()) if ok else 0,
            "download_mb": 50, "voices": len(SPEAKERS),
            "message": "" if b else "Giọng offline chưa hỗ trợ hệ điều hành này (cần Windows 64-bit hoặc Linux x86_64)."}


# ---------------------------------------------------------------------------
# Tải và giải nén
# ---------------------------------------------------------------------------
def _download(url: str, dest: str, lo: float, hi: float, progress, cancel: threading.Event, min_bytes: int) -> None:
    import urllib.error
    import urllib.request

    from .cloud import _opener

    req = urllib.request.Request(url, headers={"User-Agent": "MinkVoice"})
    try:
        with _opener().open(req, timeout=30) as resp, open(dest, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            while True:
                if cancel.is_set():
                    raise Cancelled()
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                frac = got / total if total else 0.5
                progress(lo + (hi - lo) * min(1.0, frac), f"Đang tải… {got / 1e6:.0f}/{(total or got) / 1e6:.0f} MB")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise OfflineError(f"Không tải được giọng offline ({exc}). Kiểm tra Internet rồi thử lại.") from exc
    if os.path.getsize(dest) < min_bytes:
        raise OfflineError("File tải về bị thiếu hoặc hỏng, hãy thử lại.")


def _inside(root: str, path: str) -> bool:
    root = os.path.realpath(root)
    path = os.path.realpath(path)
    return path == root or path.startswith(root + os.sep)


def _extract(archive: str, dest: str) -> None:
    """Giải nén an toàn: không cho file thoát ra ngoài thư mục đích (zip-slip, symlink lạ)."""
    os.makedirs(dest, exist_ok=True)
    try:
        if archive.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():
                    if not _inside(dest, os.path.join(dest, name)):
                        raise OfflineError("File tải về không an toàn (đường dẫn lạ).")
                z.extractall(dest)
        else:
            with tarfile.open(archive) as t:
                members = t.getmembers()
                for m in members:
                    target = os.path.join(dest, m.name)
                    if not _inside(dest, target):
                        raise OfflineError("File tải về không an toàn (đường dẫn lạ).")
                    if m.issym() or m.islnk():
                        link = os.path.join(os.path.dirname(target), m.linkname)
                        if not _inside(dest, link):
                            raise OfflineError("File tải về không an toàn (liên kết lạ).")
                    elif not (m.isfile() or m.isdir()):
                        raise OfflineError("File tải về chứa loại file lạ.")
                t.extractall(dest, members=members)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError) as exc:
        raise OfflineError("File tải về bị hỏng, hãy thử lại.") from exc


def install(progress=lambda f, m: None, cancel: threading.Event | None = None) -> dict:
    """Tải chương trình Piper + mô hình, giải nén, đọc thử một câu. Chạy trong luồng nền."""
    cancel = cancel or threading.Event()
    b = build()
    if not b:
        raise OfflineError(status()["message"])
    if not _install_lock.acquire(blocking=False):
        raise OfflineError("Đang tải giọng offline rồi, hãy chờ xong.")
    root = base_dir()
    work = root + ".partial"
    try:
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        piper_url, exe_name = b
        progress(0.01, "Đang tải mô hình giọng tiếng Việt…")
        model_tgz = os.path.join(work, "model.tgz")
        _download(MODEL_URL, model_tgz, 0.01, 0.5, progress, cancel, MIN_MODEL_BYTES)
        piper_arc = os.path.join(work, "piper-arc" + (".zip" if piper_url.endswith(".zip") else ".tgz"))
        progress(0.5, "Đang tải chương trình Piper…")
        _download(piper_url, piper_arc, 0.5, 0.9, progress, cancel, MIN_PIPER_BYTES)
        progress(0.9, "Đang giải nén…")
        stage = os.path.join(work, "stage")
        _extract(model_tgz, stage)
        _extract(piper_arc, stage)
        for name in (MODEL_NAME, MODEL_NAME + ".json"):
            if not os.path.isfile(os.path.join(stage, name)):
                raise OfflineError(f"Thiếu file {name} trong gói mô hình.")
        exe = os.path.join(stage, "piper", exe_name)
        if not os.path.isfile(exe):
            raise OfflineError("Thiếu chương trình piper trong gói tải về.")
        if os.name != "nt":
            os.chmod(exe, 0o755)
        # thử đọc một câu ngay trong thư mục tạm; hỏng thì không cài
        progress(0.95, "Đang thử giọng…")
        _run_piper(exe, os.path.join(stage, MODEL_NAME), "Xin chào.", SPEAKERS[0][0])
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(os.path.dirname(root), exist_ok=True)
        os.replace(stage, root)
        progress(1.0, "Xong")
        return status()
    finally:
        shutil.rmtree(work, ignore_errors=True)
        _install_lock.release()


def uninstall() -> dict:
    shutil.rmtree(base_dir(), ignore_errors=True)
    return status()


# ---------------------------------------------------------------------------
# Đọc
# ---------------------------------------------------------------------------
def _run_piper(exe: str, model: str, text: str, speaker: int) -> bytes:
    text = " ".join(text.split())  # Piper coi mỗi dòng là một câu riêng -> gộp thành một dòng
    if not text:
        raise OfflineError("Không có chữ để đọc.")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "o.wav")
        flags = (0x08000000 | 0x00004000) if os.name == "nt" else 0  # không hiện cửa sổ đen, ưu tiên thấp
        with _busy:
            try:
                proc = subprocess.run(
                    [exe, "-m", model, "-s", str(int(speaker)), "-f", out, "-q"],
                    input=text.encode("utf-8"), capture_output=True, cwd=os.path.dirname(exe),
                    timeout=60 + len(text) // 4, creationflags=flags)
            except subprocess.TimeoutExpired as exc:
                raise OfflineError("Giọng offline chạy quá lâu, đã dừng.") from exc
            except OSError as exc:
                raise OfflineError(f"Không chạy được Piper: {exc}") from exc
        if proc.returncode != 0 or not os.path.isfile(out) or os.path.getsize(out) < 100:
            tail = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["không rõ"]
            raise OfflineError(f"Piper lỗi: {tail[0][:200]}")
        with open(out, "rb") as f:
            return f.read()


def synth_wav(text: str, speaker: int) -> bytes:
    exe, model = piper_exe(), model_path()
    if not exe or not model:
        raise TTSFatal("Chưa tải giọng offline. Mở tab Cài đặt → Giọng offline → Tải về.")
    return _run_piper(exe, model, text, speaker)
