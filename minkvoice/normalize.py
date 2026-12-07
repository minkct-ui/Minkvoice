"""Chuẩn hoá văn bản tiếng Việt trước khi đọc.

Đổi số, ngày tháng, giờ, tiền tệ, đơn vị, phần trăm và các chữ viết tắt
thành chữ, để giọng đọc phát âm đúng và tự nhiên.
"""

from __future__ import annotations

import re
from typing import Iterable

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _read_triple(value: int, padded: bool) -> str:
    """Đọc một nhóm 3 chữ số (0-999).

    padded=True khi phía trước đã có nhóm lớn hơn (nghìn, triệu...), lúc đó
    cần đọc đủ "không trăm", "linh".
    """
    hundreds, rest = divmod(value, 100)
    tens, units = divmod(rest, 10)
    words: list[str] = []
    if hundreds or padded:
        words.append(f"{DIGITS[hundreds]} trăm")
    if tens == 0:
        if units:
            if hundreds or padded:
                words.append("linh")
            words.append(DIGITS[units])
    elif tens == 1:
        words.append("mười")
        if units == 5:
            words.append("lăm")
        elif units:
            words.append(DIGITS[units])
    else:
        words.append(f"{DIGITS[tens]} mươi")
        if units == 1:
            words.append("mốt")
        elif units == 4:
            words.append("tư")
        elif units == 5:
            words.append("lăm")
        elif units:
            words.append(DIGITS[units])
    return " ".join(words)


def _read_below_billion(n: int, started: bool) -> str:
    millions, rest = divmod(n, 1_000_000)
    thousands, hundreds = divmod(rest, 1000)
    parts: list[str] = []
    for value, unit in ((millions, "triệu"), (thousands, "nghìn"), (hundreds, "")):
        if value == 0:
            continue
        text = _read_triple(value, padded=started)
        parts.append(f"{text} {unit}".strip())
        started = True
    return " ".join(parts)


def read_number(n: int) -> str:
    """Đọc số nguyên thành chữ tiếng Việt. Ví dụ 2024 -> hai nghìn không trăm hai mươi tư."""
    if n < 0:
        return "âm " + read_number(-n)
    if n == 0:
        return "không"
    if n >= 1_000_000_000:
        high, low = divmod(n, 1_000_000_000)
        text = read_number(high) + " tỷ"
        if low:
            text += " " + _read_below_billion(low, started=True)
        return text
    return _read_below_billion(n, started=False)


def read_digits(s: str) -> str:
    """Đọc từng chữ số (số điện thoại, mã số...)."""
    return " ".join(DIGITS[int(c)] for c in s if c.isdigit())


def read_decimal(int_part: str, frac_part: str) -> str:
    left = read_number(int(int_part)) if int_part else "không"
    frac = frac_part.rstrip("0") or "0"
    if frac.startswith("0") or len(frac) > 3:
        right = read_digits(frac)
    else:
        right = read_number(int(frac))
    return f"{left} phẩy {right}"


def _after_word(m: re.Match, word: str) -> bool:
    """True nếu ngay trước vị trí khớp là từ `word` (ví dụ đã có chữ "ngày")."""
    return re.search(rf"\b{word}\s*$", m.string[: m.start()][-12:], re.IGNORECASE) is not None


def _month_word(m: int) -> str:
    return "tư" if m == 4 else read_number(m)


# ---------------------------------------------------------------------------
# Từ điển viết tắt mặc định (khớp nguyên từ, phân biệt hoa thường)
# ---------------------------------------------------------------------------
ABBREVIATIONS: dict[str, str] = {
    "TP.HCM": "thành phố Hồ Chí Minh",
    "TP HCM": "thành phố Hồ Chí Minh",
    "TPHCM": "thành phố Hồ Chí Minh",
    "Tp.HCM": "thành phố Hồ Chí Minh",
    "HCM": "Hồ Chí Minh",
    "TP.": "thành phố",
    "Tp.": "thành phố",
    "v.v.": "vân vân.",
    "v.v": "vân vân",
    "UBND": "ủy ban nhân dân",
    "HĐND": "hội đồng nhân dân",
    "THPT": "trung học phổ thông",
    "THCS": "trung học cơ sở",
    "ĐH": "đại học",
    "CSGT": "cảnh sát giao thông",
    "CNTT": "công nghệ thông tin",
    "BHXH": "bảo hiểm xã hội",
    "BHYT": "bảo hiểm y tế",
    "GDP": "gi đi pi",
    "PGS.TS": "phó giáo sư tiến sĩ",
    "PGS.": "phó giáo sư",
    "GS.": "giáo sư",
    "TS.": "tiến sĩ",
    "ThS.": "thạc sĩ",
    "BS.": "bác sĩ",
    "Q.": "quận",
    "P.": "phường",
    "VN": "Việt Nam",
    "VNĐ": "việt nam đồng",
    "USD": "đô la mỹ",
    "AI": "ây ai",
    "CEO": "xi i âu",
    "OK": "ô kê",
    "ok": "ô kê",
    "MC": "em xi",
    "KOL": "kây âu eo",
    "FB": "phây búc",
}

