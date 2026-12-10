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


# ---------------------------------------------------------------------------
# Giọng nhân vật, dịch vụ cloud (giả lập mạng), lồng tiếng SRT, nhập file
# ---------------------------------------------------------------------------
def test_voice_fx_keep_duration():
    from minkvoice import audio

    src = audio.run_ffmpeg(["-f", "lavfi", "-i", "sine=f=200:d=2:sample_rate=24000", "-ac", "1", "-f", "wav", "pipe:1"])
    base = audio.pcm_ms(audio.decode_to_pcm(src))
    for fx in ("tre_em", "gia", "robot", "thi_tham", "dien_thoai", "quai_vat"):
        assert abs(audio.pcm_ms(audio.decode_to_pcm(src, audio.fx_filters(fx))) - base) < 80, fx


def test_catalog_has_many_voices():
    from minkvoice import voices

    cat = voices.catalog()
    ids = [v["id"] for v in cat]
    assert len(ids) == len(set(ids))
    assert len(cat) >= 60
    for age in ("tre_em", "thanh_nien", "trung_nien", "cao_tuoi"):
        assert any(v["age"] == age and not v["locked"] for v in cat), age
    for region in ("bac", "trung", "nam"):
        assert any(v["region"] == region for v in cat), region
    assert all(v["fx"] in __import__("minkvoice.audio", fromlist=["FX"]).FX for v in cat)


def test_cloud_google_and_fpt_mocked(monkeypatch):
    import base64
    import json as js

    from minkvoice import cloud

    calls = []

    def fake_http(method, url, *, service, headers=None, data=None, timeout=30):
        calls.append((method, url, headers, data))
        if "voices" in url:
            return 200, js.dumps({"voices": [{"name": "vi-VN-Wavenet-A", "languageCodes": ["vi-VN"],
                                               "ssmlGender": "FEMALE"}]}).encode(), {}
        if "text:synthesize" in url:
            return 200, js.dumps({"audioContent": base64.b64encode(b"MP3DATA").decode()}).encode(), {}
        if url == cloud.FPT_API:
            return 200, js.dumps({"async": "https://file.example/a.mp3", "error": 0}).encode(), {}
        if url == "https://file.example/a.mp3":
            if sum(1 for c in calls if c[1] == url) < 2:
                raise cloud.CloudError("FPT.AI: lỗi 404")
            return 200, b"\xff" * 2000, {"Content-Type": "audio/mpeg"}
        raise AssertionError(url)

    monkeypatch.setattr(cloud, "http", fake_http)
    assert cloud.google_voices("k") == [{"id": "vi-VN-Wavenet-A", "gender": "FEMALE"}]
    assert cloud.google_synth("xin chào", "vi-VN-Wavenet-A", "k") == b"MP3DATA"
    body = js.loads(calls[-1][3])
    assert body["voice"]["name"] == "vi-VN-Wavenet-A" and body["input"]["text"] == "xin chào"
    audio_bytes = cloud.fpt_synth("xin chào", "banmai", "KEY", sleep=lambda s: None)
    assert len(audio_bytes) == 2000
    post = [c for c in calls if c[1] == cloud.FPT_API][0]
    assert post[2]["voice"] == "banmai" and post[2]["api-key"] == "KEY"


def test_missing_key_is_fatal(monkeypatch):
    from minkvoice import engines

    monkeypatch.delenv("MINKVOICE_FPT_KEY", raising=False)
    monkeypatch.setattr("minkvoice.config.get_key", lambda s: "")
    with pytest.raises(engines.TTSFatal):
        asyncio.run(engines.synthesize("xin chào", Voice(engine="fpt", voice="banmai")))


