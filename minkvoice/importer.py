"""Nhập văn bản từ file: .txt .md .srt .vtt .docx (không cần thư viện ngoài)."""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

MAX_BYTES = 20 * 1024 * 1024
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1258", "replace")  # bảng mã tiếng Việt cũ của Windows


def _docx(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        xml = z.read("word/document.xml")
    root = ElementTree.fromstring(xml)
    paras = []
    for p in root.iter(_W + "p"):
        parts = []
        for node in p.iter():
            if node.tag == _W + "t" and node.text:
                parts.append(node.text)
            elif node.tag == _W + "tab":
                parts.append(" ")
            elif node.tag in (_W + "br", _W + "cr"):
                parts.append("\n")
        paras.append("".join(parts).strip())
    text = "\n\n".join(p for p in paras if p)
    return re.sub(r"\n{3,}", "\n\n", text)


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("File quá lớn (tối đa 20 MB).")
    name = filename.lower()
    if name.endswith(".docx"):
        try:
            return _docx(data)
        except (KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
            raise ValueError("Không đọc được file Word (.docx).") from exc
    if name.endswith((".doc", ".pdf")):
        raise ValueError("Chưa hỗ trợ .doc/.pdf — hãy lưu lại thành .docx hoặc .txt.")
    return _decode(data).replace("\r\n", "\n")