UNITS: dict[str, str] = {
    "km/h": "ki lô mét trên giờ",
    "km²": "ki lô mét vuông",
    "km2": "ki lô mét vuông",
    "m²": "mét vuông",
    "m2": "mét vuông",
    "m³": "mét khối",
    "m3": "mét khối",
    "km": "ki lô mét",
    "cm": "xen ti mét",
    "mm": "mi li mét",
    "m": "mét",
    "kg": "ki lô gam",
    "mg": "mi li gam",
    "g": "gam",
    "ml": "mi li lít",
    "l": "lít",
    "ha": "héc ta",
    "°C": "độ xê",
    "°F": "độ ép",
    "độ C": "độ xê",
    "GB": "ghi ga bai",
    "MB": "mê ga bai",
    "TB": "tê ra bai",
    "Hz": "héc",
    "kW": "ki lô oát",
    "W": "oát",
    "h": "giờ",
    "ph": "phút",
    "s": "giây",
}

CURRENCY_SUFFIX: dict[str, str] = {
    "VNĐ": "đồng",
    "VND": "đồng",
    "vnđ": "đồng",
    "vnd": "đồng",
    "đồng": "đồng",
    "đ": "đồng",
    "USD": "đô la",
    "usd": "đô la",
    "$": "đô la",
    "€": "ơ rô",
    "EUR": "ơ rô",
}

SYMBOLS: dict[str, str] = {
    "&": " và ",
    "@": " a còng ",
    "#": " thăng ",
    "+": " cộng ",
    "=": " bằng ",
    "→": " đến ",
    "%": " phần trăm ",
    "~": " khoảng ",
}

# Số: 1.000.000 (phân cách nghìn kiểu Việt), 1,000,000 (kiểu Anh), 3,5 / 3.5 (thập phân)
_NUM = r"\d{1,3}(?:\.\d{3})+(?!\d)|\d{1,3}(?:,\d{3}){2,}(?!\d)|\d+(?:[.,]\d+)?"


def _number_to_words(token: str) -> str:
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", token):
        return read_number(int(token.replace(".", "")))
    if re.fullmatch(r"\d{1,3}(?:,\d{3}){2,}", token):
        return read_number(int(token.replace(",", "")))
    m = re.fullmatch(r"(\d+)[.,](\d+)", token)
    if m:
        return read_decimal(m.group(1), m.group(2))
    if len(token) > 1 and token.startswith("0"):
        return read_digits(token)  # số điện thoại, mã số
    if len(token) > 15:
        return read_digits(token)
    return read_number(int(token))


def _word_boundary_sub(text: str, mapping: dict[str, str], ignore_case: bool = False) -> str:
    if not mapping:
        return text
    keys = sorted(mapping, key=len, reverse=True)
    alts = [re.escape(k) + (r"(?!\w)" if k[-1].isalnum() else "") for k in keys]
    pattern = re.compile(r"(?<![\w])(" + "|".join(alts) + r")", re.IGNORECASE if ignore_case else 0)
    lookup = {k.lower(): v for k, v in mapping.items()} if ignore_case else mapping

    def repl(m: re.Match) -> str:
        key = m.group(1).lower() if ignore_case else m.group(1)
        out = lookup.get(key, m.group(1))
        nxt = m.string[m.end(): m.end() + 1]
        return out + " " if nxt.isalnum() else out

    return pattern.sub(repl, text)


def apply_custom_dict(text: str, entries: Iterable[dict] | None) -> str:
    """Áp dụng từ điển phát âm của người dùng: [{"from": "AI", "to": "ây ai"}]."""
    if not entries:
        return text
    mapping: dict[str, str] = {}
    for e in entries:
        src = (e.get("from") or "").strip()
        dst = (e.get("to") or "").strip()
        if src:
            mapping[src] = dst
    return _word_boundary_sub(text, mapping)


