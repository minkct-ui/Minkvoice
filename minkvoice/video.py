"""Ghép giọng nói vào video, tạo video từ ảnh + giọng nói (dùng ffmpeg)."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass

import threading
from typing import Callable

from .audio import probe, run_ffmpeg, run_video
from .paths import FONTS_DIR
from .subtitles import Cue, to_srt, wrap_lines


@dataclass
class SubStyle:
    mode: str = "burn"  # none | soft | burn
    font: str = "Liberation Sans"  # font đi kèm app (giống Arial, đủ dấu tiếng Việt)
    size_px: int = 0  # 0 = tự động theo khung hình
    color: str = "#FFFFFF"
    outline_color: str = "#000000"
    box: bool = False  # nền hộp tối sau chữ
    position: str = "bottom"  # bottom | middle | top
    line_chars: int = 0  # 0 = tự động


def _ass_color(hex_color: str, alpha: int = 0) -> str:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", hex_color or "")
    rgb = m.group(1) if m else "FFFFFF"
    r, g, b = rgb[0:2], rgb[2:4], rgb[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _line_chars(style: SubStyle, width: int, height: int) -> int:
    if style.line_chars:
        return style.line_chars
    return 26 if height > width else 42


def _ass_time(ms: int) -> str:
    cs = max(0, int(ms)) // 10
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_document(cues: list[dict], delay_ms: int, width: int, height: int, style: SubStyle) -> str:
    """Phụ đề ASS theo đúng kích thước video (vị trí, cỡ chữ chính xác cho cả khung dọc)."""
    portrait = height > width
    size = style.size_px or int(width * 0.068 if portrait else height * 0.055)
    outline = max(2, round(size * 0.08))
    align = {"bottom": 2, "middle": 5, "top": 8}.get(style.position, 2)
    margin_v = int(height * (0.14 if portrait else 0.07))
    margin_lr = int(width * 0.07)
    primary = _ass_color(style.color)
    if style.box:
        border_style, outline_col, back_col, outline, shadow = 3, _ass_color("#000000", 0x55), _ass_color("#000000", 0x55), max(6, round(size * 0.25)), 0
    else:
        border_style, outline_col, back_col, shadow = 1, _ass_color(style.outline_color), _ass_color("#000000", 0x80), max(1, round(size * 0.04))
    header = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {width}\nPlayResY: {height}\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{style.font},{size},{primary},{primary},{outline_col},{back_col},-1,0,0,0,100,100,0,0,"
        f"{border_style},{outline},{shadow},{align},{margin_lr},{margin_lr},{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    line_chars = _line_chars(style, width, height)
    lines = []
    for c in cues:
        text = wrap_lines(c["text"], line_chars).replace("{", "(").replace("}", ")").replace("\n", "\\N")
        lines.append(
            f"Dialogue: 0,{_ass_time(c['start'] + delay_ms)},{_ass_time(c['end'] + delay_ms)},Default,,0,0,0,,{text}"
        )
    return header + "\n".join(lines) + "\n"


def write_subs(cues: list[dict], path: str, delay_ms: int, line_chars: int) -> None:
    shifted = [Cue(c["start"] + delay_ms, c["end"] + delay_ms, c["text"], c.get("speaker", "")) for c in cues]
    with open(path, "w", encoding="utf-8") as f:
        f.write(to_srt(shifted, line_chars))


def write_ass(cues: list[dict], path: str, delay_ms: int, width: int, height: int, style: SubStyle) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(ass_document(cues, delay_ms, width, height, style))


def ass_filter(work_dir: str, style: SubStyle) -> str:
    """Bộ lọc vẽ phụ đề, kèm font đi theo app (Liberation Sans, đủ dấu tiếng Việt).

    Không phụ thuộc font cài trên máy -> chữ có dấu luôn hiển thị đúng trên mọi máy Windows.
    """
    dst = os.path.join(work_dir, "fonts")
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(FONTS_DIR):
        if name.endswith(".ttf"):
            shutil.copyfile(os.path.join(FONTS_DIR, name), os.path.join(dst, name))
    return "ass=subs.ass:fontsdir=fonts"


def merge_into_video(
    work_dir: str,
    video_name: str,
    voice_name: str,
    cues: list[dict],
    out_name: str,
    *,
    voice_volume: float = 1.0,
    original_volume: float = 0.3,
    duck: bool = True,
    music_name: str | None = None,
    music_volume: float = 0.15,
    voice_delay: float = 0.0,
    fit: str = "extend",  # extend | cut
    max_height: int = 0,  # 0 = giữ nguyên độ phân giải; 1080 / 720 để xuất nhanh, nhẹ máy
    style: SubStyle | None = None,
    progress: Callable[[float], None] | None = None,
    cancel: threading.Event | None = None,
) -> dict:
    """Mọi file nằm trong work_dir (dùng tên tương đối để ffmpeg không vướng đường dẫn Windows)."""
    style = style or SubStyle()
    vinfo = probe(os.path.join(work_dir, video_name))
    ainfo = probe(os.path.join(work_dir, voice_name))
    if not vinfo["has_video"]:
        raise ValueError("File tải lên không có hình (không phải video).")
    delay_ms = int(max(0.0, voice_delay) * 1000)
    voice_end = ainfo["duration"] + delay_ms / 1000
    total = vinfo["duration"] if fit == "cut" else max(vinfo["duration"], voice_end + 0.3)

    args = ["-i", video_name, "-i", voice_name]
    idx = 2
    music_idx = None
    if music_name:
        args += ["-stream_loop", "-1", "-i", music_name]
        music_idx = idx
        idx += 1
    sub_idx = None
    if style.mode == "soft" and cues:
        write_subs(cues, os.path.join(work_dir, "subs.srt"), delay_ms, _line_chars(style, vinfo["width"], vinfo["height"]))
        args += ["-i", "subs.srt"]
        sub_idx = idx
        idx += 1
    elif style.mode == "burn" and cues:
        write_ass(cues, os.path.join(work_dir, "subs.ass"), delay_ms, vinfo["width"], vinfo["height"], style)

    fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
    fc: list[str] = [f"[1:a]{fmt},adelay={delay_ms}:all=1,volume={voice_volume:.3f}[voice]"]
    bed: list[str] = []
    if vinfo["has_audio"] and original_volume > 0:
        fc.append(f"[0:a]{fmt},volume={original_volume:.3f}[orig]")
        bed.append("[orig]")
    if music_idx is not None and music_volume > 0:
        fc.append(f"[{music_idx}:a]{fmt},atrim=0:{total:.3f},volume={music_volume:.3f}[mus]")
        bed.append("[mus]")
    if bed:
        if len(bed) == 2:
            fc.append(f"{bed[0]}{bed[1]}amix=inputs=2:duration=longest:normalize=0[bed]")
        else:
            fc.append(f"{bed[0]}anull[bed]")
        if duck:
            fc.append("[voice]asplit=2[voice][sc]")
            fc.append("[bed][sc]sidechaincompress=threshold=0.02:ratio=12:attack=20:release=400[bedd]")
            fc.append("[bedd][voice]amix=inputs=2:duration=longest:normalize=0[aout]")
        else:
            fc.append("[bed][voice]amix=inputs=2:duration=longest:normalize=0[aout]")
    else:
        fc.append("[voice]anull[aout]")

    vf: list[str] = []
    if max_height and vinfo["height"] > max_height:
        vf.append(f"scale=-2:{max_height}")
        ratio = max_height / vinfo["height"]
        vinfo["width"], vinfo["height"] = int(vinfo["width"] * ratio) // 2 * 2, max_height
        if style.mode == "burn" and cues:  # phụ đề theo kích thước mới
            write_ass(cues, os.path.join(work_dir, "subs.ass"), delay_ms, vinfo["width"], vinfo["height"], style)
    if fit != "cut" and total > vinfo["duration"] + 0.05:
        vf.append(f"tpad=stop_mode=clone:stop_duration={total - vinfo['duration'] + 0.5:.3f}")
    if style.mode == "burn" and cues:
        vf.append(ass_filter(work_dir, style))
    tail = []
    if sub_idx is not None:
        tail += ["-map", f"{sub_idx}:s", "-c:s", "mov_text", "-metadata:s:s:0", "language=vie"]
    tail += ["-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", out_name]
    kw = {"total_s": total, "progress": progress, "cancel": cancel}
    if vf:
        fc.append(f"[0:v]{','.join(vf)}[vout]")
        head = args + ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]"]
        run_video(head, tail, cwd=work_dir, **kw)
    else:
        # Không cần vẽ lại hình -> giữ nguyên hình gốc (cực nhanh, không tốn CPU)
        head = args + ["-filter_complex", ";".join(fc), "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy"]
        run_ffmpeg(head + tail, cwd=work_dir, low_priority=True, **kw)
    return {"file": out_name, "duration": total}


ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}


def video_from_image(
    work_dir: str,
    voice_name: str,
    cues: list[dict],
    out_name: str,
    *,
    image_name: str | None = None,
    aspect: str = "9:16",
    bg_color: str = "#111827",
    zoom: bool = True,
    music_name: str | None = None,
    music_volume: float = 0.12,
    style: SubStyle | None = None,
    progress: Callable[[float], None] | None = None,
    cancel: threading.Event | None = None,
) -> dict:
    """Tạo video từ ảnh nền (hoặc màu nền) + giọng nói + phụ đề. Hợp cho TikTok / Shorts / Reels."""
    style = style or SubStyle()
    w, h = ASPECTS.get(aspect, ASPECTS["9:16"])
    ainfo = probe(os.path.join(work_dir, voice_name))
    total = ainfo["duration"] + 0.6
    color = bg_color if re.fullmatch(r"#[0-9a-fA-F]{6}", bg_color or "") else "#111827"
    fps = 30

    if image_name:
        # Dựng sẵn 1 khung: nền mờ phủ kín + ảnh gốc ở giữa (nhanh hơn xử lý từng khung hình)
        run_ffmpeg([
            "-i", image_name, "-filter_complex",
            f"split=2[bg][fg];[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"boxblur=20:2,eq=brightness=-0.08[bgb];[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,format=rgb24",
            "-frames:v", "1", "still.png",
        ], cwd=work_dir, low_priority=True)
        args = ["-loop", "1", "-framerate", str(fps), "-i", "still.png"]
    else:
        args = ["-f", "lavfi", "-i", f"color=c={color.replace('#', '0x')}:s={w}x{h}:r={fps}"]
    args += ["-i", voice_name]
    if music_name:
        args += ["-stream_loop", "-1", "-i", music_name]

    vf: list[str] = []
    if image_name and zoom:
        z = f"(1+0.08*t/{total:.3f})"
        vf.append(f"scale=w='trunc({w}*{z}/2)*2':h='trunc({h}*{z}/2)*2':eval=frame,crop={w}:{h}")
    vf.append("setsar=1,format=yuv420p")
    if style.mode == "burn" and cues:
        write_ass(cues, os.path.join(work_dir, "subs.ass"), 0, w, h, style)
        vf.append(ass_filter(work_dir, style))

    fc = [f"[0:v]{','.join(vf)}[vout]"]
    fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
    if music_name:
        fc.append(f"[1:a]{fmt}[voice]")
        fc.append(f"[2:a]{fmt},atrim=0:{total:.3f},volume={music_volume:.3f}[mus]")
        fc.append("[voice]asplit=2[voice][sc]")
        fc.append("[mus][sc]sidechaincompress=threshold=0.02:ratio=12:attack=20:release=400[musd]")
        fc.append("[musd][voice]amix=inputs=2:duration=longest:normalize=0[aout]")
    else:
        fc.append(f"[1:a]{fmt}[aout]")
    head = args + ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]"]
    tail = ["-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", out_name]
    run_video(head, tail, cwd=work_dir, still=True, total_s=total, progress=progress, cancel=cancel)
    return {"file": out_name, "duration": total}
