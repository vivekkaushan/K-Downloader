"""Split a song into vocals and music, on this computer.

Uses HT-Demucs (Meta, MIT license) in its ONNX form, run with onnxruntime. Nothing is
uploaded: the audio never leaves the computer. The ~166 MB model file is downloaded once,
the first time the feature is used, from a fixed Hugging Face address, and is accepted
only if its SHA-256 matches.

Model: https://huggingface.co/StemSplitio/htdemucs-onnx (MIT; weights from facebookresearch/demucs).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import urllib.request
from pathlib import Path
from typing import Callable, Optional, Tuple

from . import paths

MODEL_FILE = "htdemucs_fp16weights.onnx"
MODEL_URL = ("https://huggingface.co/StemSplitio/htdemucs-onnx/resolve/"
             "d54ed9eb60e258ea82131c6ee14578628816456a/" + MODEL_FILE)
MODEL_SHA256 = "d05c269d0178d2a72ad484b10b11dd370193fc923201c3b27a99f848745db70a"
MODEL_BYTES = 165_612_636

RATE = 44100
SEGMENT = 343_980                 # samples per model run (fixed by the exported graph)
CHANNELS = 2
VOCALS_ROW = 3                    # model output order: drums, bass, other, vocals
MAX_SECONDS = 30 * 60

_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

Progress = Callable[[float, str], None]
Cancelled = Callable[[], bool]


class SeparateError(Exception):
    pass


class SeparateCancelled(Exception):
    pass


def model_path() -> Path:
    return paths.app_home() / "models" / MODEL_FILE


def available() -> bool:
    """True when the splitter's libraries are present (they are bundled in the app)."""
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def have_model() -> bool:
    try:
        return model_path().stat().st_size == MODEL_BYTES
    except OSError:
        return False


def ensure_model(progress: Progress, cancelled: Cancelled = lambda: False) -> Path:
    """Return the model file, downloading it first if needed."""
    target = model_path()
    if have_model():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(MODEL_FILE + ".part")
    sha = hashlib.sha256()
    request = urllib.request.Request(MODEL_URL, headers={"User-Agent": "K-Downloader"})
    try:
        with urllib.request.urlopen(request, timeout=30) as resp, open(part, "wb") as out:  # nosec - fixed https address
            done = 0
            while True:
                if cancelled():
                    raise SeparateCancelled()
                chunk = resp.read(512 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                progress(min(1.0, done / MODEL_BYTES), "Downloading the splitter (first time only)")
    except SeparateCancelled:
        _remove(part)
        raise
    except OSError as exc:
        _remove(part)
        raise SeparateError("Couldn't download the splitter. Check your internet connection.") from exc
    if sha.hexdigest() != MODEL_SHA256:
        _remove(part)
        raise SeparateError("The downloaded splitter is damaged. Please try again.")
    os.replace(part, target)
    return target


def _remove(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _decode(ffmpeg: str, source: str, cancelled: Cancelled):
    """The whole file as float32 stereo at 44.1 kHz, shape (2, samples)."""
    import numpy as np
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", source, "-vn", "-map", "0:a:0",
           "-t", str(MAX_SECONDS), "-f", "f32le", "-ac", str(CHANNELS), "-ar", str(RATE), "-"]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                              creationflags=_FLAGS)
    except OSError as exc:
        raise SeparateError("The audio couldn't be read.") from exc
    if cancelled():
        raise SeparateCancelled()
    if proc.returncode != 0 or len(proc.stdout) < CHANNELS * 4 * RATE // 2:
        raise SeparateError("That file has no audio that can be read (or it is shorter than a second).")
    audio = np.frombuffer(proc.stdout, dtype=np.float32)
    return np.ascontiguousarray(audio.reshape(-1, CHANNELS).T)


