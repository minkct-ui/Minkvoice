import asyncio
import os

import pytest

from minkvoice.normalize import normalize, read_number
from minkvoice.script import Voice, parse_script
from minkvoice.subtitles import align_units, chunk_sentence


@pytest.mark.parametrize("n,expected", [
    (0, "không"), (15, "mười lăm"), (21, "hai mươi mốt"), (24, "hai mươi tư"), (105, "một trăm linh năm"),
    (1005, "một nghìn không trăm linh năm"), (2024, "hai nghìn không trăm hai mươi tư"),
    (1_500_000, "một triệu năm trăm nghìn"), (2_000_000_000, "hai tỷ"),
])
def test_read_number(n, expected):
    assert read_number(n) == expected


@pytest.mark.parametrize("text,expected", [
    ("Giá 2.490.000đ", "Giá hai triệu bốn trăm chín mươi nghìn đồng"),
    ("giảm 20%", "giảm hai mươi phần trăm"),
    ("Ngày 15/08/2024", "Ngày mười lăm tháng tám năm hai nghìn không trăm hai mươi tư"),
    ("lúc 14h30", "lúc mười bốn giờ ba mươi phút"),
    ("tại TP.HCM", "tại thành phố Hồ Chí Minh"),
    ("18-24°C", "mười tám đến hai mươi tư độ xê"),
    ("Gọi 0912345678", "Gọi không chín một hai ba bốn năm sáu bảy tám"),
    ("thứ 4", "thứ tư"),
    ("Q.1", "quận một"),
])
def test_normalize(text, expected):
    assert normalize(text) == expected


def test_custom_dict():
    assert normalize("Xem YouTube", [{"from": "YouTube", "to": "diu túp"}]) == "Xem diu túp"


def test_parse_dialogue_and_pauses():
    a, b = Voice(voice="A"), Voice(voice="B")
    segs = parse_script("Mở đầu.\n\nNam: Xin chào. [ngắt 1s] Tạm biệt.\nNữ: Chào anh.", a, {"Nam": a, "Nữ": b}, 300)
    kinds = [(s.kind, s.speaker, s.pause_ms) for s in segs]
    assert kinds[0] == ("speech", "", 0)
    assert ("pause", "", 1000) in kinds
    assert segs[-1].speaker == "nữ" and segs[-1].voice is b


def test_chunk_sentence_limits_length():
    s = "Em muốn đi một nơi thật yên tĩnh, có núi, có rừng thông, có không khí trong lành và nhiều quán cà phê đẹp."
    chunks = chunk_sentence(s, 50)
    assert " ".join(chunks) == s
    assert all(len(c) <= 60 for c in chunks)


def test_align_units_with_words():
    units = ["xin chào.", "tạm biệt."]
    words = [(100, 400, "xin"), (400, 800, "chào"), (1200, 1500, "tạm"), (1500, 1900, "biệt")]
    assert align_units(units, words, 2000) == [(100, 800), (1200, 1900)]


def test_align_units_without_words_interpolates():
    res = align_units(["một hai ba.", "bốn năm sáu."], [], 2000, 0, 2000)
    assert res[0][0] == 0 and res[-1][1] == 2000 and res[0][1] <= res[1][0]


@pytest.fixture
def demo_pipeline(tmp_path, monkeypatch):
    monkeypatch.setenv("MINKVOICE_FAKE", "1")
    from minkvoice import pipeline
    (tmp_path / "jobs").mkdir()
    (tmp_path / "cache").mkdir()
    monkeypatch.setattr(pipeline, "JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.setattr(pipeline, "CACHE_DIR", str(tmp_path / "cache"))
    return pipeline


def test_pipeline_demo(demo_pipeline, tmp_path):
    pipeline = demo_pipeline
    req = pipeline.TTSRequest(text="Xin chào các bạn.\n\nHôm nay là 15/8.", voice=Voice(engine="demo", voice="beep-low"))
    meta = asyncio.run(pipeline.generate(req))
    job = tmp_path / "jobs" / meta["id"]
    assert (job / "giong-noi.mp3").stat().st_size > 0
    assert "Hôm nay là 15/8." in (job / "phu-de.srt").read_text(encoding="utf-8")
    assert meta["duration_ms"] > 1000 and len(meta["cues"]) == 2
    assert not (job / "_tam.wav").exists()


def test_long_text_batches_and_cache(demo_pipeline, tmp_path, monkeypatch):
    pipeline = demo_pipeline
    monkeypatch.setattr(pipeline, "MAX_BATCH_CHARS", 120)
    text = " ".join(f"Đây là câu thứ {i} trong bài." for i in range(40))
    req = pipeline.TTSRequest(text=text, voice=Voice(engine="demo", voice="beep-low"))
    steps = []
    meta = asyncio.run(pipeline.generate(req, lambda f, m: steps.append(f)))
    assert len(meta["cues"]) == 40
    starts = [c["start"] for c in meta["cues"]]
    assert starts == sorted(starts)
    n_cache = len(list((tmp_path / "cache").glob("*.bin")))
    assert n_cache > 5 and steps[-1] == 1.0
    # sửa 1 câu -> chỉ đọc lại 1 khúc
    req.text = text.replace("câu thứ 3 ", "câu số 3 ")
    asyncio.run(pipeline.generate(req))
    assert len(list((tmp_path / "cache").glob("*.bin"))) == n_cache + 1


def test_cancel(demo_pipeline):
    import threading

    from minkvoice.audio import Cancelled
    pipeline = demo_pipeline
    ev = threading.Event()
    ev.set()
    req = pipeline.TTSRequest(text="Xin chào.", voice=Voice(engine="demo", voice="beep-low"))
    with pytest.raises(Cancelled):
        asyncio.run(pipeline.generate(req, cancel=ev))


def test_safe_name_ascii():
    from minkvoice.pipeline import _safe_name
    assert _safe_name("Xin chào, Đà Lạt!") == "Xin_chao_Da_Lat"
    assert _safe_name("???") == "doan"


def test_probe_without_ffprobe(tmp_path, monkeypatch):
    from minkvoice import audio
    monkeypatch.setenv("MINKVOICE_NO_FFPROBE", "1")
    audio.run_ffmpeg(["-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=1.5", "-f", "lavfi",
                      "-i", "sine=duration=1.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                      "-shortest", str(tmp_path / "v.mp4")])
    info = audio.probe(str(tmp_path / "v.mp4"))
    assert info["has_video"] and info["has_audio"] and (info["width"], info["height"]) == (320, 240)
    assert 1.3 < info["duration"] < 1.8


def test_loudness_normalized_to_target(tmp_path):
    from minkvoice import audio

    pcm = audio.run_ffmpeg(["-f", "lavfi", "-i", "sine=f=440:d=4:sample_rate=24000", "-af", "volume=-12dB",
                            "-ac", "1", "-f", "s16le", "-"])
    out = str(tmp_path / "x.wav")
    audio.export(pcm, out, "wav", loudnorm=True)
    lufs = audio.measure_loudness(out)
    assert lufs is not None and abs(lufs - audio.LOUDNESS_TARGET) < 1.0
