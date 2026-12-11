# Third-party software notices

This application packages third-party open-source components. Their own license terms continue to apply.

- **yt-dlp** — Unlicense (project license; verify the exact release and bundled component notices before distributing): https://github.com/yt-dlp/yt-dlp
- **pywebview** — BSD 3-Clause License: https://github.com/r0x0r/pywebview
- **Pillow** — HPND License: https://github.com/python-pillow/Pillow
- **imageio-ffmpeg** — BSD 2-Clause License: https://github.com/imageio/imageio-ffmpeg
- **FFmpeg** — License depends on the FFmpeg build configuration. The imageio-ffmpeg wheel supplies a static FFmpeg executable; check the wheel's included license and build configuration before redistribution: https://ffmpeg.org/legal.html
- **ONNX Runtime** — MIT License: https://github.com/microsoft/onnxruntime
- **NumPy** — BSD 3-Clause License: https://numpy.org/
- **HT-Demucs** (Meta Platforms, MIT License; weights from https://github.com/facebookresearch/demucs) in the ONNX form published at https://huggingface.co/StemSplitio/htdemucs-onnx (MIT). Downloaded on first use of "Split a song", not bundled.
- **PyInstaller** — GPL with exception (used as a build tool, not imported as an application runtime dependency): https://pyinstaller.org/

Before publishing installers, retain the license files and notices included with the exact dependency versions you bundle. This file is an index, not a substitute for the complete license texts.

Other components: **Python** (PSF License) and **Tcl/Tk** (BSD-style), bundled by PyInstaller; **Inno Setup** (build tool for the Windows installer).
