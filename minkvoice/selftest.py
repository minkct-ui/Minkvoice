"""Tự kiểm tra toàn bộ chức năng (dùng khi build bản Windows và khi người dùng gặp lỗi)."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
import threading
import time
import traceback
import urllib.request


def _step(name: str, fn, results: list) -> object:
    t0 = time.time()
    try:
        out = fn()
        results.append((name, True, f"{time.time() - t0:.1f}s"))
        print(f"  [OK]  {name} ({time.time() - t0:.1f}s)", flush=True)
        return out
    except Exception as exc:  # noqa: BLE001
        results.append((name, False, str(exc)))
        print(f"  [LỖI] {name}: {exc}", flush=True)
        traceback.print_exc()
        return None


def run_selftest(online: bool = False) -> int:
    os.environ["MINKVOICE_FAKE"] = "1"
    from . import __version__, audio, pipeline
    from .normalize import normalize
    from .script import Voice
    from .video import SubStyle, merge_into_video, video_from_image

    print(f"MinkVoice {__version__} — tự kiểm tra", flush=True)
    results: list = []
    _step("Tìm ffmpeg", lambda: print("        ", audio.ffmpeg_bin()), results)
    _step("Bộ mã hoá video", lambda: print("        ", audio.video_encoder()), results)

    def norm():
        out = normalize("Giá 2.490.000đ ngày 15/8 lúc 14h30 tại TP.HCM")
        assert "hai triệu bốn trăm chín mươi nghìn đồng" in out, out
    _step("Chuẩn hoá tiếng Việt", norm, results)

    text = "Xin chào các bạn.\n\nNữ: Hôm nay là 15/8. [ngắt 0.5s]\nNam: Giá chỉ 99.000đ thôi!"
    speakers = [{"name": "Nữ", "engine": "demo", "voice": "beep-high"}, {"name": "Nam", "engine": "demo", "voice": "beep-low"}]

    def tts_demo():
        req = pipeline.TTSRequest(text=text, voice=Voice(engine="demo", voice="beep-low"), speakers=speakers,
                                  split_files=True)
        meta = asyncio.run(pipeline.generate(req))
        assert meta["duration_ms"] > 1000 and len(meta["cues"]) == 3, meta["cues"]
        return meta
    meta = _step("Tạo giọng (demo) + phụ đề + tách đoạn", tts_demo, results)

    def fx_all():
        src = audio.run_ffmpeg(["-f", "lavfi", "-i", "sine=f=200:d=1:sample_rate=24000", "-ac", "1", "-f", "wav", "pipe:1"])
        for fx in audio.FX:
            assert audio.pcm_ms(audio.decode_to_pcm(src, audio.fx_filters(fx) or None)) > 900, fx
        print(f"         {len(audio.FX)} hiệu ứng giọng OK")
    _step("Hiệu ứng giọng nhân vật (trẻ em, người già, robot…)", fx_all, results)

    def voices_lib():
        from . import voices
        cat = voices.catalog()
        free = [v for v in cat if not v["locked"]]
        print(f"         {len(cat)} giọng trong thư viện, {len(free)} dùng ngay")
        assert len(cat) >= 60
    _step("Thư viện giọng", voices_lib, results)

    def dub():
        srt = ("1\n00:00:00,500 --> 00:00:01,500\nXin chào các bạn, đây là câu thoại khá dài cần đọc nhanh\n\n"
               "2\n00:00:04,000 --> 00:00:05,000\nCâu thứ hai.\n")
        m = asyncio.run(pipeline.generate(pipeline.TTSRequest(text=srt, voice=Voice(engine="demo", voice="beep-low"),
                                                              preview=True)))
        assert [c["start"] for c in m["cues"]] == [500, 4000], m["cues"]
    _step("Lồng tiếng theo phụ đề SRT", dub, results)

    def batch():
        base = pipeline.TTSRequest(text="", voice=Voice(engine="demo", voice="beep-high"))
        r = asyncio.run(pipeline.generate_batch(base, [("Bài 1", "Xin chào."), ("Bài 2", "Tạm biệt.")]))
        assert r["ok"] == 2 and os.path.getsize(os.path.join(pipeline.job_dir(r["id"]), r["zip"])) > 0
        for it in r["items"]:
            shutil.rmtree(pipeline.job_dir(it["id"]), ignore_errors=True)
        shutil.rmtree(pipeline.job_dir(r["id"]), ignore_errors=True)
        print(f"         {r['ok']} file + ZIP")
    _step("Tạo hàng loạt (nhiều file + ZIP)", batch, results)

    def piper():
        from . import offline
        if not offline.installed():
            print("         chưa tải giọng offline (Cài đặt → Giọng offline) — bỏ qua")
            return
        req = pipeline.TTSRequest(text="Xin chào các bạn, đây là giọng nữ miền Bắc offline.",
                                  voice=Voice(engine="piper", voice="vais1000"), preview=True)
        m = asyncio.run(pipeline.generate(req))
        assert m["duration_ms"] > 1000, m["duration_ms"]
        print(f"         đọc offline {m['duration_ms']} ms")
    _step("Giọng offline Piper", piper, results)

    if online:
        def tts_online():
            req = pipeline.TTSRequest(text="Xin chào, đây là giọng đọc thử của MinkVoice. Hôm nay là ngày 15/8.",
                                      voice=Voice(engine="edge", voice="vi-VN-HoaiMyNeural"), title="selftest-online")
            m = asyncio.run(pipeline.generate(req))
            assert m["duration_ms"] > 2000, m["duration_ms"]
            print("         thời lượng", m["duration_ms"], "ms; phụ đề:", json.dumps(m["cues"], ensure_ascii=False))
            req2 = pipeline.TTSRequest(text="Nam: Chào em.\nNữ: Chào anh, rất vui được gặp anh.",
                                       voice=Voice(engine="edge", voice="vi-VN-HoaiMyNeural"),
                                       speakers=[{"name": "Nam", "engine": "edge", "voice": "vi-VN-NamMinhNeural"},
                                                 {"name": "Nữ", "engine": "edge", "voice": "vi-VN-HoaiMyNeural"}])
            m2 = asyncio.run(pipeline.generate(req2))
            assert len(m2["cues"]) == 2
            return m
        _step("Giọng đọc thật Microsoft Edge (cần mạng)", tts_online, results)

        def google_online():
            req = pipeline.TTSRequest(text="Xin chào, đây là giọng nữ miền Bắc.", voice=Voice(engine="google", voice="vi"),
                                      preview=True)
            m = asyncio.run(pipeline.generate(req))
            assert m["duration_ms"] > 1000, m["duration_ms"]
            print("         thời lượng", m["duration_ms"], "ms")
        _step("Giọng đọc thật Google miền Bắc (cần mạng)", google_online, results)

    if meta:
        work = tempfile.mkdtemp(prefix="mv-selftest-")
        try:
            shutil.copy(os.path.join(pipeline.job_dir(meta["id"]), meta["files"]["audio"]), os.path.join(work, "voice.mp3"))
            audio.run_ffmpeg(["-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=3", "-f", "lavfi",
                              "-i", "sine=frequency=220:duration=3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                              "-c:a", "aac", "-shortest", "in.mp4"], cwd=work)
            prog: list[float] = []
            _step("Ghép giọng vào video + phụ đề in chữ", lambda: merge_into_video(
                work, "in.mp4", "voice.mp3", meta["cues"], "out1.mp4", progress=prog.append), results)
            _step("Ghép video giữ nguyên hình (nhanh)", lambda: merge_into_video(
                work, "in.mp4", "voice.mp3", meta["cues"], "out2.mp4", style=SubStyle(mode="soft"), fit="cut"), results)
            _step("Video từ màu nền 9:16", lambda: video_from_image(
                work, "voice.mp3", meta["cues"], "out3.mp4"), results)
            audio.run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=640x480", "-frames:v", "1", "img.png"], cwd=work)
            _step("Video từ ảnh 16:9 + zoom", lambda: video_from_image(
                work, "voice.mp3", meta["cues"], "out4.mp4", image_name="img.png", aspect="16:9"), results)

            def check_outputs():
                for n in ("out1.mp4", "out2.mp4", "out3.mp4", "out4.mp4"):
                    info = audio.probe(os.path.join(work, n))
                    assert info["has_video"] and info["has_audio"] and info["duration"] > 1, (n, info)
                assert prog and prog[-1] > 0.5, prog
            _step("Kiểm tra video xuất ra", check_outputs, results)

            def cancel_test():
                ev = threading.Event()
                threading.Timer(0.3, ev.set).start()
                try:
                    video_from_image(work, "voice.mp3", meta["cues"], "out5.mp4", image_name="img.png", cancel=ev)
                except audio.Cancelled:
                    return
                raise AssertionError("không huỷ được")
            _step("Huỷ giữa chừng", cancel_test, results)
        finally:
            shutil.rmtree(work, ignore_errors=True)
            shutil.rmtree(pipeline.job_dir(meta["id"]), ignore_errors=True)

    def server_test():
        from .server import _make_server, _port_free

        port = next(p for p in range(8790, 8890) if _port_free("127.0.0.1", p))
        srv = _make_server("127.0.0.1", port)
        th = threading.Thread(target=srv.run, daemon=True)
        th.start()
        for _ in range(100):
            if srv.started:
                break
            time.sleep(0.1)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            html = opener.open(f"http://127.0.0.1:{port}/", timeout=5).read().decode("utf-8")
            assert "MinkVoice" in html
            js = opener.open(f"http://127.0.0.1:{port}/static/app.js", timeout=5).read()
            assert len(js) > 1000
            voices = json.load(opener.open(f"http://127.0.0.1:{port}/api/voices", timeout=5))
            assert any(e["id"] == "edge" for e in voices["engines"])
        finally:
            srv.should_exit = True
            th.join(timeout=5)
    _step("Máy chủ giao diện", server_test, results)

    failed = [r for r in results if not r[1]]
    print(f"\nKết quả: {len(results) - len(failed)}/{len(results)} bước đạt.", flush=True)
    return 1 if failed else 0
