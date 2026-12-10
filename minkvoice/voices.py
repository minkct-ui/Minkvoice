"""Thư viện giọng đọc: mọi giọng (miễn phí, cần key, giọng nhân vật) kèm thông tin
giới tính / độ tuổi / vùng miền để lọc trong giao diện.

Mỗi mục có `id` duy nhất. Giọng gốc dùng id "engine|voice"; giọng nhân vật
(dựng từ giọng gốc + tốc độ + cao độ + hiệu ứng) dùng id "p|tên".
"""

from __future__ import annotations

import logging
import threading
import time

from . import cloud, config, offline
from .audio import FX
from .engines import ESPEAK_VOICES, available_engines

log = logging.getLogger("minkvoice.voices")

AGE = {"tre_em": "Trẻ em", "thanh_nien": "Thanh niên", "trung_nien": "Trung niên", "cao_tuoi": "Cao tuổi"}
REGION = {"bac": "Miền Bắc", "trung": "Miền Trung", "nam": "Miền Nam", "khac": "Giọng nước ngoài"}


def _v(id, name, engine, voice, gender, age, region="bac", *, group, rate=0, pitch=0, fx="", stars=4,
       desc="", tier="free", service="", tags=()):
    return {"id": id, "name": name, "engine": engine, "voice": voice, "rate": rate, "pitch": pitch, "fx": fx,
            "gender": gender, "age": age, "region": region, "group": group, "stars": stars, "desc": desc,
            "tier": tier, "service": service, "tags": list(tags)}


HM, NM = "vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"
G_EDGE = "Microsoft Edge — miễn phí"
G_CHAR = "Giọng nhân vật — miễn phí"
G_FUN = "Giọng hiệu ứng vui — miễn phí"
G_ML = "Giọng đa ngôn ngữ — thử nghiệm"
G_BAC = "Giọng miền Bắc — miễn phí (Google)"

