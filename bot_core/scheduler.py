"""Admission control for small servers: a job starts only when a slot, RAM and disk are available.
FIFO queue. All numbers tunable through environment variables."""
import asyncio
import os
import shutil
from collections import deque
from pathlib import Path

from .jobs import Job, human_size, scan_dir
from .sysinfo import _mem

MB = 1024 * 1024
MAX_CONCURRENT = int(os.getenv("MAX_CONCURRENT", "2"))
RAM_PER_JOB = int(os.getenv("RAM_PER_JOB_MB", "120")) * MB      # free RAM needed to add another job
DISK_PER_JOB = int(os.getenv("DISK_PER_JOB_MB", "400")) * MB    # assumed disk use of one job
DISK_RESERVE = int(os.getenv("DISK_RESERVE_MB", "100")) * MB    # always keep this much free
DISK_BUDGET = int(os.getenv("DISK_BUDGET_MB", "0")) * MB        # optional hard cap for downloads (0 = off)
SPLIT_ABOVE = int(os.getenv("SPLIT_ABOVE_MB", "300")) * MB      # videos bigger than this are streamed in parts
POLL_SECONDS = 3

_active: dict[int, Job] = {}
_waiting: deque[int] = deque()
_dir = Path(".")


def active_count() -> int:
    return len(_active)


def free_space(path: Path) -> int:
    free = shutil.disk_usage(path if path.exists() else Path(".")).free
    if DISK_BUDGET:
        free = min(free, max(DISK_BUDGET - scan_dir(path)[0], 0))
    return free


def _outstanding(job: Job) -> int:
    p = job.progress
    expected = int(p.total * 1.15) if (p.total and p.phase == "download" and not p.streaming) else DISK_PER_JOB
    used = scan_dir(job.dir)[0] if job.dir else 0
    return max(expected - used, 0)


def disk_cap(job: Job) -> int:
    """How many more bytes this job may safely write right now."""
    others = sum(_outstanding(j) for j in _active.values() if j.id != job.id)
    return max(free_space(_dir) - DISK_RESERVE - others, 0)


def _check(job: Job) -> str | None:
    free = free_space(_dir)
    if not _active:
        if free < DISK_RESERVE + 20 * MB:
            raise RuntimeError(f"Not enough free disk space on the server ({human_size(free)} free).")
        return None
    if len(_active) >= MAX_CONCURRENT:
        return f"all {MAX_CONCURRENT} download slots are busy"
    try:
        if _mem()[1] < RAM_PER_JOB:
            return "low RAM - waiting for memory to free up"
    except OSError:
        pass
    need = DISK_PER_JOB + DISK_RESERVE + sum(_outstanding(j) for j in _active.values())
    if free < need:
        return "low disk space - waiting for space to free up"
    return None


async def acquire(job: Job, download_dir: Path) -> None:
    global _dir
    _dir = download_dir
    _waiting.append(job.id)
    try:
        while True:
            if _waiting[0] == job.id:
                reason = _check(job)
                if reason is None:
                    _waiting.popleft()
                    _active[job.id] = job
                    job.wait_reason = ""
                    return
                job.wait_reason = reason
            else:
                job.wait_reason = "waiting in line"
            await asyncio.sleep(POLL_SECONDS)
    except BaseException:
        if job.id in _waiting:
            _waiting.remove(job.id)
        raise


def release(job: Job) -> None:
    _active.pop(job.id, None)