def normalize(text: str, custom_dict: Iterable[dict] | None = None) -> str:
    """Chuẩn hoá toàn bộ văn bản."""
    t = apply_custom_dict(text, custom_dict)
    t = t.replace("…", "...")

    # Ngày tháng năm: 15/08/2024, 15-08-2024
    def date_full(m: re.Match) -> str:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        prefix = "" if _after_word(m, "ngày") else "ngày "
        return f"{prefix}{read_number(d)} tháng {_month_word(mo)} năm {read_number(y)}"

    t = re.sub(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})(?!\d)", date_full, t)

    # Tháng/năm: 08/2024
    def month_year(m: re.Match) -> str:
        mo, y = int(m.group(1)), int(m.group(2))
        if not 1 <= mo <= 12:
            return m.group(0)
        prefix = "" if _after_word(m, "tháng") else "tháng "
        return f"{prefix}{_month_word(mo)} năm {read_number(y)}"

    t = re.sub(r"(?<![\d/])(\d{1,2})/(\d{4})(?!\d)", month_year, t)

    # Ngày/tháng: 15/8 (chỉ khi hợp lệ)
    def day_month(m: re.Match) -> str:
        d, mo = int(m.group(1)), int(m.group(2))
        if not (1 <= d <= 31 and 1 <= mo <= 12):
            return m.group(0)
        prefix = "" if _after_word(m, "ngày") else "ngày "
        return f"{prefix}{read_number(d)} tháng {_month_word(mo)}"

    t = re.sub(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])", day_month, t)

    # Giờ: 14:30, 14h30, 14g30, 7h
    def clock(m: re.Match) -> str:
        h, mi = int(m.group(1)), m.group(2)
        if h > 24:
            return m.group(0)
        out = f"{read_number(h)} giờ"
        if mi and int(mi):
            out += f" {read_number(int(mi))} phút"
        return out

    t = re.sub(r"(?<!\d)(\d{1,2})[:hg](\d{2})(?!\d)", clock, t)
    t = re.sub(r"(?<![\d.,])(\d{1,2})h(?![\w])", lambda m: clock_simple(m), t)

    # Thứ trong tuần: thứ 2..7, thứ 4 -> thứ tư
    t = re.sub(r"\b([Tt]hứ)\s*4\b", r"\1 tư", t)
    t = re.sub(r"\b([Tt]hứ)\s*([2-7])\b", lambda m: f"{m.group(1)} {read_number(int(m.group(2)))}", t)
    t = re.sub(r"\b([Tt]hứ)\s*1\b", r"\1 nhất", t)

    # Thế kỷ, số La Mã phổ biến
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9,
             "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14, "XV": 15, "XVI": 16,
             "XVII": 17, "XVIII": 18, "XIX": 19, "XX": 20, "XXI": 21}

    def roman_sub(m: re.Match) -> str:
        n = roman[m.group(2)]
        return f"{m.group(1)} {'tư' if n == 4 else read_number(n)}"

    t = re.sub(r"\b([Tt]hế kỷ|[Tt]hế kỉ|[Qq]uý|[Kk]hóa|[Kk]hoá|[Cc]hương|[Pp]hần)\s+("
               + "|".join(sorted(roman, key=len, reverse=True)) + r")\b", roman_sub, t)

    # Khoảng số: 5-10 -> 5 đến 10 (số được đọc ở bước sau)
    t = re.sub(r"(?<![\d\-])(\d+(?:[.,]\d+)?)\s*[-–]\s*(?=\d)", r"\1 đến ", t)

    # Tiền: 100.000đ, 50k, 2,5 triệu, $20, 1 tỷ USD
    cur_keys = sorted(CURRENCY_SUFFIX, key=len, reverse=True)
    cur_pat = "|".join(re.escape(k) for k in cur_keys)

    def money_suffix(m: re.Match) -> str:
        num = _number_to_words(m.group(1))
        scale = m.group(2) or ""
        scale_word = {"k": " nghìn", "K": " nghìn", "tr": " triệu", "triệu": " triệu", "tỷ": " tỷ", "tỉ": " tỷ"}.get(scale.strip(), "")
        if scale and not scale_word:
            scale_word = " " + scale.strip()
        return f"{num}{scale_word} {CURRENCY_SUFFIX[m.group(3)]}"

    t = re.sub(rf"({_NUM})\s*(k|K|tr|triệu|tỷ|tỉ)?\s*({cur_pat})(?![\w])", money_suffix, t)
    t = re.sub(rf"\$\s*({_NUM})", lambda m: f"{_number_to_words(m.group(1))} đô la", t)
    t = re.sub(r"(?<![\w.,])(\d+)\s*[kK](?![\w])", lambda m: f"{read_number(int(m.group(1)))} nghìn", t)

    # Phần trăm
    t = re.sub(rf"({_NUM})\s*%", lambda m: f"{_number_to_words(m.group(1))} phần trăm", t)

    # Đơn vị đo
    unit_keys = sorted(UNITS, key=len, reverse=True)
    unit_pat = "|".join(re.escape(k) for k in unit_keys)
    t = re.sub(rf"({_NUM})\s*({unit_pat})(?![\w²³])",
               lambda m: f"{_number_to_words(m.group(1))} {UNITS[m.group(2)]}", t)

    # Viết tắt
    t = _word_boundary_sub(t, ABBREVIATIONS)

    # Số thứ tự kiểu "số 1", còn lại đọc số thường
    t = re.sub(_NUM, lambda m: _number_to_words(m.group(0)), t)

    # Ký hiệu
    for sym, word in SYMBOLS.items():
        t = t.replace(sym, word)

    # Dọn khoảng trắng
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" +([,.!?;:])", r"\1", t)
    return t.strip()


def clock_simple(m: re.Match) -> str:
    h = int(m.group(1))
    if h > 24:
        return m.group(0)
    return f"{read_number(h)} giờ"