FREE_VOICES = [
    _v(f"edge|{HM}", "Hoài My", "edge", HM, "nu", "thanh_nien", group=G_EDGE, stars=5,
       desc="Nữ, giọng miền Nam, tự nhiên, rõ ràng — hợp mọi loại video", tags=["khuyên dùng"]),
    _v(f"edge|{NM}", "Nam Minh", "edge", NM, "nam", "thanh_nien", group=G_EDGE, stars=5,
       desc="Nam, giọng miền Nam, chắc giọng — hợp review, tin tức, thuyết minh", tags=["khuyên dùng"]),
    # --- giọng nhân vật dựng từ 2 giọng gốc ---
    _v("p|thieu-nu", "Thiếu nữ trong trẻo", "edge", HM, "nu", "thanh_nien", group=G_CHAR, rate=6, pitch=12,
       fx="trong_treo", desc="Tươi sáng, trẻ trung — vlog, mỹ phẩm, TikTok"),
    _v("p|be-gai", "Bé gái", "edge", HM, "nu", "tre_em", group=G_CHAR, rate=4, pitch=18, fx="tre_em",
       desc="Giọng em bé — truyện thiếu nhi, hoạt hình"),
    _v("p|be-trai", "Bé trai", "edge", NM, "nam", "tre_em", group=G_CHAR, rate=4, pitch=28, fx="tre_em",
       desc="Giọng cậu bé — truyện thiếu nhi, quảng cáo đồ chơi"),
    _v("p|co-giao", "Cô giáo dịu dàng", "edge", HM, "nu", "trung_nien", group=G_CHAR, rate=-10, pitch=-2,
       desc="Chậm rãi, dễ nghe — bài giảng, hướng dẫn"),
    _v("p|mc-nu", "MC nữ năng động", "edge", HM, "nu", "thanh_nien", group=G_CHAR, rate=12, pitch=4,
       fx="phat_thanh", desc="Nhanh, rộn ràng — quảng cáo, giới thiệu sản phẩm"),
    _v("p|me-am-ap", "Người mẹ ấm áp", "edge", HM, "nu", "trung_nien", group=G_CHAR, rate=-6, pitch=-8,
       fx="tram_am", desc="Trầm ấm, tình cảm — kể chuyện gia đình"),
    _v("p|ba-cu", "Bà cụ kể chuyện", "edge", HM, "nu", "cao_tuoi", group=G_CHAR, rate=-18, pitch=-14, fx="gia",
       desc="Giọng bà, hơi run — truyện cổ tích, hồi ký"),
    _v("p|thanh-nien", "Chàng trai sôi nổi", "edge", NM, "nam", "thanh_nien", group=G_CHAR, rate=10, pitch=6,
       fx="trong_treo", desc="Trẻ, nhiều năng lượng — game, thể thao, vlog"),
    _v("p|mc-nam", "MC nam quảng cáo", "edge", NM, "nam", "thanh_nien", group=G_CHAR, rate=12, pitch=2,
       fx="phat_thanh", desc="Dứt khoát, rõ tiếng — quảng cáo, khai trương"),
    _v("p|thuyet-minh", "Thuyết minh phim", "edge", NM, "nam", "trung_nien", group=G_CHAR, rate=8, pitch=-4,
       fx="phat_thanh", desc="Đều, cuốn — review/tóm tắt phim"),
    _v("p|chu-tram-am", "Chú trung niên trầm ấm", "edge", NM, "nam", "trung_nien", group=G_CHAR, rate=-5,
       pitch=-8, fx="tram_am", desc="Điềm đạm — tài liệu, podcast"),
    _v("p|ke-chuyen", "Người kể chuyện đêm khuya", "edge", NM, "nam", "trung_nien", group=G_CHAR, rate=-10,
       pitch=-12, fx="rat_tram", desc="Rất trầm, chậm — audio truyện, radio đêm"),
    _v("p|ong-cu", "Ông cụ", "edge", NM, "nam", "cao_tuoi", group=G_CHAR, rate=-18, pitch=-10, fx="gia",
       desc="Giọng ông, chậm và run nhẹ — truyện xưa, nhân vật lớn tuổi"),
    _v("p|ba-ngoai", "Bà ngoại hiền hậu", "edge", HM, "nu", "cao_tuoi", group=G_CHAR, rate=-12, pitch=-10, fx="gia",
       desc="Ấm áp, chậm rãi — lời bà kể, video gia đình"),
    _v("p|cu-ong", "Cụ ông trầm khàn", "edge", NM, "nam", "cao_tuoi", group=G_CHAR, rate=-22, pitch=-16, fx="gia",
       desc="Rất chậm, trầm — nhân vật cụ già, phim xưa"),
    _v("p|em-be", "Em bé tập nói", "edge", HM, "nu", "tre_em", group=G_CHAR, rate=-8, pitch=25, fx="tre_em",
       desc="Bé xíu, ngây ngô — video em bé, thiếu nhi"),
    _v("p|cau-be", "Cậu bé tinh nghịch", "edge", NM, "nam", "tre_em", group=G_CHAR, rate=10, pitch=32, fx="tre_em",
       desc="Nhanh nhảu, lém lỉnh — hoạt hình, quảng cáo"),
    _v("p|nu-sinh", "Nữ sinh", "edge", HM, "nu", "thanh_nien", group=G_CHAR, rate=4, pitch=16, fx="trong_treo",
       desc="Tuổi học trò — vlog học tập, truyện học đường"),
    _v("p|ban-hang", "Chị bán hàng livestream", "edge", HM, "nu", "trung_nien", group=G_CHAR, rate=18, pitch=6,
       fx="phat_thanh", desc="Nhanh, chốt đơn — livestream, quảng cáo bán hàng"),
    _v("p|chuyen-gia", "Chuyên gia / bác sĩ", "edge", NM, "nam", "trung_nien", group=G_CHAR, rate=-4, pitch=-2,
       fx="phat_thanh", desc="Điềm tĩnh, đáng tin — y tế, giáo dục, tài chính"),
    # --- hiệu ứng vui ---
    _v("p|loa-phuong", "Loa phường", "edge", HM, "nu", "trung_nien", group=G_FUN, rate=-4, fx="loa_phuong",
       desc="Thông báo kiểu loa phường — video hài, meme"),
    _v("p|radio", "Phát thanh radio cũ", "edge", NM, "nam", "trung_nien", group=G_FUN, fx="radio",
       desc="Âm sắc radio xưa"),
    _v("p|dien-thoai", "Nói qua điện thoại", "edge", HM, "nu", "thanh_nien", group=G_FUN, fx="dien_thoai",
       desc="Như đang gọi điện — tiểu phẩm, kịch"),
    _v("p|robot", "Người máy", "edge", NM, "nam", "thanh_nien", group=G_FUN, rate=-5, fx="robot",
       desc="Giọng robot — công nghệ, khoa học viễn tưởng"),
    _v("p|soc-chuot", "Sóc chuột hoạt hình", "edge", HM, "nu", "tre_em", group=G_FUN, rate=5, fx="soc_chuot",
       desc="Cao, lém lỉnh — hoạt hình, video vui"),
    _v("p|quai-vat", "Quái vật / phản diện", "edge", NM, "nam", "trung_nien", group=G_FUN, rate=-8,
       fx="quai_vat", desc="Trầm, đáng sợ — game, kinh dị"),
    _v("p|ma-quai", "Kể chuyện ma", "edge", NM, "nam", "trung_nien", group=G_FUN, rate=-12, pitch=-6,
       fx="ma_quai", desc="Vang vọng, rùng rợn — truyện ma"),
    _v("p|thi-tham", "Thì thầm (ASMR)", "edge", HM, "nu", "thanh_nien", group=G_FUN, rate=-10, fx="thi_tham",
       desc="Thì thầm nhẹ — ASMR, bí mật"),
    _v("p|hang-dong", "Tiếng vọng hang động", "edge", NM, "nam", "trung_nien", group=G_FUN, fx="hang_dong",
       desc="Vang xa — phim tài liệu, phiêu lưu"),
]