def test_parse_subtitles_srt_vtt():
    from minkvoice.subtitles import looks_like_subtitles, parse_subtitles

    srt = "1\n00:00:01,000 --> 00:00:02,500\nXin <i>chào</i>\n\n2\n00:00:03,000 --> 00:00:04,000\nDòng 1\nDòng 2\n"
    assert looks_like_subtitles(srt)
    assert parse_subtitles(srt) == [(1000, 2500, "Xin chào"), (3000, 4000, "Dòng 1 Dòng 2")]
    vtt = "WEBVTT\n\n00:01.000 --> 00:02.000\n<v Nam>Chào bạn</v>\n"
    assert parse_subtitles(vtt) == [(1000, 2000, "Nam: Chào bạn")]
    assert not looks_like_subtitles("Năm 2024 có 12 tháng.")


def test_dub_places_lines_on_timestamps(monkeypatch):
    from minkvoice import pipeline

    srt = ("1\n00:00:01,000 --> 00:00:02,000\nmột hai ba bốn năm sáu bảy tám chín mười\n\n"
           "2\n00:00:06,000 --> 00:00:07,000\nNam: câu hai\n")
    req = pipeline.TTSRequest(text=srt, voice=Voice(engine="demo", voice="beep-low"),
                              speakers=[{"name": "Nam", "engine": "demo", "voice": "beep-high"}], preview=True)
    meta = asyncio.run(pipeline.generate(req))
    c1, c2 = meta["cues"]
    assert c1["start"] == 1000 and c2["start"] == 6000 and c2["speaker"] == "Nam"
    assert c1["end"] <= 6000
    assert meta["duration_ms"] >= 7000


def test_import_docx_and_encodings():
    import io
    import zipfile

    from minkvoice.importer import extract_text

    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           '<w:p><w:r><w:t>Xin chào</w:t></w:r></w:p><w:p><w:r><w:t>Việt Nam</w:t></w:r></w:p></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    assert extract_text("a.docx", buf.getvalue()) == "Xin chào\n\nViệt Nam"
    assert extract_text("a.txt", "Tiếng Việt".encode("utf-16")) == "Tiếng Việt"
    assert extract_text("a.txt", b"\xef\xbb\xbfabc\r\nd") == "abc\nd"


def test_batch_generates_each_item_and_zip(demo_pipeline, tmp_path):
    import zipfile

    pipeline = demo_pipeline
    base = pipeline.TTSRequest(text="", voice=Voice(engine="demo", voice="beep-low"))
    srt = "1\n00:00:01,000 --> 00:00:02,500\nCâu một.\n\n2\n00:00:04,000 --> 00:00:05,000\nCâu hai.\n"
    items = [("01 Bài số 1", "Xin chào các bạn."), ("Trống", "   "), ("Phụ đề", srt)]
    steps = []
    res = asyncio.run(pipeline.generate_batch(base, items, lambda f, m: steps.append((f, m))))
    assert res["ok"] == 2 and res["failed"] == 1
    assert [r["ok"] for r in res["items"]] == [True, False, True]
    assert all(0 <= f <= 1 for f, _m in steps) and steps[-1][0] == 1.0
    assert any("[3/3]" in m for _f, m in steps)
    with zipfile.ZipFile(tmp_path / "jobs" / res["id"] / res["zip"]) as z:
        assert sorted(z.namelist()) == ["01-Bai_so_1.mp3", "01-Bai_so_1.srt", "02-Phu_de.mp3", "02-Phu_de.srt"]
    # bản lồng tiếng giữ đúng mốc thời gian của phụ đề
    dub = pipeline.get_job(res["items"][2]["id"])
    assert dub["cues"][1]["start"] == 4000
    # lịch sử chỉ hiện các bản giọng nói, không hiện thư mục ZIP
    assert len(pipeline.list_jobs()) == 2


def test_batch_keeps_only_recent_zips(demo_pipeline, tmp_path):
    pipeline = demo_pipeline
    base = pipeline.TTSRequest(text="", voice=Voice(engine="demo", voice="beep-low"))
    for i in range(pipeline.BATCH_KEEP + 2):
        asyncio.run(pipeline.generate_batch(base, [(f"Bài {i}", f"Câu số {i}.")]))
    assert len([d for d in os.listdir(tmp_path / "jobs") if d.startswith("batch-")]) == pipeline.BATCH_KEEP


