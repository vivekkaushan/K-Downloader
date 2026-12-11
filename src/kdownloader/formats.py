"""Download format presets and their yt-dlp options."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

VIDEO = "video"
AUDIO = "audio"
IMAGE = "image"


@dataclass(frozen=True)
class FormatPreset:
    id: str
    label: str
    kind: str
    max_height: Optional[int] = None
    mp3_bitrate: Optional[int] = None
    needs_ffmpeg: bool = False
    codec: str = ""             # audio output format
    split: str = ""             # "wav" / "mp3": also separate vocals and music


VIDEO_PRESETS = (
    FormatPreset("mp4_720", "720p HD", VIDEO, max_height=720),
    FormatPreset("mp4_1080", "1080p Full HD", VIDEO, max_height=1080),
    FormatPreset("mp4_1440", "1440p 2K", VIDEO, max_height=1440),
    FormatPreset("mp4_2160", "2160p 4K", VIDEO, max_height=2160),
    FormatPreset("best_video", "Best available quality", VIDEO),
)

AUDIO_PRESETS = (
    FormatPreset("mp3_128", "MP3 128 kbps", AUDIO, mp3_bitrate=128, needs_ffmpeg=True, codec="mp3"),
    FormatPreset("mp3_192", "MP3 192 kbps", AUDIO, mp3_bitrate=192, needs_ffmpeg=True, codec="mp3"),
    FormatPreset("mp3_320", "MP3 320 kbps", AUDIO, mp3_bitrate=320, needs_ffmpeg=True, codec="mp3"),
    FormatPreset("wav", "WAV (uncompressed)", AUDIO, needs_ffmpeg=True, codec="wav"),
    FormatPreset("best_audio", "Best available audio", AUDIO, codec="m4a"),
    FormatPreset("split_wav", "Vocals + music (WAV)", AUDIO, needs_ffmpeg=True, split="wav"),
    FormatPreset("split_mp3", "Vocals + music (MP3 320)", AUDIO, needs_ffmpeg=True, split="mp3"),
)

# Pictures: an Instagram photo, or the cover image of a video.
IMAGE_PRESETS = (
    FormatPreset("photo", "Photo", IMAGE),
    FormatPreset("thumbnail", "Thumbnail", IMAGE),
)

ALL_PRESETS: Dict[str, FormatPreset] = {p.id: p for p in VIDEO_PRESETS + AUDIO_PRESETS + IMAGE_PRESETS}

DEFAULT_VIDEO_PRESET = "mp4_1080"
DEFAULT_AUDIO_PRESET = "mp3_192"


def presets_for(kind: str, ffmpeg_available: bool) -> List[FormatPreset]:
    """Presets to offer for *kind*. Conversion options need FFmpeg."""
    source = VIDEO_PRESETS if kind == VIDEO else AUDIO_PRESETS
    return [p for p in source if ffmpeg_available or not p.needs_ffmpeg]


def get_preset(preset_id: str) -> FormatPreset:
    return ALL_PRESETS.get(preset_id) or ALL_PRESETS[DEFAULT_VIDEO_PRESET]


def is_valid_preset(preset_id: object, kind: Optional[str] = None) -> bool:
    preset = ALL_PRESETS.get(preset_id) if isinstance(preset_id, str) else None
    return preset is not None and (kind is None or preset.kind == kind)


def _sort(max_height: Optional[int]) -> List[str]:
    """Resolution first, then what Premiere reads natively (SDR H.264 + AAC).

    ``res`` is the shorter side, so vertical videos get the right size too.
    """
    res = f"res:{max_height}" if max_height else "res"
    return [res, "fps", "+hdr", "vcodec:h264", "acodec:aac", "proto"]


def build_options(preset: FormatPreset, ffmpeg_path: Optional[str]) -> dict:
    """yt-dlp options that select and convert media for *preset*.

    Without FFmpeg only single-file (progressive) formats are requested and no
    conversion is attempted.
    """
    opts: dict = {}
    have_ffmpeg = bool(ffmpeg_path)
    if have_ffmpeg:
        opts["ffmpeg_location"] = ffmpeg_path

    if preset.kind == VIDEO:
        opts["format_sort"] = _sort(preset.max_height)
        if have_ffmpeg:
            opts["format"] = "bv*+ba/b"
            opts["merge_output_format"] = "mp4"
        else:
            opts["format"] = "b"
    else:
        opts["format"] = "ba[acodec^=mp4a]/ba/b" if preset.codec == "m4a" else "ba/b"
        if preset.codec and have_ffmpeg:
            extract = {"key": "FFmpegExtractAudio", "preferredcodec": preset.codec}
            if preset.mp3_bitrate:
                extract["preferredquality"] = str(preset.mp3_bitrate)
            opts["postprocessors"] = [extract]
    return opts
