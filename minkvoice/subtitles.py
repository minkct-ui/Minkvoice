"""Tạo phụ đề SRT / VTT và căn thời gian câu chữ."""

from __future__ import annotations

import re
from array import array
from dataclasses import dataclass

from .audio import SAMPLE_RATE

BREAK_AFTER = re.compile(r"[,;:–—]$")


@dataclass
class Cue:
    start: int  # ms
    end: int  # ms
    text: str
    speaker: str = ""


def chunk_sentence(sentence: str, max_chars: int) -> list[str]:
    """Chia câu dài thành các khúc phụ đề, ưu tiên cắt sau dấu phẩy."""
    sentence = " ".join(sentence.split())
    if len(sentence) <= max_chars:
        return [sentence]
    tokens = sentence.split(" ")
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for i, tok in enumerate(tokens):
        add = len(tok) + (1 if cur else 0)
        if cur and cur_len + add > max_chars:
            chunks.append(" ".join(cur))
            cur, cur_len = [], 0
            add = len(tok)
        cur.append(tok)
        cur_len += add
        remaining = sum(len(t) + 1 for t in tokens[i + 1:])
        if BREAK_AFTER.search(tok) and cur_len >= max_chars * 0.4 and remaining > max_chars * 0.25:
            chunks.append(" ".join(cur))
            cur, cur_len = [], 0
    if cur:
        # tránh khúc cuối quá ngắn
        if chunks and cur_len < max_chars * 0.2 and len(chunks[-1]) + cur_len + 1 <= max_chars * 1.2:
            chunks[-1] += " " + " ".join(cur)
        else:
            chunks.append(" ".join(cur))
    return chunks


def wrap_lines(text: str, line_chars: int) -> str:
    """Chia phụ đề thành 2 dòng cân đối nếu dài."""
    if len(text) <= line_chars:
        return text
    mid = len(text) // 2
    spaces = [i for i, c in enumerate(text) if c == " "]
    if not spaces:
        return text
    best = min(spaces, key=lambda i: abs(i - mid))
    return text[:best] + "\n" + text[best + 1:]


def speech_bounds(pcm: bytes, threshold: int = 600) -> tuple[int, int]:
    """Tìm thời điểm bắt đầu / kết thúc có tiếng (ms)."""
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    n = len(samples)
    if n == 0:
        return 0, 0
    block = SAMPLE_RATE // 100  # 10 ms
    start = 0
    for i in range(0, n, block):
        chunk = samples[i:i + block]
        if max(chunk) > threshold or -min(chunk) > threshold:
            start = i
            break
    end = n
    for i in range(n - block, -1, -block):
        chunk = samples[max(0, i):i + block]
        if chunk and (max(chunk) > threshold or -min(chunk) > threshold):
            end = min(n, i + block)
            break
    to_ms = lambda s: int(s * 1000 / SAMPLE_RATE)  # noqa: E731
    return to_ms(start), to_ms(end)