def split_audio(mix, model: Path, progress: Progress, cancelled: Cancelled = lambda: False):
    """Return (vocals, music), each float32 (2, samples). Overlapping windows are blended."""
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])

    total = mix.shape[1]
    overlap = SEGMENT // 4
    stride = SEGMENT - overlap
    chunks = max(1, -(-total // stride))
    window = np.ones(SEGMENT, dtype=np.float32)
    ramp = np.linspace(0, 1, overlap, dtype=np.float32)
    window[:overlap], window[-overlap:] = ramp, ramp[::-1]

    vocals = np.zeros_like(mix)
    music = np.zeros_like(mix)
    weight = np.zeros(total, dtype=np.float32)
    for i in range(chunks):
        if cancelled():
            raise SeparateCancelled()
        start = i * stride
        end = min(start + SEGMENT, total)
        piece = mix[:, start:end]
        if piece.shape[1] < SEGMENT:
            piece = np.pad(piece, ((0, 0), (0, SEGMENT - piece.shape[1])))
        stems = session.run(["stems"], {"mix": piece[np.newaxis].astype(np.float32, copy=False)})[0][0]
        n = end - start
        w = window[:n].copy()
        if i == 0:                      # nothing to blend with before the start or after the end
            w[:overlap] = 1.0
        if end == total:
            w[max(0, n - overlap):] = 1.0
        vocals[:, start:end] += stems[VOCALS_ROW, :, :n] * w
        music[:, start:end] += (stems[:VOCALS_ROW].sum(axis=0))[:, :n] * w
        weight[start:end] += w
        progress((i + 1) / chunks, "Separating vocals and music")
    weight = np.maximum(weight, 1e-8)
    vocals /= weight
    music /= weight
    return vocals, music


def _unique(path: Path) -> Path:
    candidate, n = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} {n}{path.suffix}")
        n += 1
    return candidate


def stem_files(folder: str, base: str, fmt: str) -> Tuple[Path, Path]:
    ext = "mp3" if fmt == "mp3" else "wav"
    return Path(folder) / f"{base} (vocals).{ext}", Path(folder) / f"{base} (music).{ext}"


def _encode(ffmpeg: str, audio, final: Path, fmt: str) -> None:
    import numpy as np
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak > 0.99:                       # keep the sum of stems from clipping
        audio = audio * (0.99 / peak)
    codec = ["-c:a", "libmp3lame", "-b:a", "320k"] if fmt == "mp3" else ["-c:a", "pcm_s16le"]
    temp = final.with_name(final.stem + ".temp" + final.suffix)
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(RATE),
           "-ac", str(CHANNELS), "-i", "-", *codec, str(temp)]
    try:
        proc = subprocess.run(cmd, input=np.ascontiguousarray(audio.T).tobytes(), stdout=subprocess.DEVNULL,
                              stderr=subprocess.PIPE, creationflags=_FLAGS)
        if proc.returncode != 0:
            raise SeparateError("The separated audio couldn't be saved. Check the free space in the folder.")
        os.replace(temp, final)
    except OSError as exc:
        raise SeparateError("The separated audio couldn't be saved. Check the free space in the folder.") from exc
    finally:
        _remove(temp)


def split_file(ffmpeg: Optional[str], source: str, folder: str, base: str, fmt: str,
               progress: Progress, cancelled: Cancelled = lambda: False,
               model: Optional[Path] = None) -> Tuple[str, str]:
    """Write "<base> (vocals)" and "<base> (music)" files into *folder*. Returns both paths."""
    if not ffmpeg:
        raise SeparateError("FFmpeg wasn't found, so audio can't be separated.")
    if not available():
        raise SeparateError("The audio splitter isn't included in this copy of the app.")
    model = model or ensure_model(progress, cancelled)
    progress(0.0, "Reading the audio")
    mix = _decode(ffmpeg, source, cancelled)
    vocals, music = split_audio(mix, model, progress, cancelled)
    del mix
    progress(1.0, "Saving the files")
    out_vocals, out_music = (_unique(p) for p in stem_files(folder, base, fmt))
    _encode(ffmpeg, vocals, out_vocals, fmt)
    del vocals
    _encode(ffmpeg, music, out_music, fmt)
    return str(out_vocals), str(out_music)
