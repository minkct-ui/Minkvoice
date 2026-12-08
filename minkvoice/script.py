"""Phân tích kịch bản: đoạn văn, khoảng ngắt [ngắt 1s], hội thoại nhiều giọng."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PAUSE_RE = re.compile(
    r"\[\s*(?:ngắt|ngat|dừng|dung|nghỉ|nghi|pause|break)\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(ms|s|giây|giay)?\s*\]",
    re.IGNORECASE,
)
SPEAKER_RE = re.compile(r"^\s*([^\s:：][^:：\n]{0,30}?)\s*[:：]\s*(.*)$")
SENTENCE_RE = re.compile(r"(?<=[.!?…])[\"”’)\]]*\s+|\n+")


@dataclass
class Voice:
    engine: str = "edge"
    voice: str = "vi-VN-HoaiMyNeural"
    rate: int = 0  # phần trăm, -50..+100
    pitch: int = 0  # Hz, -50..+50
    volume: int = 0  # phần trăm, -50..+50
    fx: str = ""  # hiệu ứng giọng (audio.FX), áp dụng sau khi tổng hợp


@dataclass
class Segment:
    kind: str  # "speech" | "pause"
    text: str = ""
    voice: Voice = field(default_factory=Voice)
    speaker: str = ""
    pause_ms: int = 0


def _pause_ms(value: str, unit: str | None) -> int:
    v = float(value.replace(",", "."))
    if unit and unit.lower() == "ms":
        return int(v)
    if unit is None and v > 20:  # [ngắt 500] -> hiểu là mili giây
        return int(v)
    return int(v * 1000)


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in SENTENCE_RE.split(text)]
    return [p for p in parts if p]


def parse_script(
    text: str,
    default_voice: Voice,
    speakers: dict[str, Voice] | None = None,
    paragraph_pause_ms: int = 350,
) -> list[Segment]:
    """Tách văn bản thành các đoạn nói và khoảng lặng.

    - Dòng "Tên: nội dung" (khi Tên có trong speakers) đổi sang giọng của người đó.
    - Dòng không có tên tiếp tục giọng hiện tại.
    - [ngắt 1s], [ngắt 500ms], [pause 2] chèn khoảng lặng.
    - Dòng trống giữa các đoạn chèn paragraph_pause_ms.
    """
    speakers = {k.strip().lower(): v for k, v in (speakers or {}).items() if k.strip()}
    segments: list[Segment] = []
    current_voice = default_voice
    current_speaker = ""

    def add_pause(ms: int) -> None:
        if ms <= 0:
            return
        if segments and segments[-1].kind == "pause":
            segments[-1].pause_ms += ms
        else:
            segments.append(Segment(kind="pause", pause_ms=ms))

    def add_speech(chunk: str) -> None:
        chunk = chunk.strip()
        if not re.search(r"\w", chunk):
            return
        last = segments[-1] if segments else None
        if last and last.kind == "speech" and last.voice is current_voice and last.speaker == current_speaker:
            last.text += "\n" + chunk
        else:
            segments.append(Segment(kind="speech", text=chunk, voice=current_voice, speaker=current_speaker))

    paragraphs = re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    for p_index, paragraph in enumerate(paragraphs):
        if p_index > 0:
            add_pause(paragraph_pause_ms)
        for line in paragraph.split("\n"):
            if not line.strip():
                continue
            if speakers:
                m = SPEAKER_RE.match(line)
                if m and m.group(1).strip().lower() in speakers:
                    name = m.group(1).strip().lower()
                    if current_speaker and name != current_speaker:
                        add_pause(max(150, paragraph_pause_ms // 2))
                    current_speaker = name
                    current_voice = speakers[name]
                    line = m.group(2)
            pos = 0
            for pm in PAUSE_RE.finditer(line):
                add_speech(line[pos:pm.start()])
                add_pause(_pause_ms(pm.group(1), pm.group(2)))
                pos = pm.end()
            add_speech(line[pos:])
    # bỏ khoảng lặng ở đầu
    while segments and segments[0].kind == "pause":
        segments.pop(0)
    return segments