def align_units(
    unit_texts: list[str],
    words: list[tuple[int, int, str]],
    duration_ms: int,
    lead_ms: int = 0,
    tail_ms: int | None = None,
) -> list[tuple[int, int]]:
    """Tính (start, end) cho từng khúc văn bản đã chuẩn hoá.

    unit_texts được nối bằng dấu cách thành văn bản đọc. Nếu có mốc thời gian
    từng từ thì khớp từ vào khúc; khúc không khớp được thì nội suy theo số ký tự.
    """
    if tail_ms is None:
        tail_ms = duration_ms
    ranges = []
    pos = 0
    for t in unit_texts:
        ranges.append((pos, pos + len(t)))
        pos += len(t) + 1
    full = " ".join(unit_texts).lower()
    total_chars = max(1, len(full))

    starts: list[int | None] = [None] * len(unit_texts)
    ends: list[int | None] = [None] * len(unit_texts)
    cursor = 0
    unit_idx = 0
    for w_start, w_end, word in words:
        w = word.strip().lower()
        if not w:
            continue
        found = full.find(w, cursor, cursor + len(w) + 200)
        if found < 0:
            continue
        cursor = found + len(w)
        while unit_idx < len(ranges) - 1 and found >= ranges[unit_idx][1]:
            unit_idx += 1
        if starts[unit_idx] is None:
            starts[unit_idx] = w_start
        ends[unit_idx] = w_end

    # Neo: (vị trí ký tự, thời gian) để nội suy những khúc thiếu
    anchors: list[tuple[int, int]] = [(0, lead_ms)]
    for i, (a, b) in enumerate(ranges):
        if starts[i] is not None:
            anchors.append((a, starts[i]))
        if ends[i] is not None:
            anchors.append((b, ends[i]))
    anchors.append((total_chars, tail_ms))
    anchors.sort()
    # đảm bảo đơn điệu
    mono: list[tuple[int, int]] = []
    for c, t in anchors:
        if mono and t < mono[-1][1]:
            t = mono[-1][1]
        mono.append((c, t))

    def interp(c: int) -> int:
        for (c0, t0), (c1, t1) in zip(mono, mono[1:]):
            if c0 <= c <= c1:
                if c1 == c0:
                    return t0
                return int(t0 + (t1 - t0) * (c - c0) / (c1 - c0))
        return mono[-1][1]

    result = []
    for i, (a, b) in enumerate(ranges):
        s = starts[i] if starts[i] is not None else interp(a)
        e = ends[i] if ends[i] is not None else interp(b)
        result.append((s, max(e, s + 200)))
    # khúc liền kề không chồng lên nhau
    for i in range(len(result) - 1):
        s, e = result[i]
        ns = result[i + 1][0]
        if e > ns:
            result[i] = (s, max(s + 100, ns))
    return result


def _ts(ms: int, sep: str) -> str:
    ms = max(0, int(ms))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(cues: list[Cue], line_chars: int = 42, show_speaker: bool = False) -> str:
    out = []
    for i, c in enumerate(cues, 1):
        text = wrap_lines(c.text, line_chars)
        if show_speaker and c.speaker:
            text = f"{c.speaker}: {text}"
        out.append(f"{i}\n{_ts(c.start, ',')} --> {_ts(c.end, ',')}\n{text}\n")
    return "\n".join(out)


def to_vtt(cues: list[Cue], line_chars: int = 42, show_speaker: bool = False) -> str:
    out = ["WEBVTT", ""]
    for c in cues:
        text = wrap_lines(c.text, line_chars)
        if show_speaker and c.speaker:
            text = f"<v {c.speaker}>{text}"
        out.append(f"{_ts(c.start, '.')} --> {_ts(c.end, '.')}\n{text}\n")
    return "\n".join(out)


_TIME_RE = re.compile(
    r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[,.](\d{1,3})\s*-->\s*(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[,.](\d{1,3})")


def _ms(h, m, s, frac) -> int:
    return ((int(h or 0) * 60 + int(m)) * 60 + int(s)) * 1000 + int((frac + "00")[:3])


def parse_subtitles(text: str) -> list[tuple[int, int, str]]:
    """Đọc file SRT / VTT -> [(bắt đầu ms, kết thúc ms, lời)]. Không phải phụ đề -> []."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues: list[tuple[int, int, str]] = []
    cur: list[str] | None = None
    start = end = 0
    for line in lines + [""]:
        m = _TIME_RE.search(line)
        if m:
            if cur:
                cues.append((start, end, " ".join(cur)))
            start, end = _ms(*m.group(1, 2, 3, 4)), _ms(*m.group(5, 6, 7, 8))
            cur = []
        elif cur is not None:
            s = line.strip()
            if not s:
                if cur:
                    cues.append((start, end, " ".join(cur)))
                cur = None
            else:
                s = re.sub(r"<v(?:\.[^\s>]*)?\s+([^>]+)>", r"\1: ", s)  # VTT <v Tên> -> "Tên: "
                cur.append(re.sub(r"<[^>]+>|\{\\[^}]*\}", "", s))  # bỏ thẻ <i>, <v Tên>, {\an8}
    # SRT hợp lệ cần ít nhất 1 mốc thời gian và chiếm phần lớn văn bản
    cues = [(s, e, t.strip()) for s, e, t in cues if t.strip()]
    return sorted(cues, key=lambda c: c[0])


def looks_like_subtitles(text: str) -> bool:
    head = text.lstrip("﻿ \n")[:400]
    return bool(_TIME_RE.search(head)) and (head.startswith("WEBVTT") or re.match(r"^\d+\s*\n", head) is not None
                                             or _TIME_RE.match(head) is not None)
