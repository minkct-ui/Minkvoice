"""Quy trình chính: văn bản -> giọng nói + phụ đề.

Tối ưu:
- Văn bản dài được chia thành nhiều khúc (~1000 ký tự) đọc song song -> nhanh hơn, lỗi mạng chỉ phải đọc lại 1 khúc.
- Cache lưu âm thanh nén (MP3 gốc) -> sửa vài câu rồi tạo lại gần như tức thì, tốn ít ổ đĩa.
- Âm thanh được ghi thẳng ra file WAV tạm, không giữ cả bài trong RAM (bài 1 giờ vẫn nhẹ).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
import wave
import zipfile
from dataclasses import asdict, dataclass, field
from typing import Callable

from . import audio
from .engines import synthesize
from .normalize import apply_custom_dict, normalize
from .paths import CACHE_DIR, JOBS_DIR
from .script import SPEAKER_RE, Segment, Voice, parse_script, split_sentences
from .subtitles import (Cue, align_units, chunk_sentence, looks_like_subtitles, parse_subtitles, speech_bounds,
                        to_srt, to_vtt)

log = logging.getLogger("minkvoice")

MAX_BATCH_CHARS = 1000  # số ký tự tối đa cho một lần gọi máy chủ giọng đọc
PARALLEL = 4  # số khúc đọc cùng lúc
CACHE_LIMIT_MB = 400

Progress = Callable[[float, str], None]


@dataclass
class TTSRequest:
    text: str
    voice: Voice = field(default_factory=Voice)
    speakers: list[dict] = field(default_factory=list)  # [{"name": "Nam", "engine":..., "voice":..., "rate":...}]
    normalize: bool = True
    custom_dict: list[dict] = field(default_factory=list)
    paragraph_pause_ms: int = 350
    fmt: str = "mp3"
    loudnorm: bool = True
    split_files: bool = False
    sub_max_chars: int = 80
    sub_line_chars: int = 42
    show_speaker: bool = False
    title: str = ""
    preview: bool = False  # bản nghe thử: không hiện trong lịch sử
    dub: str = "auto"  # lồng tiếng theo phụ đề: auto (nhận dạng SRT/VTT) | on | off
    dub_max_speed: float = 1.35  # câu dài hơn khoảng trống -> đọc nhanh lên tối đa bấy nhiêu lần


@dataclass
class Unit:
    original: str
    spoken: str


def prepare_one(text: str, req: TTSRequest) -> str:
    return normalize(text, req.custom_dict) if req.normalize else apply_custom_dict(text, req.custom_dict)


def prepare_units(text: str, req: TTSRequest) -> list[Unit]:
    units: list[Unit] = []
    for sentence in split_sentences(text):
        for chunk in chunk_sentence(sentence, req.sub_max_chars):
            spoken = prepare_one(chunk, req)
            spoken = " ".join(spoken.split())
            if not re.search(r"\w", spoken):
                continue
            units.append(Unit(chunk, spoken))
        # câu không có dấu kết thúc (ví dụ tiêu đề) -> thêm dấu chấm để có nhịp nghỉ
        if units and not re.search(r"[.!?…,;:]$", units[-1].spoken):
            units[-1].spoken += "."
    return units


def batch_units(units: list[Unit], limit: int = MAX_BATCH_CHARS) -> list[list[Unit]]:
    """Gom các câu thành khúc <= limit ký tự (cắt ở ranh giới câu)."""
    batches: list[list[Unit]] = []
    cur: list[Unit] = []
    size = 0
    for u in units:
        if cur and size + len(u.spoken) + 1 > limit:
            batches.append(cur)
            cur, size = [], 0
        cur.append(u)
        size += len(u.spoken) + 1
    if cur:
        batches.append(cur)
    return batches


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
def _cache_key(text: str, v: Voice) -> str:
    raw = json.dumps([v.engine, v.voice, v.rate, v.pitch, v.volume, text], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _cache_paths(key: str) -> tuple[str, str]:
    return os.path.join(CACHE_DIR, key + ".bin"), os.path.join(CACHE_DIR, key + ".json")


async def _ensure_cached(text: str, voice: Voice, sem: asyncio.Semaphore, cancel: threading.Event) -> str:
    key = _cache_key(text, voice)
    bin_path, meta_path = _cache_paths(key)
    if os.path.exists(bin_path) and os.path.exists(meta_path):
        os.utime(bin_path)
        return key
    async with sem:
        if cancel.is_set():
            raise audio.Cancelled()
        result = await synthesize(text, voice)
    tmp = bin_path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(result.audio)
    with open(meta_path, "w", encoding="utf-8") as g:
        json.dump({"words": result.words, "needs_post": result.needs_post}, g, ensure_ascii=False)
    os.replace(tmp, bin_path)  # ghi nguyên tử: không bao giờ để file cache dở dang
    return key


def _load_cached(key: str, voice: Voice) -> tuple[bytes, list]:
    bin_path, meta_path = _cache_paths(key)
    with open(meta_path, encoding="utf-8") as g:
        meta = json.load(g)
    with open(bin_path, "rb") as f:
        data = f.read()
    filters: list[str] = []
    if meta.get("needs_post"):
        filters = audio.tempo_filters(voice.rate, voice.pitch)
        if voice.volume:
            filters.append(f"volume={1 + voice.volume / 100:.3f}")
    words = [] if meta.get("needs_post") and filters else meta.get("words", [])
    # hiệu ứng giọng áp dụng khi đọc cache -> đổi hiệu ứng không phải tải lại giọng
    filters += audio.fx_filters(voice.fx)
    return audio.decode_to_pcm(data, filters or None), words


def prune_cache(limit_mb: int = CACHE_LIMIT_MB) -> None:
    """Giữ cache dưới giới hạn: xoá file ít dùng nhất."""
    try:
        files = []
        total = 0
        for n in os.listdir(CACHE_DIR):
            if n.endswith(".bin"):
                p = os.path.join(CACHE_DIR, n)
                st = os.stat(p)
                files.append((st.st_mtime, st.st_size, p))
                total += st.st_size
        limit = limit_mb * 1024 * 1024
        if total <= limit:
            return
        for _mtime, size, p in sorted(files):
            for path in (p, p[:-4] + ".json"):
                try:
                    os.remove(path)
                except OSError:
                    pass
            total -= size
            if total <= limit * 0.75:
                break
    except OSError as exc:  # pragma: no cover
        log.warning("Không dọn được cache: %s", exc)


# ---------------------------------------------------------------------------
def _speakers_map(req: TTSRequest) -> tuple[dict[str, Voice], dict[str, str]]:
    voices: dict[str, Voice] = {}
    display: dict[str, str] = {}
    for sp in req.speakers:
        name = (sp.get("name") or "").strip()
        if not name:
            continue
        voices[name] = Voice(
            engine=sp.get("engine") or req.voice.engine,
            voice=sp.get("voice") or req.voice.voice,
            rate=int(sp.get("rate") or 0),
            pitch=int(sp.get("pitch") or 0),
            volume=int(sp.get("volume") or 0),
            fx=sp.get("fx") or "",
        )
        display[name.lower()] = name
    return voices, display


def _safe_name(s: str) -> str:
    """Tên file không dấu, chỉ ký tự an toàn (mở được trên mọi phần mềm dựng phim / ZIP cũ)."""
    import unicodedata

    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9\-]+", "_", s).strip("_")
    return s[:40] or "doan"


def _wav_writer(path: str) -> wave.Wave_write:
    w = wave.open(path, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(audio.SAMPLE_RATE)
    return w


async def generate(req: TTSRequest, progress: Progress | None = None, cancel: threading.Event | None = None) -> dict:
    cancel = cancel or threading.Event()
    report = progress or (lambda f, m: None)
    if not req.text.strip():
        raise ValueError("Văn bản trống.")
    speakers, display = _speakers_map(req)
    subs = []
    if req.dub == "on" or (req.dub == "auto" and looks_like_subtitles(req.text)):
        subs = parse_subtitles(req.text)
        if req.dub == "on" and not subs:
            raise ValueError("Không đọc được phụ đề SRT/VTT.")

    # 1. Chuẩn bị văn bản đọc, chia khúc
    plan: list[tuple[Segment, list[list[Unit]]]] = []
    timing: list[tuple[int, int]] = []  # chế độ lồng tiếng: mốc thời gian của từng câu phụ đề
    if subs:
        low = {k.strip().lower(): v for k, v in speakers.items()}
        for start, end, line in subs:
            voice, speaker, content = req.voice, "", line
            m = SPEAKER_RE.match(line)
            if m and m.group(1).strip().lower() in low:
                speaker = m.group(1).strip().lower()
                voice, content = low[speaker], m.group(2)
            spoken = " ".join(prepare_one(content, req).split())
            if not re.search(r"\w", spoken):
                continue
            plan.append((Segment("speech", content, voice, speaker), [[Unit(content, spoken)]]))
            timing.append((start, end))
    else:
        segments: list[Segment] = parse_script(req.text, req.voice, speakers, req.paragraph_pause_ms)
        for seg in segments:
            if seg.kind == "pause":
                plan.append((seg, []))
                continue
            units = prepare_units(seg.text, req)
            if units:
                plan.append((seg, batch_units(units, MAX_BATCH_CHARS)))
    if not any(batches for _s, batches in plan):
        raise ValueError("Không có nội dung để đọc.")

    # 2. Đọc song song (bỏ qua khúc đã có trong cache)
    jobs = [(seg.voice, " ".join(u.spoken for u in b)) for seg, batches in plan for b in batches]
    total = len(jobs)
    done = 0
    # gói miễn phí FPT/ElevenLabs giới hạn số yêu cầu đồng thời -> đọc 2 khúc một lúc
    limited = any(v.engine in ("fpt", "eleven") for v, _t in jobs)
    sem = asyncio.Semaphore(2 if limited else PARALLEL)
    report(0.02, f"Đang đọc 0/{total} khúc…")

    async def one(voice: Voice, text: str) -> str:
        nonlocal done
        key = await _ensure_cached(text, voice, sem, cancel)
        done += 1
        report(0.02 + 0.8 * done / total, f"Đang đọc {done}/{total} khúc…")
        return key

    tasks = [asyncio.ensure_future(one(v, t)) for v, t in jobs]
    try:
        keys = await asyncio.gather(*tasks)
    except BaseException:
        for t in tasks:
            t.cancel()
        raise
    if cancel.is_set():
        raise audio.Cancelled()

    # 3. Ghép thành 1 file (ghi thẳng ra đĩa)
    report(0.84, "Đang ghép âm thanh và tạo phụ đề…")
    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    if req.preview:
        for old in os.listdir(JOBS_DIR):
            if old.startswith("preview-"):
                shutil.rmtree(os.path.join(JOBS_DIR, old), ignore_errors=True)
        job_id = "preview-" + job_id
    job_dir = os.path.join(JOBS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)
    try:
        if timing:
            meta = await asyncio.to_thread(_assemble_dub, req, plan, timing, keys, display, job_id, job_dir,
                                           report, cancel)
        else:
            meta = await asyncio.to_thread(_assemble, req, plan, keys, display, job_id, job_dir, report, cancel)
    except BaseException:
        shutil.rmtree(job_dir, ignore_errors=True)
        raise
    prune_cache()
    report(1.0, "Xong")
    return meta


def _assemble(req, plan, keys, display, job_id, job_dir, report, cancel) -> dict:
    ext = req.fmt if req.fmt in ("mp3", "wav", "m4a") else "mp3"
    tmp_wav = os.path.join(job_dir, "_tam.wav")
    cues: list[Cue] = []
    spoken_paras: list[str] = []
    seg_files: list[tuple[str, str]] = []
    key_iter = iter(keys)
    pos_ms = 0
    seg_dir = os.path.join(job_dir, "tung-doan")
    if req.split_files:
        os.makedirs(seg_dir, exist_ok=True)

    with _wav_writer(tmp_wav) as out:
        for seg, batches in plan:
            if cancel.is_set():
                raise audio.Cancelled()
            if seg.kind == "pause":
                out.writeframes(audio.silence(seg.pause_ms))
                pos_ms += seg.pause_ms
                continue
            speaker = display.get(seg.speaker, seg.speaker)
            seg_writer = None
            if req.split_files:
                label = _safe_name(speaker or seg.text[:30])
                seg_wav = os.path.join(seg_dir, f"{len(seg_files) + 1:03d}_{label}.wav")
                seg_files.append((seg_wav, seg_wav[:-4] + "." + ext))
                seg_writer = _wav_writer(seg_wav)
            for units in batches:
                pcm, words = _load_cached(next(key_iter), seg.voice)
                dur = audio.pcm_ms(pcm)
                lead, tail = speech_bounds(pcm)
                timings = align_units([u.spoken for u in units], [tuple(w) for w in words], dur, lead, tail)
                for u, (s, e) in zip(units, timings):
                    cues.append(Cue(pos_ms + s, pos_ms + e, u.original, speaker))
                out.writeframes(pcm)
                if seg_writer:
                    seg_writer.writeframes(pcm)
                pos_ms += dur
                spoken_paras.append(" ".join(u.spoken for u in units))
            if seg_writer:
                seg_writer.close()

    return _finalize(req, job_id, job_dir, tmp_wav, cues, spoken_paras, seg_files, pos_ms, report, cancel)


def _assemble_dub(req, plan, timing, keys, display, job_id, job_dir, report, cancel) -> dict:
    """Lồng tiếng theo phụ đề: mỗi câu đặt đúng mốc thời gian; câu dài hơn khoảng trống
    được đọc nhanh hơn (tối đa dub_max_speed), nếu vẫn dài thì đẩy câu sau lùi lại."""
    tmp_wav = os.path.join(job_dir, "_tam.wav")
    cues: list[Cue] = []
    spoken: list[str] = []
    written = 0  # ms đã ghi
    max_speed = max(1.0, min(2.0, req.dub_max_speed))
    with _wav_writer(tmp_wav) as out:
        for i, ((seg, batches), (start, end), key) in enumerate(zip(plan, timing, keys)):
            if cancel.is_set():
                raise audio.Cancelled()
            pcm, _words = _load_cached(key, seg.voice)
            lead, tail = speech_bounds(pcm)
            pcm = pcm[lead * audio.SAMPLE_RATE // 1000 * 2: max(lead + 1, tail) * audio.SAMPLE_RATE // 1000 * 2]
            dur = audio.pcm_ms(pcm)
            nxt = timing[i + 1][0] if i + 1 < len(timing) else None
            slot = (nxt - start) if nxt is not None else max(end - start, dur)
            slot = max(slot - 60, 200)  # chừa 60ms giữa hai câu
            if dur > slot:
                factor = min(max_speed, dur / slot)
                if factor > 1.02:
                    pcm = audio.retime_pcm(pcm, factor)
                    dur = audio.pcm_ms(pcm)
            at = max(start, written)
            if at > written:
                out.writeframes(audio.silence(at - written))
            out.writeframes(pcm)
            written = at + dur
            speaker = display.get(seg.speaker, seg.speaker)
            cues.append(Cue(at, written, batches[0][0].original, speaker))
            spoken.append(batches[0][0].spoken)
            report(0.84 + 0.04 * (i + 1) / len(plan), "Đang đặt lời theo phụ đề…")
        last_end = timing[-1][1] if timing else 0
        if last_end > written:
            out.writeframes(audio.silence(last_end - written))
            written = last_end
    return _finalize(req, job_id, job_dir, tmp_wav, cues, spoken, [], written, report, cancel)


def _finalize(req, job_id, job_dir, tmp_wav, cues, spoken_paras, seg_files, pos_ms, report, cancel) -> dict:
    """Xuất file âm thanh cuối, phụ đề, văn bản đọc, ZIP và meta.json."""
    ext = req.fmt if req.fmt in ("mp3", "wav", "m4a") else "mp3"
    report(0.88, "Đang xuất file âm thanh…")
    audio_name = f"giong-noi.{ext}"
    total_s = pos_ms / 1000
    gain = audio.export_file(
        tmp_wav, os.path.join(job_dir, audio_name), ext, req.loudnorm, total_s=total_s,
        progress=lambda f: report(0.88 + 0.06 * f, "Đang xuất file âm thanh…"), cancel=cancel)
    os.remove(tmp_wav)
    for i, (wav_path, final) in enumerate(seg_files):
        if cancel.is_set():
            raise audio.Cancelled()
        report(0.94 + 0.05 * i / max(1, len(seg_files)), "Đang xuất từng đoạn…")
        # cùng một mức chỉnh âm lượng với file chính -> các đoạn đều nhau, khỏi đo lại
        if final != wav_path or gain is not None:
            audio.export_file(wav_path, final, ext, gain_db=gain)
            if final != wav_path:
                os.remove(wav_path)

    with open(os.path.join(job_dir, "phu-de.srt"), "w", encoding="utf-8") as f:
        f.write(to_srt(cues, req.sub_line_chars, req.show_speaker))
    with open(os.path.join(job_dir, "phu-de.vtt"), "w", encoding="utf-8") as f:
        f.write(to_vtt(cues, req.sub_line_chars, req.show_speaker))
    with open(os.path.join(job_dir, "van-ban-doc.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(spoken_paras))

    files = {"audio": audio_name, "srt": "phu-de.srt", "vtt": "phu-de.vtt", "spoken": "van-ban-doc.txt"}
    if not req.preview:
        zip_name = "tron-bo.zip"
        # âm thanh đã nén sẵn -> chỉ "đóng gói" (STORED), nhanh và không tốn CPU
        with zipfile.ZipFile(os.path.join(job_dir, zip_name), "w") as z:
            for root, _dirs, names in os.walk(job_dir):
                for n in names:
                    if n == zip_name:
                        continue
                    full = os.path.join(root, n)
                    method = zipfile.ZIP_DEFLATED if n.endswith((".srt", ".vtt", ".txt")) else zipfile.ZIP_STORED
                    z.write(full, os.path.relpath(full, job_dir), compress_type=method)
        files["zip"] = zip_name

    first_line = next((ln.strip() for ln in req.text.splitlines() if ln.strip()), "")
    title = req.title.strip() or (first_line[:60] + ("…" if len(first_line) > 60 else ""))
    meta = {
        "id": job_id,
        "title": title,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_ms": pos_ms,
        "chars": len(req.text),
        "voice": asdict(req.voice),
        "speakers": req.speakers,
        "files": files,
        "text": req.text,
        "cues": [asdict(c) for c in cues],
    }
    with open(os.path.join(job_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    return meta


# ---------------------------------------------------------------------------
# Lịch sử
# ---------------------------------------------------------------------------
_summary_cache: dict[str, tuple[float, dict]] = {}


def list_jobs() -> list[dict]:
    jobs = []
    for name in sorted(os.listdir(JOBS_DIR), reverse=True):
        if name.startswith("preview-"):
            continue
        path = os.path.join(JOBS_DIR, name, "meta.json")
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        cached = _summary_cache.get(path)
        if cached and cached[0] == mtime:
            jobs.append(cached[1])
            continue
        try:
            with open(path, encoding="utf-8") as f:
                meta = json.load(f)
        except (OSError, ValueError):
            continue  # bản ghi hỏng -> bỏ qua, không làm sập app
        summary = {k: v for k, v in meta.items() if k not in ("cues", "text")}
        _summary_cache[path] = (mtime, summary)
        jobs.append(summary)
    return jobs


def get_job(job_id: str) -> dict | None:
    if not re.fullmatch(r"[\w\-]+", job_id):
        return None
    path = os.path.join(JOBS_DIR, job_id, "meta.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def job_dir(job_id: str) -> str:
    if not re.fullmatch(r"[\w\-]+", job_id):
        raise ValueError("Mã không hợp lệ")
    return os.path.join(JOBS_DIR, job_id)


# ---------------------------------------------------------------------------
# Tạo hàng loạt: nhiều văn bản -> nhiều file, đóng gói chung một ZIP
# ---------------------------------------------------------------------------
BATCH_KEEP = 3  # chỉ giữ ZIP của vài lượt gần nhất (các file lẻ vẫn nằm trong Lịch sử)


async def generate_batch(base: TTSRequest, items: list[tuple[str, str]], progress: Progress | None = None,
                         cancel: threading.Event | None = None) -> dict:
    """Đọc lần lượt từng văn bản (mỗi cái thành 1 mục trong Lịch sử).

    Một mục lỗi (ví dụ văn bản trống) không làm hỏng cả lượt; lỗi API key thì dừng ngay vì
    các mục sau chắc chắn cũng lỗi.
    """
    from dataclasses import replace

    from .engines import TTSFatal

    cancel = cancel or threading.Event()
    report = progress or (lambda f, m: None)
    if not items:
        raise ValueError("Chưa có văn bản nào trong danh sách.")
    n = len(items)
    results: list[dict] = []
    for i, (title, text) in enumerate(items):
        if cancel.is_set():
            raise audio.Cancelled()
        label = title.strip() or f"Mục {i + 1}"

        def sub(frac: float, msg: str, i=i, label=label) -> None:
            report((i + frac * 0.97) / n, f"[{i + 1}/{n}] {label}: {msg}")

        req = replace(base, text=text, title=title, preview=False)
        try:
            meta = await generate(req, sub, cancel)
            results.append({"ok": True, "title": meta["title"], "id": meta["id"],
                            "duration_ms": meta["duration_ms"], "files": meta["files"]})
        except (audio.Cancelled, asyncio.CancelledError, TTSFatal):
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("Hàng loạt: mục %s lỗi: %s", label, exc)
            results.append({"ok": False, "title": label, "error": str(exc)})

    ok = [r for r in results if r["ok"]]
    if not ok:
        raise ValueError("Không tạo được mục nào: " + "; ".join(r["error"] for r in results)[:500])

    report(0.98, "Đang đóng gói ZIP…")
    batch_id = "batch-" + time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    await asyncio.to_thread(_batch_zip, batch_id, ok)
    report(1.0, "Xong")
    return {"id": batch_id, "zip": "hang-loat.zip", "items": results,
            "ok": len(ok), "failed": len(results) - len(ok),
            "duration_ms": sum(r["duration_ms"] for r in ok)}


def _batch_zip(batch_id: str, ok: list[dict]) -> None:
    old = sorted(d for d in os.listdir(JOBS_DIR) if d.startswith("batch-"))
    for d in old[:max(0, len(old) - (BATCH_KEEP - 1))]:
        shutil.rmtree(os.path.join(JOBS_DIR, d), ignore_errors=True)
    out_dir = os.path.join(JOBS_DIR, batch_id)
    os.makedirs(out_dir, exist_ok=True)
    width = max(2, len(str(len(ok))))
    with zipfile.ZipFile(os.path.join(out_dir, "hang-loat.zip"), "w") as z:
        for i, r in enumerate(ok, 1):
            # tên file đã có số thứ tự sẵn ("01 Gioi thieu") -> bỏ đi, tránh "01-01_Gioi..."
            name = re.sub(r"^\d+[_\-]+(?=.)", "", _safe_name(r["title"]))
            stem = f"{i:0{width}d}-{name}"
            src = os.path.join(JOBS_DIR, r["id"])
            ext = os.path.splitext(r["files"]["audio"])[1]
            z.write(os.path.join(src, r["files"]["audio"]), stem + ext, compress_type=zipfile.ZIP_STORED)
            z.write(os.path.join(src, r["files"]["srt"]), stem + ".srt", compress_type=zipfile.ZIP_DEFLATED)
