"""Remove hidden metadata (EXIF, XMP, IPTC, C2PA / Content Credentials, tags) from a file.

Videos are re-wrapped with FFmpeg without re-encoding, so quality is unchanged and it is fast.
Photos are re-saved with Pillow without their metadata blocks.

This only removes labels stored *inside the file*. It does not touch the picture or sound,
so it cannot remove invisible watermarks, and platforms may still detect AI content by other means.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_MARKERS = (b"c2pa", b"jumb", b"contentauth", b"adobe:docid", b"trainedAlgorithmicMedia",
            b"compositeWithTrainedAlgorithmicMedia", b"<x:xmpmeta")


class CleanError(Exception):
    pass


class CleanCancelled(Exception):
    pass


def kind_of(path: str) -> str:
    ext = Path(path).suffix.lower()
    return "video" if ext in VIDEO_EXTS else "image" if ext in IMAGE_EXTS else ""


def find_markers(path: str) -> list:
    """Names of provenance / AI markers still found in the file (checks the whole file in chunks)."""
    found, tail = set(), b""
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(8 * 1024 * 1024)
            if not chunk:
                break
            data = tail + chunk
            low = data.lower()
            for marker in _MARKERS:
                if marker.lower() in low:
                    found.add(marker.decode())
            tail = data[-64:]
    return sorted(found)


def _unique(path: Path) -> Path:
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} {n}{path.suffix}")
        n += 1
    return candidate


def _clean_video(ffmpeg: str, src: Path, final: Path, cancelled: Callable[[], bool]) -> None:
    temp = final.with_name(final.stem + ".temp" + final.suffix)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
           "-map", "0:v?", "-map", "0:a?", "-map", "0:s?", "-c", "copy",
           "-map_metadata", "-1", "-map_chapters", "-1",
           "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
           "-metadata:s:v", "handler_name=", "-metadata:s:a", "handler_name=",
           "-movflags", "+faststart", str(temp)]
    if final.suffix.lower() not in (".mp4", ".mov", ".m4v"):
        cmd = [c for c in cmd if c != "+faststart" and c != "-movflags"]
    try:
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=errors, stdin=subprocess.DEVNULL,
                                    creationflags=_FLAGS)
            while proc.poll() is None:
                if cancelled():
                    proc.kill()
                    proc.wait()
                    raise CleanCancelled()
                try:
                    proc.wait(timeout=0.3)
                except subprocess.TimeoutExpired:
                    pass
            if proc.returncode != 0:
                errors.seek(0)
                raise CleanError(errors.read().decode("utf-8", "replace").strip()[-600:])
        os.replace(temp, final)
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


def _clean_image(src: Path, final: Path) -> None:
    from PIL import Image
    with Image.open(src) as image:
        image.load()
        fmt = (image.format or "").upper()
        alpha = "A" in image.getbands() or "transparency" in image.info
        clean = image.convert("RGBA" if alpha else "RGB")
        clean.info = {}     # drop comments, EXIF, XMP, ICC and anything else Pillow carried over
        if fmt == "JPEG":
            clean.save(final, "JPEG", quality=95, subsampling=0)
        elif fmt == "WEBP":
            clean.save(final, "WEBP", quality=95)
        else:
            clean.save(final, "PNG")


def clean(ffmpeg: str, source: str, cancelled: Callable[[], bool] = lambda: False) -> str:
    """Write "name (clean).ext" next to *source* and return its path. The original is kept."""
    src = Path(source)
    kind = kind_of(source)
    if not kind:
        raise CleanError("That file type isn't supported.")
    final = _unique(src.with_name(f"{src.stem} (clean){src.suffix}"))
    try:
        if kind == "video":
            if not ffmpeg:
                raise CleanError("FFmpeg wasn't found.")
            _clean_video(ffmpeg, src, final, cancelled)
        else:
            _clean_image(src, final)
    except (OSError, ValueError) as exc:
        raise CleanError(str(exc)) from exc
    return str(final)