# ---------------------------------------------------------------------------
# Giọng offline (Piper)
# ---------------------------------------------------------------------------
@pytest.fixture
def piper_env(tmp_path, monkeypatch):
    from minkvoice import offline
    monkeypatch.setenv("MINKVOICE_PIPER_DIR", str(tmp_path / "pp"))
    monkeypatch.setattr(offline, "build", lambda: ("http://x/piper.tgz", "piper"))
    return offline


def _fake_install(root, legacy=False):
    from minkvoice import offline
    (root / "piper").mkdir(parents=True)
    (root / "piper" / "piper").write_bytes(b"#!/bin/sh\n")
    (root / offline.HD_FILE).write_bytes(b"x")
    (root / (offline.HD_FILE + ".json")).write_text("{}")
    if legacy:  # bộ "vivos" của bản 1.4–1.5 còn sót trên máy
        (root / "vi-vivos-x-low.onnx").write_bytes(b"x")
        (root / "vi-vivos-x-low.onnx.json").write_text("{}")


def test_offline_catalog_locked_until_installed(piper_env, tmp_path):
    from minkvoice import voices
    offline = piper_env
    vs = [v for v in voices.catalog() if v["engine"] == "piper"]
    # chỉ còn 1 giọng nữ miền Bắc (bộ 24 giọng vivos đã bỏ vì đọc sai dấu)
    assert [v["id"] for v in vs] == ["piper|vais1000"]
    assert vs[0]["locked"] and vs[0]["service"] == "offline" and vs[0]["region"] == "bac"
    _fake_install(tmp_path / "pp")
    assert offline.installed()
    vs = {v["id"]: v for v in voices.catalog() if v["engine"] == "piper"}
    assert not vs["piper|vais1000"]["locked"]


def test_piper_engine_command_and_errors(piper_env, tmp_path, monkeypatch):
    import subprocess
    from minkvoice import engines
    from minkvoice.engines import TTSFatal
    offline = piper_env
    voice = Voice(engine="piper", voice="vais1000")
    with pytest.raises(TTSFatal):  # chưa tải giọng
        asyncio.run(engines.synthesize("Xin chào", voice))
    _fake_install(tmp_path / "pp")
    seen = {}

    def fake_run(cmd, input=None, **kw):
        seen["cmd"], seen["input"] = cmd, input
        out = cmd[cmd.index("-f") + 1]
        with open(out, "wb") as f:
            f.write(b"RIFF" + b"\0" * 400)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")
    monkeypatch.setattr(offline.subprocess, "run", fake_run)
    res = asyncio.run(engines.synthesize("Xin chào\ncác bạn", voice))
    assert seen["cmd"][seen["cmd"].index("-s") + 1] == "0"
    assert seen["cmd"][seen["cmd"].index("-m") + 1].endswith(offline.HD_FILE)
    assert seen["input"] == "Xin chào các bạn".encode("utf-8")  # xuống dòng được gộp: Piper coi mỗi dòng là một câu
    assert res.audio.startswith(b"RIFF") and res.needs_post
    # giọng cũ của bộ vivos (id số) -> báo rõ đã bỏ, không thử lại
    for old in ("8", "không-phải-số"):
        with pytest.raises(TTSFatal, match="sai dấu"):
            asyncio.run(engines.synthesize("a", Voice(engine="piper", voice=old)))

    monkeypatch.setattr(offline.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, b"", b"boom\n"))
    with pytest.raises(offline.OfflineError, match="boom"):
        offline.synth_wav("Xin chào")


