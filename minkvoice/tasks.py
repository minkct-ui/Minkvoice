"""Tác vụ chạy nền: tiến độ (%), huỷ, giới hạn số việc nặng chạy cùng lúc."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .audio import Cancelled, FFmpegError
from .engines import TTSError

log = logging.getLogger("minkvoice")


@dataclass
class Task:
    id: str
    kind: str
    status: str = "running"  # running | done | error | cancelled
    progress: float = 0.0
    message: str = "Đang chuẩn bị…"
    result: Any = None
    error: str = ""
    created: float = field(default_factory=time.time)
    cancel: threading.Event = field(default_factory=threading.Event)

    def public(self) -> dict:
        return {"id": self.id, "kind": self.kind, "status": self.status, "progress": round(self.progress, 4),
                "message": self.message, "result": self.result, "error": self.error}


_tasks: dict[str, Task] = {}
# Chỉ 1 việc xuất video, 1 lượt hàng loạt và 2 việc tạo giọng chạy cùng lúc -> máy không bị quá tải
_limits = {"video": asyncio.Semaphore(1), "tts": asyncio.Semaphore(2), "batch": asyncio.Semaphore(1),
           "offline": asyncio.Semaphore(1)}


def _prune() -> None:
    finished = [t for t in _tasks.values() if t.status != "running"]
    if len(finished) > 30:
        for t in sorted(finished, key=lambda x: x.created)[:-30]:
            _tasks.pop(t.id, None)


def start(kind: str, work: Callable[[Task], Awaitable[Any]], cleanup: Callable[[], None] | None = None) -> Task:
    task = Task(id=uuid.uuid4().hex[:12], kind=kind)
    _tasks[task.id] = task
    _prune()

    async def runner() -> None:
        sem = _limits.get(kind)
        try:
            if sem is not None:
                if sem.locked():
                    task.message = "Đang chờ việc trước hoàn tất…"
                async with sem:
                    if task.cancel.is_set():
                        raise Cancelled()
                    task.result = await work(task)
            else:
                task.result = await work(task)
            task.progress, task.status, task.message = 1.0, "done", "Xong"
        except (Cancelled, asyncio.CancelledError):
            task.status, task.message = "cancelled", "Đã huỷ"
        except (ValueError, TTSError, FFmpegError) as exc:
            task.status, task.error = "error", str(exc)
            log.warning("Tác vụ %s lỗi: %s", kind, exc)
        except Exception as exc:  # noqa: BLE001
            task.status, task.error = "error", f"Lỗi không mong muốn: {exc}"
            log.error("Tác vụ %s lỗi:\n%s", kind, traceback.format_exc())
        finally:
            if cleanup:
                try:
                    cleanup()
                except Exception:  # noqa: BLE001
                    log.exception("Dọn file tạm lỗi")

    asyncio.get_running_loop().create_task(runner())
    return task


def get(task_id: str) -> Task | None:
    return _tasks.get(task_id)


def cancel(task_id: str) -> bool:
    t = _tasks.get(task_id)
    if not t or t.status != "running":
        return False
    t.cancel.set()
    t.message = "Đang huỷ…"
    return True


def any_running() -> bool:
    return any(t.status == "running" for t in _tasks.values())
