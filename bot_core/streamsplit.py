"""Low-disk mode: read a big remote video straight from its URL with ffmpeg and cut it into
streamable MP4 parts. Each part is uploaded (with thumbnail) and deleted before the next one
piles up, so the disk never holds more than ~2 parts (PART_MB each)."""
import asyncio
import os
import re
import shutil
import signal
from pathlib import Path

from .jobs import Progress

PART_BYTES = int(os.getenv("PART_MB", "80")) * 1024 * 1024
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


async def _duration(url: str, hdr: str) -> float:
    proc = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-headers", hdr, "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", url,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=90)
        return float(out.decode().strip())
    except Exception:
        proc.kill()
        return 0.0


async def split_stream(url, headers, stem, total_size, job_dir: Path, progress: Progress, emit) -> None:
    job_dir.mkdir(parents=True, exist_ok=True)
    hdr = "".join(f"{k}: {v}\r\n" for k, v in {"User-Agent": UA, **{k: v for k, v in headers.items() if k != "User-Agent"}}.items())
    dur = await _duration(url, hdr)
    seg = max(int(PART_BYTES / (total_size / dur)), 10) if dur and total_size else 240
    safe = re.sub(r"[^\w.\- ()]", "_", stem)[:60] or "video"
    glob = f"{safe}_part*.mp4"
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error",
        "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
        "-headers", hdr, "-i", url,
        "-map", "0:v:0?", "-map", "0:a:0?", "-c", "copy",
        "-f", "segment", "-segment_time", str(seg), "-segment_format", "mp4",
        "-segment_format_options", "movflags=+faststart", "-reset_timestamps", "1",
        str(job_dir / f"{safe}_part%03d.mp4"),
    ]
    # With plenty of disk let ffmpeg work one part ahead of the upload; with little, strictly one at a time
    limit = 3 if shutil.disk_usage(job_dir).free > PART_BYTES * 4 else 2

    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    err_task = asyncio.create_task(proc.stderr.read())

    async def throttle() -> None:  # pause ffmpeg while parts are waiting for upload
        stopped = False
        while proc.returncode is None:
            n = len(list(job_dir.glob(glob)))
            if n >= limit and not stopped:
                proc.send_signal(signal.SIGSTOP); stopped = True
            elif n < limit and stopped:
                proc.send_signal(signal.SIGCONT); stopped = False
            await asyncio.sleep(1)

    throttle_task = asyncio.create_task(throttle())
    sent_bytes, parts = 0, 0
    progress.streaming = True
    progress.set("download", name=f"{safe} (streaming in parts)")
    progress.total = total_size
    try:
        while True:
            files = sorted(job_dir.glob(glob))
            running = proc.returncode is None
            ready = files[:-1] if running else files
            if ready:
                part = ready[0]
                size = part.stat().st_size
                await emit(part)
                part.unlink(missing_ok=True)
                parts += 1
                sent_bytes += size
                progress.set("download", name=f"{safe} - {parts} part(s) sent")
                progress.total = total_size
                progress.done = sent_bytes
                continue
            if not running:
                break
            progress.done = sent_bytes + sum(f.stat().st_size for f in files if f.exists())
            await asyncio.sleep(1)
        if proc.returncode != 0:
            err = (await err_task).decode("utf-8", "ignore").strip()[-400:]
            raise RuntimeError(f"ffmpeg stopped after {parts} part(s): {err or 'unknown error'}")
    finally:
        throttle_task.cancel()
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        for f in job_dir.glob(glob):
            f.unlink(missing_ok=True)
