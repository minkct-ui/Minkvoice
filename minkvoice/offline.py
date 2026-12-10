"""Giọng đọc offline bằng Piper: tải một lần (~85 MB), sau đó đọc không cần Internet.

- Chương trình `piper` (bản dựng sẵn của dự án rhasspy/piper) + mô hình `vi_VN-vais1000-medium` (1 giọng nữ miền Bắc).
- Không đóng gói sẵn vào bản cài: người dùng bấm "Tải về" trong Cài đặt → Giọng offline, file nằm ở <dữ liệu>/models/piper.
- Chất lượng "đủ dùng" khi mất mạng; không thay được giọng online / giọng cao cấp.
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
# (hệ điều hành, kiến trúc) -> (đường dẫn tải, tên chương trình). Chỉ liệt kê bản đã kiểm tra tải được.
PIPER_BUILDS = {
    ("windows", "amd64"): (f"{_REL}/2023.11.14-2/piper_windows_amd64.zip", "piper.exe"),
    ("linux", "x86_64"): (f"{_REL}/2023.11.14-2/piper_linux_x86_64.tar.gz", "piper"),
}
MIN_MODEL_BYTES = 10_000_000
MIN_PIPER_BYTES = 5_000_000

# Mô hình giọng: "vais1000" — 1 giọng nữ miền Bắc (bộ dữ liệu VAIS-1000), mô hình cỡ vừa, âm thanh 22 kHz.
# (Bản 1.4–1.5 có thêm bộ "vivos" 24 giọng: đã BỎ ở 1.6 vì mô hình đó thiếu thanh huyền/hỏi/ngã/nặng trong bảng âm
#  -> "mà, mả, mã, mạ" đều đọc thành "ma"; Whisper nghe lại sai 30–38% số chữ. Xem HANDOFF.md.)
_HF = "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium"
HD_FILE = "vi_VN-vais1000-medium.onnx"
MODELS = {
    "vais1000": {"file": HD_FILE, "mb": 63, "voices": 1, "label": "Giọng nữ miền Bắc offline (âm thanh 22 kHz)"},
}
HD_URLS = (f"{_HF}/{HD_FILE}", f"{_HF}/{HD_FILE}.json")
PIPER_MB = 22
LEGACY_FILES = ("vi-vivos-x-low.onnx", "vi-vivos-x-low.onnx.json", "MODEL_CARD")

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


def model_file(model: str = "vais1000") -> str | None:
    info = MODELS.get(model)
    if not info:
        return None
    path = os.path.join(base_dir(), info["file"])
    return path if os.path.isfile(path) and os.path.isfile(path + ".json") else None


def model_installed(model: str) -> bool:
    return bool(piper_exe() and model_file(model))


def installed() -> bool:
    """Đã có ít nhất một giọng offline dùng được."""
    return any(model_installed(m) for m in MODELS)


def remove_legacy() -> None:
    """Xoá bộ giọng "vivos" của bản cũ (đọc sai dấu, không còn dùng) nếu máy còn giữ."""
    root = base_dir()
    for name in LEGACY_FILES:
        try:
            os.remove(os.path.join(root, name))
        except OSError:
            pass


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
    extra = 0 if piper_exe() else PIPER_MB  # lần đầu phải tải thêm chương trình Piper
    models = {k: {"installed": model_installed(k), "mb": v["mb"], "download_mb": v["mb"] + extra, "voices": v["voices"],
                  "label": v["label"]} for k, v in MODELS.items()}
    return {"supported": bool(b), "installed": ok, "size_mb": _dir_mb(base_dir()) if os.path.isdir(base_dir()) else 0,
            "download_mb": PIPER_MB + sum(v["mb"] for v in MODELS.values()),
            "voices": sum(v["voices"] for v in MODELS.values()), "models": models,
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


def _patch_config(path: str) -> None:
    """Mô hình vais1000 (định dạng Piper 1.x) có vài ký hiệu phiên âm tiếng Anh gồm 2 ký tự (aɪ, aʊ…).
    Chương trình Piper bản dựng sẵn chỉ hiểu từng ký tự đơn → bỏ các mục này (tiếng Việt không dùng tới)."""
    import json

    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    ids = cfg.get("phoneme_id_map", {})
    for k in [k for k in ids if len(k) > 1]:
        del ids[k]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)


def install(progress=lambda f, m: None, cancel: threading.Event | None = None, model: str = "vais1000") -> dict:
    """Tải (chương trình Piper nếu chưa có) + mô hình giọng, đọc thử một câu rồi mới cài. Chạy trong luồng nền."""
    cancel = cancel or threading.Event()
    b = build()
    if not b:
        raise OfflineError(status()["message"])
    if model not in MODELS:
        raise OfflineError("Mô hình giọng không hợp lệ.")
    if not _install_lock.acquire(blocking=False):
        raise OfflineError("Đang tải giọng offline rồi, hãy chờ xong.")
    root = base_dir()
    work = root + ".partial"
    try:
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        piper_url, exe_name = b
        need_piper = piper_exe() is None
        # chia thanh tiến độ theo dung lượng phải tải
        sizes = [("piper", PIPER_MB if need_piper else 0), ("model", MODELS[model]["mb"])]
        total = sum(mb for _n, mb in sizes)
        span: dict[str, tuple[float, float]] = {}
        pos = 0.02
        for name, mb in sizes:
            span[name] = (pos, pos + 0.88 * mb / total)
            pos = span[name][1]
        stage = os.path.join(work, "stage")
        os.makedirs(stage)

        if need_piper:
            progress(span["piper"][0], "Đang tải chương trình Piper…")
            arc = os.path.join(work, "piper-arc" + (".zip" if piper_url.endswith(".zip") else ".tgz"))
            _download(piper_url, arc, *span["piper"], progress, cancel, MIN_PIPER_BYTES)
            _extract(arc, stage)
            exe = os.path.join(stage, "piper", exe_name)
            if not os.path.isfile(exe):
                raise OfflineError("Thiếu chương trình piper trong gói tải về.")
            if os.name != "nt":
                os.chmod(exe, 0o755)
        else:
            exe = piper_exe()

        progress(span["model"][0], "Đang tải mô hình giọng tiếng Việt…")
        fname = MODELS[model]["file"]
        mid = span["model"][0] + (span["model"][1] - span["model"][0]) * 0.97
        _download(HD_URLS[0], os.path.join(stage, fname), span["model"][0], mid, progress, cancel, MIN_MODEL_BYTES)
        _download(HD_URLS[1], os.path.join(stage, fname + ".json"), mid, span["model"][1], progress, cancel, 1000)
        _patch_config(os.path.join(stage, fname + ".json"))
        for name in (fname, fname + ".json"):
            if not os.path.isfile(os.path.join(stage, name)):
                raise OfflineError(f"Thiếu file {name} trong gói mô hình.")

        # thử đọc một câu ngay trong thư mục tạm; hỏng thì không cài
        progress(0.93, "Đang thử giọng…")
        _run_piper(exe, os.path.join(stage, fname), "Xin chào.", 0)

        # ghi vào thư mục cài (chỉ thay phần mới, giữ nguyên các mô hình đã có)
        os.makedirs(root, exist_ok=True)
        if need_piper:
            shutil.rmtree(os.path.join(root, "piper"), ignore_errors=True)
            os.replace(os.path.join(stage, "piper"), os.path.join(root, "piper"))
        for name in (fname, fname + ".json"):
            os.replace(os.path.join(stage, name), os.path.join(root, name))
        remove_legacy()
        progress(1.0, "Xong")
        return status()
    finally:
        shutil.rmtree(work, ignore_errors=True)
        _install_lock.release()


def uninstall(model: str | None = None) -> dict:
    """Gỡ một mô hình (model="vais1000") hoặc toàn bộ (model=None). Hết mô hình thì xoá luôn chương trình Piper."""
    root = base_dir()
    remove_legacy()
    if model is None:
        shutil.rmtree(root, ignore_errors=True)
        return status()
    info = MODELS.get(model)
    if info:
        for name in (info["file"], info["file"] + ".json"):
            try:
                os.remove(os.path.join(root, name))
            except OSError:
                pass
    if not any(model_file(m) for m in MODELS):
        shutil.rmtree(root, ignore_errors=True)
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


def synth_wav(text: str, speaker: int = 0, model: str = "vais1000") -> bytes:
    exe, mp = piper_exe(), model_file(model)
    if not exe or not mp:
        raise TTSFatal("Chưa tải giọng offline này. Mở tab Cài đặt → Giọng offline → Tải về.")
    return _run_piper(exe, mp, text, speaker)
