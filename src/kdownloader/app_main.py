"""Entry point used by the launcher script and the packaged apps."""

from __future__ import annotations

import logging
import sys


def self_test() -> int:
    """Used by the build: proves the packaged app has everything it needs."""
    import subprocess

    import curl_cffi  # noqa: F401  (needed for TikTok)
    import webview  # noqa: F401
    import yt_dlp  # noqa: F401

    from . import system, webui
    ffmpeg = system.find_ffmpeg()
    if not ffmpeg or not webui.page_path().is_file():
        return 2
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    encoders = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, creationflags=flags)
    return 0 if b"libx264" in encoders.stdout else 3


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    from . import system
    if system.missing_modules():
        print("Missing components:", ", ".join(system.missing_modules()), file=sys.stderr)
    from . import webui
    webui.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
