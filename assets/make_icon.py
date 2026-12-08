"""Draws the app icon (macOS grid: 824 px rounded square on a 1024 px canvas)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
S = 4                      # supersampling
N = 1024 * S


def squircle_mask() -> Image.Image:
    mask = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mask).rounded_rectangle([100 * S, 100 * S, 924 * S, 924 * S], radius=186 * S, fill=255)
    return mask


def gradient(top, bottom) -> Image.Image:
    column = Image.new("RGB", (1, N))
    for y in range(N):
        t = min(1, max(0, (y - 100 * S) / (824 * S)))
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return column.resize((N, N))


def stroke(draw, points, width, fill):
    """Polyline with round caps and joins."""
    pts = [(x * S, y * S) for x, y in points]
    r = width * S / 2
    draw.line(pts, fill=fill, width=width * S, joint="curve")
    for x, y in pts:
        draw.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def icon() -> Image.Image:
    mask = squircle_mask()
    out = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    shadow = Image.new("L", (N, N), 0)
    shadow.paste(mask.point(lambda v: v * 70 // 255), (0, 12 * S))
    out.paste((0, 0, 0, 255), (0, 0), shadow.filter(ImageFilter.GaussianBlur(16 * S)))
    out.paste(gradient((58, 160, 255), (0, 88, 208)), (0, 0), mask)
    glyph = ImageDraw.Draw(out)
    white = (255, 255, 255, 255)
    stroke(glyph, [(512, 290), (512, 605)], 76, white)
    stroke(glyph, [(374, 475), (512, 613), (650, 475)], 76, white)
    stroke(glyph, [(342, 742), (682, 742)], 76, white)
    return out.resize((1024, 1024), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    image = icon()
    image.save(HERE / "k_downloader_logo.png")
    image.save(HERE / "k_downloader.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