# Giọng neural đa ngôn ngữ của Microsoft: đọc được tiếng Việt nhưng có chút âm sắc nước ngoài.
_ML = [
    ("en-US-AvaMultilingualNeural", "Ava", "nu"), ("en-US-EmmaMultilingualNeural", "Emma", "nu"),
    ("en-US-AndrewMultilingualNeural", "Andrew", "nam"), ("en-US-BrianMultilingualNeural", "Brian", "nam"),
    ("en-AU-WilliamMultilingualNeural", "William", "nam"), ("fr-FR-VivienneMultilingualNeural", "Vivienne", "nu"),
    ("fr-FR-RemyMultilingualNeural", "Rémy", "nam"), ("de-DE-SeraphinaMultilingualNeural", "Seraphina", "nu"),
    ("de-DE-FlorianMultilingualNeural", "Florian", "nam"), ("it-IT-GiuseppeMultilingualNeural", "Giuseppe", "nam"),
    ("ko-KR-HyunsuMultilingualNeural", "Hyunsu", "nam"), ("pt-BR-ThalitaMultilingualNeural", "Thalita", "nu"),
]
FREE_VOICES += [
    _v(f"edge|{vid}", f"{name} (Tây nói tiếng Việt)", "edge", vid, g, "thanh_nien", "khac", group=G_ML, stars=2,
       desc="Giọng nước ngoài nói tiếng Việt — hợp vai người nước ngoài, video vui")
    for vid, name, g in _ML
]
# Vùng miền đã kiểm tra bằng đo cao độ thanh hỏi / ngã (12/2026): miền Bắc đọc hỏi đi xuống, ngã vút lên cao;
# miền Nam đọc hỏi và ngã giống nhau (uốn lên). Hai giọng Microsoft (Hoài My, Nam Minh) đọc hỏi uốn lên -> miền Nam,
# đúng như chủ dự án nghe thấy. Giọng Google đọc chuẩn Bắc. Mọi giọng nhân vật ở trên dựng từ 2 giọng Microsoft -> miền Nam.
for _x in FREE_VOICES:
    if _x["engine"] == "edge" and _x["region"] == "bac":
        _x["region"] = "nam"

# Giọng miền Bắc miễn phí: dựng từ giọng Google (nữ, chuẩn Bắc). Tốc độ / cao độ / hiệu ứng chỉnh tại máy bằng ffmpeg.
FREE_VOICES += [
    _v("google|vi", "Nữ miền Bắc (Google)", "google", "vi", "nu", "thanh_nien", group=G_BAC, stars=4,
       desc="Giọng nữ chuẩn Hà Nội quen thuộc, đọc rõ từng dấu — tin tức, hướng dẫn, bài giảng",
       tags=["khuyên dùng", "miền Bắc"]),
    _v("google|vi-slow", "Nữ miền Bắc đọc chậm", "google", "vi-slow", "nu", "thanh_nien", group=G_BAC, stars=3,
       desc="Đọc chậm, rõ ràng — học tiếng Việt, người lớn tuổi nghe"),
    _v("p|bac-tin-tuc", "Phát thanh viên miền Bắc", "google", "vi", "nu", "trung_nien", group=G_BAC, stars=3, rate=8,
       fx="phat_thanh", desc="Nhanh, đều, rõ tiếng — bản tin, thông báo"),
    _v("p|bac-co-giao", "Cô giáo miền Bắc", "google", "vi", "nu", "trung_nien", group=G_BAC, stars=3, rate=-8,
       pitch=-6, fx="tram_am", desc="Chậm rãi, ấm — bài giảng, truyện cho bé"),
    _v("p|bac-be-gai", "Bé gái miền Bắc", "google", "vi", "nu", "tre_em", group=G_BAC, stars=3, rate=4, pitch=18,
       fx="tre_em", desc="Giọng em bé — truyện thiếu nhi, hoạt hình"),
    _v("p|bac-ba-cu", "Bà cụ miền Bắc", "google", "vi", "nu", "cao_tuoi", group=G_BAC, stars=3, rate=-15,
       pitch=-12, fx="gia", desc="Giọng bà, chậm và run nhẹ — truyện cổ tích, chuyện xưa"),
    _v("p|bac-loa-phuong", "Loa phường Hà Nội", "google", "vi", "nu", "trung_nien", group=G_BAC, stars=3, rate=-4,
       fx="loa_phuong", desc="Thông báo kiểu loa phường — video hài, meme"),
]

