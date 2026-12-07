"""Quy trình chính: văn bản -> giọng nói + phụ đề."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from dataclasses import asdict, dataclass, field

from . import audio
from .engines import synthesize
from .normalize import apply_custom_dict, normalize
from .script import Segment, Voice, parse_script, split_sentences
from .subtitles import Cue, align_units, chunk_sentence, speech_bounds, to_srt, to_vtt

DATA_DIR = os.path.abspath(os.environ.get("MINKVOICE_DATA", os.path.join(os.getcwd(), "data")))
JOBS_DIR = os.path.join(DATA_DIR, "jobs")
CACHE_DIR = os.path.join(DATA_DIR, "cache")


@dataclass
class TTSRequest:
    text: str
    voice: Voice = field(default_factory=Voice)
    speakers: list[dict] = field(default_factory=list)  # [{"name": "Nam", "engine":..., "voice":..., "rate":..., "pitch":...}]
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


@dataclass
class Unit:
    original: str
    spoken: str


def _ensure_dirs() -> None:
    os.makedirs(JOBS_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)


def prepare_units(text: str, req: TTSRequest) -> list[Unit]:
    units: list[Unit] = []
    for sentence in split_sentences(text):
        for chunk in chunk_sentence(sentence, req.sub_max_chars):
            spoken = normalize(chunk, req.custom_dict) if req.normalize else apply_custom_dict(chunk, req.custom_dict)
            spoken = " ".join(spoken.split())
            if not re.search(r"\w", spoken):
                continue
            units.append(Unit(chunk, spoken))
        # câu không có dấu kết thúc (ví dụ tiêu đề) -> thêm dấu chấm để có nhịp nghỉ
        if units and not re.search(r"[.!?…,;:]$", units[-1].spoken):
            units[-1].spoken += "."
    return units


def _cache_key(text: str, v: Voice) -> str:
    raw = json.dumps([v.engine, v.voice, v.rate, v.pitch, v.volume, text], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


async def _synth_segment(text: str, voice: Voice, sem: asyncio.Semaphore) -> tuple[bytes, list]:
    key = _cache_key(text, voice)
    pcm_path = os.path.join(CACHE_DIR, key + ".pcm")
    words_path = os.path.join(CACHE_DIR, key + ".json")
    if os.path.exists(pcm_path) and os.path.exists(words_path):
        with open(pcm_path, "rb") as f, open(words_path, encoding="utf-8") as g:
            return f.read(), json.load(g)
    async with sem:
        result = await synthesize(text, voice)
    filters = audio.tempo_filters(voice.rate, voice.pitch) if result.needs_post else None
    if result.needs_post and voice.volume:
        filters = (filters or []) + [f"volume={1 + voice.volume / 100:.3f}"]
    pcm = await asyncio.to_thread(audio.decode_to_pcm, result.audio, filters)
    words = result.words
    with open(pcm_path, "wb") as f:
        f.write(pcm)
    with open(words_path, "w", encoding="utf-8") as g:
        json.dump(words, g, ensure_ascii=False)
    return pcm, words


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
        )
        display[name.lower()] = name
    return voices, display


def _safe_name(s: str) -> str:
    s = re.sub(r"[^\w\-]+", "_", s, flags=re.UNICODE).strip("_")
    return s[:40] or "doan"


async def generate(req: TTSRequest, progress=None) -> dict:
    _ensure_dirs()
    if not req.text.strip():
        raise ValueError("Văn bản trống.")
    speakers, display = _speakers_map(req)
    segments: list[Segment] = parse_script(req.text, req.voice, speakers, req.paragraph_pause_ms)
    if not any(s.kind == "speech" for s in segments):
        raise ValueError("Không có nội dung để đọc.")

    # Chuẩn bị văn bản đọc
    prepared: list[tuple[Segment, list[Unit]]] = []
    for seg in segments:
        units = prepare_units(seg.text, req) if seg.kind == "speech" else []
        if seg.kind == "speech" and not units:
            continue
        prepared.append((seg, units))

    sem = asyncio.Semaphore(4)
    done = 0
    total = sum(1 for s, _ in prepared if s.kind == "speech")

    async def run(seg: Segment, units: list[Unit]):
        nonlocal done
        result = await _synth_segment(" ".join(u.spoken for u in units), seg.voice, sem)
        done += 1
        if progress:
            progress(done, total)
        return result

    tasks = [run(seg, units) if seg.kind == "speech" else None for seg, units in prepared]
    results = await asyncio.gather(*[t for t in tasks if t is not None])
    it = iter(results)

    job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    if req.preview:
        for old in os.listdir(JOBS_DIR):
            if old.startswith("preview-"):
                shutil.rmtree(os.path.join(JOBS_DIR, old), ignore_errors=True)
        job_id = "preview-" + job_id
    job_dir = os.path.join(JOBS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    timeline = bytearray()
    cues: list[Cue] = []
    pieces: list[dict] = []
    for seg, units in prepared:
        if seg.kind == "pause":
            timeline += audio.silence(seg.pause_ms)
            continue
        pcm, words = next(it)
        offset = audio.pcm_ms(timeline)
        dur = audio.pcm_ms(pcm)
        lead, tail = speech_bounds(pcm)
        timings = align_units([u.spoken for u in units], [tuple(w) for w in words], dur, lead, tail)
        speaker = display.get(seg.speaker, seg.speaker)
        for u, (s, e) in zip(units, timings):
            cues.append(Cue(offset + s, offset + e, u.original, speaker))
        pieces.append({"pcm": pcm, "speaker": speaker, "text": seg.text, "start": offset, "duration": dur})
        timeline += pcm

    ext = req.fmt if req.fmt in ("mp3", "wav", "m4a") else "mp3"
    audio_name = f"giong-noi.{ext}"
    await asyncio.to_thread(audio.export, bytes(timeline), os.path.join(job_dir, audio_name), ext, req.loudnorm)
    with open(os.path.join(job_dir, "phu-de.srt"), "w", encoding="utf-8") as f:
        f.write(to_srt(cues, req.sub_line_chars, req.show_speaker))
    with open(os.path.join(job_dir, "phu-de.vtt"), "w", encoding="utf-8") as f:
        f.write(to_vtt(cues, req.sub_line_chars, req.show_speaker))
    with open(os.path.join(job_dir, "van-ban-doc.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(" ".join(u.spoken for u in units) for seg, units in prepared if units))

    files = {"audio": audio_name, "srt": "phu-de.srt", "vtt": "phu-de.vtt", "spoken": "van-ban-doc.txt"}

    if req.split_files:
        seg_dir = os.path.join(job_dir, "tung-doan")
        os.makedirs(seg_dir, exist_ok=True)
        for i, p in enumerate(pieces, 1):
            label = _safe_name(p["speaker"] or p["text"][:30])
            await asyncio.to_thread(
                audio.export, p["pcm"], os.path.join(seg_dir, f"{i:03d}_{label}.{ext}"), ext, req.loudnorm
            )
    zip_name = "tron-bo.zip"
    with zipfile.ZipFile(os.path.join(job_dir, zip_name), "w", zipfile.ZIP_DEFLATED) as z:
        for root, _dirs, names in os.walk(job_dir):
            for n in names:
                if n == zip_name:
                    continue
                full = os.path.join(root, n)
                z.write(full, os.path.relpath(full, job_dir))
    files["zip"] = zip_name

    duration = audio.pcm_ms(bytes(timeline))
    first_line = next((ln.strip() for ln in req.text.splitlines() if ln.strip()), "")
    title = req.title.strip() or (first_line[:60] + ("…" if len(first_line) > 60 else ""))
    meta = {
        "id": job_id,
        "title": title,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_ms": duration,
        "chars": len(req.text),
        "voice": asdict(req.voice),
        "speakers": req.speakers,
        "files": files,
        "text": req.text,
        "cues": [asdict(c) for c in cues],
    }
    with open(os.path.join(job_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return meta


def list_jobs() -> list[dict]:
    _ensure_dirs()
    jobs = []
    for name in sorted(os.listdir(JOBS_DIR), reverse=True):
        path = os.path.join(JOBS_DIR, name, "meta.json")
        if not name.startswith("preview-") and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                meta = json.load(f)
            meta.pop("cues", None)
            meta.pop("text", None)
            jobs.append(meta)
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
