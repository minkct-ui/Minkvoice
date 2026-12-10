"""Dùng kho chứng chỉ của hệ điều hành cho mọi kết nối HTTPS.

Thư viện giọng Edge (aiohttp) và Google (requests) mặc định chỉ tin bộ chứng chỉ đóng sẵn (certifi).
Trên máy có phần mềm diệt virus / tường lửa công ty "quét HTTPS" (Kaspersky, ESET, Avast, Bitdefender…),
các phần mềm này chen chứng chỉ riêng vào kết nối → certifi không nhận → mọi giọng online báo lỗi.
`truststore` cho Python kiểm tra bằng kho chứng chỉ của Windows (như trình duyệt), vẫn tin cả certifi.
"""

from __future__ import annotations

import logging

log = logging.getLogger("minkvoice")
_done = False


def use_system_certs() -> bool:
    global _done
    if _done:
        return True
    try:
        import truststore

        truststore.inject_into_ssl()
    except Exception as exc:  # noqa: BLE001 - thiếu gói hoặc hệ điều hành cũ: giữ cách cũ
        log.warning("Không dùng được kho chứng chỉ hệ điều hành: %s", exc)
        return False
    _done = True
    return True