def test_offline_extract_blocks_unsafe_archives(piper_env, tmp_path):
    import io
    import tarfile
    import zipfile
    offline = piper_env
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../escape.txt", "x")
    with pytest.raises(offline.OfflineError):
        offline._extract(str(evil), str(tmp_path / "out1"))
    assert not (tmp_path / "escape.txt").exists()

    link = tmp_path / "link.tgz"
    with tarfile.open(link, "w:gz") as t:
        info = tarfile.TarInfo("piper/x.so")
        info.type, info.linkname = tarfile.SYMTYPE, "../../etc/passwd"
        t.addfile(info)
    with pytest.raises(offline.OfflineError):
        offline._extract(str(link), str(tmp_path / "out2"))

    good = tmp_path / "good.tgz"
    with tarfile.open(good, "w:gz") as t:
        data = b"hello"
        info = tarfile.TarInfo("a/b.txt")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
        sym = tarfile.TarInfo("a/c.txt")
        sym.type, sym.linkname = tarfile.SYMTYPE, "b.txt"  # liên kết nội bộ (libx.so -> libx.so.1) vẫn cho phép
        t.addfile(sym)
    offline._extract(str(good), str(tmp_path / "out3"))
    assert (tmp_path / "out3" / "a" / "c.txt").read_text() == "hello"


def test_offline_install_and_uninstall(piper_env, tmp_path, monkeypatch):
    import io
    import json
    import tarfile
    offline = piper_env
    piper_tgz = tmp_path / "p.tgz"
    with tarfile.open(piper_tgz, "w:gz") as t:
        data = b"#!/bin/sh\n"
        info = tarfile.TarInfo("piper/piper")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))

    def fake_download(url, dest, lo, hi, progress, cancel, min_bytes):
        import shutil
        if url == offline.HD_URLS[0]:
            open(dest, "wb").write(b"onnx")
        elif url == offline.HD_URLS[1]:
            open(dest, "w", encoding="utf-8").write(json.dumps({"phoneme_id_map": {"a": [1]}}))
        else:
            shutil.copy(piper_tgz, dest)
        progress(hi, "tải")
    monkeypatch.setattr(offline, "_download", fake_download)
    calls = []
    monkeypatch.setattr(offline, "_run_piper", lambda exe, model, text, sid: calls.append((exe, sid)) or b"RIFF")
    # máy còn bộ vivos của bản cũ -> cài xong thì dọn đi
    root = tmp_path / "pp"
    root.mkdir()
    (root / "vi-vivos-x-low.onnx").write_bytes(b"x")
    assert offline.status()["models"]["vais1000"]["download_mb"] == offline.PIPER_MB + 63
    steps = []
    st = offline.install(lambda f, m: steps.append(f))
    assert st["installed"] and steps[-1] == 1.0 and calls and calls[0][1] == 0
    assert not (root / "vi-vivos-x-low.onnx").exists()
    assert st["models"]["vais1000"]["download_mb"] == 63  # đã có Piper -> chỉ còn mô hình
    assert not os.path.exists(offline.base_dir() + ".partial")
    assert not offline.uninstall()["installed"]

    # kiểm tra đọc thử hỏng -> không để lại bản cài dở
    def broken(*a):
        raise offline.OfflineError("hỏng")
    monkeypatch.setattr(offline, "_run_piper", broken)
    with pytest.raises(offline.OfflineError):
        offline.install()
    assert not offline.installed() and not os.path.exists(offline.base_dir() + ".partial")


def test_offline_install_cancel(piper_env, monkeypatch):
    import threading
    from minkvoice.audio import Cancelled
    offline = piper_env
    ev = threading.Event()
    ev.set()
    monkeypatch.setattr(offline, "_download", lambda *a: (_ for _ in ()).throw(Cancelled()))
    with pytest.raises(Cancelled):
        offline.install(cancel=ev)
    assert not os.path.exists(offline.base_dir() + ".partial")


