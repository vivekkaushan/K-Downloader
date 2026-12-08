"""Keep downloads importable by Adobe Premiere Pro.

YouTube often serves AV1 or VP9 video and Opus audio, which Premiere can't use
reliably. This module inspects a file with FFmpeg and, when needed, converts it
to H.264 video with AAC audio in an MP4 container.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, NamedTuple, Optional

VIDEO_CODECS = {"h264", "hevc", "prores", "dnxhd"}
AUDIO_CODECS = {"aac", "mp3", "alac"}
CONTAINERS = {".mp4", ".mov", ".m4v"}

# Hidden console window on Windows.
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class MediaInfo(NamedTuple):
    vcodec: str = ""
    pix_fmt: str = ""
    width: int = 0
    height: int = 0
    fps: float = 0.0
    acodec: str = ""
    duration: float = 0.0


class ConversionError(Exception):
    pass


class ConversionCancelled(Exception):
    pass


def parse_probe(text: str) -> Optional[MediaInfo]:
    """Read ``ffmpeg -i`` output. None when it describes no media stream."""
    fields: dict = {}
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    if m:
        fields["duration"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    for line in text.splitlines():
        stream = re.search(r"Stream #.*?: (Video|Audio): (\w+)(.*)", line)
        if not stream or "(attached pic)" in line:
            continue
        kind, codec, rest = stream.groups()
        if kind == "Video" and "vcodec" not in fields:
            fields["vcodec"] = codec.lower()
            pix = re.search(r",\s*((?:yuv|yuvj|nv|gbr|rgb|gray|p0)\w*)", rest)
            size = re.search(r",\s*(\d{2,5})x(\d{2,5})", rest)
            fps = re.search(r"([\d.]+) fps", rest)
            if pix:
                fields["pix_fmt"] = pix[1]
            if size:
                fields["width"], fields["height"] = int(size[1]), int(size[2])
            if fps:
                fields["fps"] = float(fps[1])
        elif kind == "Audio" and "acodec" not in fields:
            fields["acodec"] = codec.lower()
    if not (fields.get("vcodec") or fields.get("acodec")):
        return None
    return MediaInfo(**fields)


def probe(ffmpeg: str, path: str) -> Optional[MediaInfo]:
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-i", path], capture_output=True, text=True,
                             errors="replace", timeout=60, creationflags=_FLAGS)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_probe(out.stderr)


def _video_ok(info: MediaInfo) -> bool:
    if info.vcodec not in VIDEO_CODECS:
        return False
    # 10-bit / 4:4:4 H.264 does not play back properly.
    return info.vcodec != "h264" or info.pix_fmt in ("", "yuv420p", "yuvj420p")


def _audio_ok(info: MediaInfo) -> bool:
    return not info.acodec or info.acodec in AUDIO_CODECS or info.acodec.startswith("pcm_")


def is_compatible(info: MediaInfo, path: str) -> bool:
    """True when a video file can be dropped straight into Premiere."""
    return _video_ok(info) and _audio_ok(info) and Path(path).suffix.lower() in CONTAINERS


def target_bitrate(info: MediaInfo) -> int:
    """Generous H.264 bitrate (bits/s) so the re-encode stays visually clean."""
    pixels = (info.width * info.height) or 1920 * 1080
    fps = info.fps or 30.0
    rate = pixels * fps * 0.16
    return int(max(4_000_000, min(rate, 80_000_000)))


def _unique(path: Path) -> Path:
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} {n}{path.suffix}")
        n += 1
    return candidate


def _video_args(info: MediaInfo) -> list:
    """Encoder choices, best first."""
    if _video_ok(info):
        return [["-c:v", "copy"]]
    rate = str(target_bitrate(info))
    software = ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p"]
    if sys.platform == "darwin":
        hardware = ["-c:v", "h264_videotoolbox", "-b:v", rate, "-profile:v", "high", "-pix_fmt", "yuv420p"]
        return [hardware, software]
    return [software]


def _run(cmd: list, duration: float, progress: Callable[[float], None], cancelled: Callable[[], bool]) -> None:
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errors, stdin=subprocess.DEVNULL,
                                text=True, errors="replace", creationflags=_FLAGS)
        try:
            for line in proc.stdout:  # "-progress pipe:1" reports about twice a second
                if cancelled():
                    raise ConversionCancelled()
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and duration and value.isdigit():
                    progress(min(0.99, int(value) / 1_000_000 / duration))
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            proc.stdout.close()
        if proc.returncode != 0:
            errors.seek(0)
            raise ConversionError(errors.read().decode("utf-8", "replace").strip()[-600:])


def convert(ffmpeg: str, source: str, replace: bool,
            progress: Callable[[float], None] = lambda f: None,
            cancelled: Callable[[], bool] = lambda: False,
            info: Optional[MediaInfo] = None) -> str:
    """Make a Premiere-ready MP4 from *source* and return its path.

    ``replace=True`` removes the source afterwards (used for files the app has
    just downloaded). Otherwise the source is left alone and a new
    "name (Premiere).mp4" is written next to it.
    """
    info = info or probe(ffmpeg, source)
    if not info or not info.vcodec:
        raise ConversionError("That file has no video that can be read.")
    src = Path(source)
    if replace:
        final = src.with_suffix(".mp4")
        if final != src:
            final = _unique(final)
    else:
        final = _unique(src.with_name(f"{src.stem} (Premiere).mp4"))
    temp = src.with_name(f"{src.stem}.temp.mp4")
    audio = ["-c:a", "copy"] if info.acodec == "aac" else ["-c:a", "aac", "-b:a", "320k"]
    attempts = _video_args(info)
    try:
        for index, video in enumerate(attempts):
            cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
                   "-map", "0:v:0", "-map", "0:a:0?", *video, *audio,
                   "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(temp)]
            try:
                _run(cmd, info.duration, progress, cancelled)
                break
            except ConversionError:
                if index == len(attempts) - 1:
                    raise
        os.replace(temp, final)
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass
    if replace and final != src:
        try:
            src.unlink()
        except OSError:
            pass
    return str(final)