# ---------------------------------------------------------------------------
# Giọng cần API key
# ---------------------------------------------------------------------------
G_FPT = "FPT.AI — giọng 3 miền (cần API key)"
FPT_VOICES = [
    ("banmai", "Ban Mai", "nu", "bac"), ("thuminh", "Thu Minh", "nu", "bac"), ("leminh", "Lê Minh", "nam", "bac"),
    ("myan", "Mỹ An", "nu", "trung"), ("ngoclam", "Ngọc Lam", "nu", "trung"), ("giahuy", "Gia Huy", "nam", "trung"),
    ("lannhi", "Lan Nhi", "nu", "nam"), ("linhsan", "Linh San", "nu", "nam"), ("minhquang", "Minh Quang", "nam", "nam"),
]

G_GCP = "Google Cloud — chất lượng cao (cần API key)"
# Danh sách dự phòng khi chưa tải được danh sách thật (có key sẽ lấy danh sách mới nhất từ Google)
_CHIRP = {
    "Achernar": "nu", "Achird": "nam", "Algenib": "nam", "Algieba": "nam", "Alnilam": "nam", "Aoede": "nu",
    "Autonoe": "nu", "Callirrhoe": "nu", "Charon": "nam", "Despina": "nu", "Enceladus": "nam", "Erinome": "nu",
    "Fenrir": "nam", "Gacrux": "nu", "Iapetus": "nam", "Kore": "nu", "Laomedeia": "nu", "Leda": "nu",
    "Orus": "nam", "Puck": "nam", "Pulcherrima": "nu", "Rasalgethi": "nam", "Sadachbia": "nam",
    "Sadaltager": "nam", "Schedar": "nam", "Sulafat": "nu", "Umbriel": "nam", "Vindemiatrix": "nu",
    "Zephyr": "nu", "Zubenelgenubi": "nam",
}
GCP_FALLBACK = (
    [{"id": f"vi-VN-Chirp3-HD-{n}", "gender": "FEMALE" if g == "nu" else "MALE"} for n, g in _CHIRP.items()]
    + [{"id": f"vi-VN-Neural2-{x}", "gender": g} for x, g in (("A", "FEMALE"), ("D", "MALE"))]
    + [{"id": f"vi-VN-Wavenet-{x}", "gender": g} for x, g in (("A", "FEMALE"), ("B", "MALE"), ("C", "FEMALE"), ("D", "MALE"))]
    + [{"id": f"vi-VN-Standard-{x}", "gender": g} for x, g in (("A", "FEMALE"), ("B", "MALE"), ("C", "FEMALE"), ("D", "MALE"))]
)

G_ELEVEN = "ElevenLabs — kho giọng quốc tế (cần API key)"

_lists: dict[str, tuple[float, list]] = {}
_list_lock = threading.Lock()


def _cached_list(service: str, key: str, fetch) -> list | None:
    """Danh sách giọng từ dịch vụ, nhớ 1 giờ (không gọi mạng mỗi lần mở app)."""
    with _list_lock:
        hit = _lists.get(service)
        if hit and hit[0] > time.time() and hit[1] is not None:
            return hit[1]
    try:
        data = fetch(key)
    except Exception as exc:  # mạng lỗi / key sai -> dùng danh sách dự phòng
        log.warning("Không tải được danh sách giọng %s: %s", service, exc)
        data = None
    with _list_lock:
        _lists[service] = (time.time() + (3600 if data is not None else 120), data)
    return data


def clear_cache() -> None:
    with _list_lock:
        _lists.clear()