def test_offline_hd_model_install_patch_and_routing(piper_env, tmp_path, monkeypatch):
    import json
    import subprocess
    import tarfile
    from minkvoice import engines, voices
    offline = piper_env
    # tải gói HD khi chưa có chương trình Piper -> tải cả Piper; cấu hình được bỏ ký hiệu phiên âm 2 ký tự
    piper_tgz = tmp_path / "p.tgz"
    with tarfile.open(piper_tgz, "w:gz") as t:
        import io
        data = b"#!/bin/sh\n"
        info = tarfile.TarInfo("piper/piper")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    cfg = {"phoneme_id_map": {"a": [1], "aɪ": [2], "oʊ": [3], "b": [4]}, "audio": {"sample_rate": 22050}}

    def fake_download(url, dest, lo, hi, progress, cancel, min_bytes):
        import shutil
        if url in offline.HD_URLS[:1]:
            open(dest, "wb").write(b"onnx")
        elif url == offline.HD_URLS[1]:
            open(dest, "w", encoding="utf-8").write(json.dumps(cfg))
        else:
            shutil.copy(piper_tgz, dest)
        progress(hi, "tải")
    monkeypatch.setattr(offline, "_download", fake_download)
    calls = []
    monkeypatch.setattr(offline, "_run_piper", lambda exe, model, text, sid: calls.append((model, sid)) or b"RIFF")
    steps = []
    st = offline.install(lambda f, m: steps.append(f), model="vais1000")
    assert st["models"]["vais1000"]["installed"] and st["installed"] and list(st["models"]) == ["vais1000"]
    assert steps == sorted(steps) and steps[-1] == 1.0
    assert calls[0][0].endswith("stage/" + offline.HD_FILE) or calls[0][0].endswith(offline.HD_FILE)
    patched = json.load(open(os.path.join(offline.base_dir(), offline.HD_FILE + ".json"), encoding="utf-8"))
    assert set(patched["phoneme_id_map"]) == {"a", "b"}
    vs = {v["id"]: v for v in voices.catalog() if v["engine"] == "piper"}
    assert not vs["piper|vais1000"]["locked"]
    # định tuyến engine: "vais1000" -> mô hình HD (người đọc 0)
    seen = []

    def fake_run(cmd, input=None, **kw):
        seen.append(cmd)
        open(cmd[cmd.index("-f") + 1], "wb").write(b"RIFF" + b"\0" * 400)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")
    monkeypatch.undo()
    monkeypatch.setenv("MINKVOICE_PIPER_DIR", str(tmp_path / "pp"))
    monkeypatch.setattr(offline, "build", lambda: ("http://x/piper.tgz", "piper"))
    monkeypatch.setattr(offline.subprocess, "run", fake_run)
    asyncio.run(engines.synthesize("Xin chào", Voice(engine="piper", voice="vais1000")))
    assert seen[-1][seen[-1].index("-m") + 1].endswith(offline.HD_FILE)
    # gỡ riêng gói HD -> hết mô hình thì xoá luôn Piper
    assert not offline.uninstall("vais1000")["models"]["vais1000"]["installed"]
    assert not os.path.exists(offline.base_dir())


def test_offline_uninstall_removes_legacy_vivos(piper_env, tmp_path):
    offline = piper_env
    _fake_install(tmp_path / "pp", legacy=True)
    assert offline.model_installed("vais1000")
    st = offline.uninstall("vais1000")
    assert not st["installed"] and not os.path.exists(offline.base_dir())


def test_voice_regions_match_measured_accents():
    """Vùng miền đo bằng thanh hỏi/ngã (xem voices.py): Microsoft = miền Nam, Google + offline = miền Bắc."""
    from minkvoice import voices
    free = {v["id"]: v for v in voices.FREE_VOICES}
    assert free["edge|vi-VN-HoaiMyNeural"]["region"] == "nam" and free["edge|vi-VN-NamMinhNeural"]["region"] == "nam"
    assert all(v["region"] == "nam" for v in free.values() if v["engine"] == "edge" and not v["id"].startswith("edge|en")
               and v["region"] != "khac")
    bac = [v for v in free.values() if v["region"] == "bac"]
    assert bac and all(v["engine"] == "google" for v in bac) and len(bac) >= 5
    assert "miền Bắc" not in free["edge|vi-VN-HoaiMyNeural"]["desc"]


def test_net_hint_explains_common_failures():
    from minkvoice.engines import net_hint
    assert "diệt virus" in net_hint(Exception("SSLCertVerificationError: certificate verify failed"))
    assert "đồng hồ" in net_hint(Exception("WSServerHandshakeError: 403, message='Invalid response status'"))
    assert "Internet" in net_hint(OSError("Cannot connect to host speech.platform.bing.com:443"))