def _gcp_entry(v: dict, locked: bool) -> dict:
    name = v["id"]
    kind = name.split("-")[2] if name.count("-") >= 3 else "Google"
    short = name.split("-")[-1]
    stars = {"Chirp3": 5, "Chirp": 5, "Neural2": 4, "Wavenet": 4, "Studio": 5}.get(kind, 3)
    gender = "nu" if v.get("gender") == "FEMALE" else "nam"
    label = {"Chirp3": "Chirp 3 HD", "Neural2": "Neural2", "Wavenet": "WaveNet", "Standard": "Standard"}.get(kind, kind)
    return _v(f"gcloud|{name}", f"{short} · {label}", "gcloud", name, gender, "thanh_nien", "bac", group=G_GCP,
              stars=stars, tier="key", service="google",
              desc=("Giọng AI thế hệ mới, rất tự nhiên" if stars == 5 else "Giọng Google Cloud tiếng Việt")
              + ("" if not locked else " — nhập API key Google để dùng"))


def _eleven_entry(v: dict) -> dict:
    age = v.get("age", "")
    desc = v.get("desc", "")
    if any(w in desc.lower() for w in ("child", "kid", "girl", "boy")) and "young" in age:
        a = "tre_em"
    else:
        a = {"young": "thanh_nien", "middle_aged": "trung_nien", "middle-aged": "trung_nien",
             "old": "cao_tuoi"}.get(age, "thanh_nien")
    g = "nu" if v.get("gender") == "female" else "nam"
    mine = v.get("category") in ("cloned", "generated", "professional")
    return _v(f"eleven|{v['id']}", v["name"], "eleven", v["id"], g, a, "khac", group=G_ELEVEN, stars=4,
              tier="key", service="elevenlabs",
              desc=("Giọng của bạn · " if mine else "") + (desc or "Giọng ElevenLabs đọc tiếng Việt"))


G_OFFLINE = "Giọng offline (không cần Internet — tải một lần)"


def _offline_voices() -> list[dict]:
    """Giọng Piper: 1 giọng nữ miền Bắc. Khoá cho tới khi người dùng tải về."""
    if not offline.build():
        return []
    out = []
    hd = _v("piper|vais1000", "Nữ miền Bắc offline", "piper", "vais1000", "nu", "thanh_nien", "bac", group=G_OFFLINE,
            stars=3, tier="offline", service="offline",
            desc="Chạy hoàn toàn trên máy, không cần mạng; đọc đủ dấu, âm thanh 22 kHz. Tải một lần khoảng 85 MB",
            tags=["offline", "miền Bắc"])
    hd["locked"] = not offline.model_installed("vais1000")
    out.append(hd)
    return out


def catalog() -> list[dict]:
    engines = {e["id"] for e in available_engines()}
    out = [dict(v) for v in FREE_VOICES if v["engine"] in engines]

    fpt_key = config.get_key("fpt")
    out += [_v(f"fpt|{vid}", name, "fpt", vid, g, "thanh_nien", region, group=G_FPT, stars=5, tier="key",
               service="fpt", desc=f"Giọng Việt bản xứ {REGION[region].lower()} — rất tự nhiên")
            for vid, name, g, region in FPT_VOICES]
    for v in out[-len(FPT_VOICES):]:
        v["locked"] = not fpt_key

    gkey = config.get_key("google")
    glist = _cached_list("google", gkey, cloud.google_voices) if gkey else None
    for v in (glist or GCP_FALLBACK):
        e = _gcp_entry(v, not gkey)
        e["locked"] = not gkey
        out.append(e)

    ekey = config.get_key("elevenlabs")
    elist = _cached_list("elevenlabs", ekey, cloud.eleven_voices) if ekey else None
    if elist:
        out += [_eleven_entry(v) for v in elist]
    else:
        e = _v("eleven|_", "Kho giọng ElevenLabs", "eleven", "", "nu", "thanh_nien", "khac", group=G_ELEVEN,
               stars=4, tier="key", service="elevenlabs",
               desc="Hàng nghìn giọng (già, trẻ, trẻ em) + giọng nhân bản của bạn — nhập API key để tải danh sách")
        e["locked"] = True
        out.append(e)

    out += _offline_voices()

    if "espeak" in engines:
        out += [_v(f"espeak|{x['id']}", x["name"], "espeak", x["id"], "nam", "thanh_nien", group="Offline",
                   stars=1, tier="offline", desc="Không cần Internet, giọng máy") for x in ESPEAK_VOICES]
    if "demo" in engines:
        out += [_v("demo|beep-low", "Demo trầm", "demo", "beep-low", "nam", "thanh_nien", group="Demo", stars=1,
                   tier="demo", desc="Âm báo thử nghiệm"),
                _v("demo|beep-high", "Demo cao", "demo", "beep-high", "nu", "thanh_nien", group="Demo", stars=1,
                   tier="demo", desc="Âm báo thử nghiệm")]
    for v in out:
        v.setdefault("locked", False)
    return out


def fx_list() -> list[dict]:
    return [{"id": k, "name": v[0]} for k, v in FX.items()]
