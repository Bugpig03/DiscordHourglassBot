"""The banners of web 3.102.0: ten plain ones, free for everybody, drawn here. The three won at the snowy hourglass are
painted by the code of the game (make_event_banners.mjs): this script only turns them into WebP.

Usage (from web/, requires Pillow and numpy):
    python scripts/make_banners_2027.py                  the ten plain ones
    python scripts/make_banners_2027.py <folder>         the three of the event, from the PNG of make_event_banners.mjs
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

from make_profile_gallery import gradient, hex_rgb, to_image

OUT = Path("app/static/images/profile/banners")
W, H = 3200, 800
K = 2  # the shapes are drawn for a picture of 1600 x 400, twice as fine: sharp on dense screens


# ---------------------------------------------------------------- ten plain banners

def _axes():
    return np.meshgrid(np.linspace(0, 1, W, dtype=np.float32), np.linspace(0, 1, H, dtype=np.float32))


def _mix(a, b, t):
    return hex_rgb(a) + (hex_rgb(b) - hex_rgb(a)) * np.clip(t, 0, 1)[..., None]


def _sweep(*colors):
    """Smooth diagonal gradient through the colours."""
    xx, yy = _axes()
    t = np.clip(xx * 0.85 + yy * 0.15, 0, 1)
    pos = np.linspace(0, 1, len(colors))
    cols = np.stack([hex_rgb(c) for c in colors])
    return np.stack([np.interp(t, pos, cols[:, k]) for k in range(3)], axis=-1)


def _light(img, color, cx, cy, size, power):
    xx, yy = _axes()
    d = np.sqrt(((xx - cx) * 4) ** 2 + (yy - cy) ** 2) / size
    return img + (hex_rgb(color) - img) * (np.exp(-d ** 2) * power)[..., None]


def plain_indigo(rng):
    return _light(_sweep("#1a1c4b", "#3a3fa8", "#717cf8"), "#a5b0ff", 0.85, 0.1, 1.1, 0.45)


def plain_sunset(rng):
    return _light(_sweep("#3b1650", "#b5386b", "#ff8a4c"), "#ffd08a", 0.9, 0.6, 1.0, 0.55)


def plain_lagoon(rng):
    return _light(_sweep("#06283d", "#0f6f86", "#3fd1a0"), "#b6ffe3", 0.8, 0.2, 0.9, 0.4)


def plain_rose(rng):
    return _light(_sweep("#43143f", "#a93683", "#f58bb6"), "#ffd6e6", 0.82, 0.85, 1.0, 0.45)


def plain_graphite(rng):
    return _light(_sweep("#14151c", "#2a2c38", "#4a4d5e"), "#8a8ea3", 0.8, 0.1, 1.2, 0.35)


def plain_stripes(rng):
    xx, yy = np.meshgrid(np.arange(W) / K, np.arange(H) / K)
    img = _sweep("#1d1b45", "#3d2f86")
    band = ((xx + yy) // 46 % 4).astype(int)
    return img * np.choose(band, [1.0, 1.16, 1.0, 1.34])[..., None]


def plain_dots(rng):
    xx, yy = np.meshgrid(np.arange(W, dtype=np.float32) / K, np.arange(H, dtype=np.float32) / K)
    img = _sweep("#0d2b33", "#14505a")
    gx, gy = (xx + (yy // 40 % 2) * 20) % 40 - 20, yy % 40 - 20
    r = 2.5 + 9 * (xx * K / W)
    return img + (hex_rgb("#4fd6c4") - img) * (np.clip((r - np.hypot(gx, gy)) * K + 0.5, 0, 1) * 0.55)[..., None]


def plain_waves(rng):
    x = np.linspace(0, 1, W, dtype=np.float32)
    yy = np.arange(H, dtype=np.float32)[:, None] / K
    img = gradient(H, W, [(0, "#0c1a3c"), (1, "#15306b")])
    for k, color in enumerate(["#1c3f88", "#2553a8", "#3069c6", "#4683e0", "#6ba0f2"]):
        line = H / K * (0.3 + 0.13 * k) + 30 * np.sin(x * (7 + k) + k * 1.7) + 12 * np.sin(x * 17 + k)
        a = np.clip((yy - line[None, :]) * K + 0.5, 0, 1)
        img = img + (hex_rgb(color) - img) * a[..., None]
    return img


def plain_pixels(rng):
    n = 40 * K
    grid = rng.random((H // n, W // n)).astype(np.float32)
    side = np.linspace(0, 1, W // n, dtype=np.float32)[None, :]
    t = np.clip(side * 1.15 - 0.15 + (grid - 0.5) * 0.55, 0, 1)
    return np.kron(_mix("#15161f", "#8b5cf6", t), np.ones((n, n, 1), dtype=np.float32))


def plain_grid(rng):
    xx, yy = np.meshgrid(np.arange(W) / K, np.arange(H) / K)
    img = _light(_sweep("#101118", "#1a1320"), "#ff8a3d", 0.8, 0.5, 1.1, 0.5)
    line = ((xx % 40) < 2) | ((yy % 40) < 2)
    return np.where(line[..., None], img * 1.35 + 9, img)


FREE = [plain_indigo, plain_sunset, plain_lagoon, plain_rose, plain_graphite, plain_stripes, plain_dots, plain_waves, plain_pixels, plain_grid]
WON = ["snow_village", "snow_sled", "snow_honey"]


def save(img, name, **how):
    img.save(OUT / f"{name}.webp", "WEBP", method=6, **how)
    img.resize((640, 160), Image.LANCZOS).save(OUT / f"{name}_thumb.webp", "WEBP", quality=90)
    print("banner", name)


def main():
    if len(sys.argv) > 1:  # the folder of make_event_banners.mjs
        for name in WON:
            save(Image.open(Path(sys.argv[1]) / f"{name}.png").convert("RGB"), name, lossless=True)
        return
    for i, draw in enumerate(FREE):
        rng = np.random.default_rng(2027 + i)
        arr = draw(rng)
        if draw in FREE[:5]:  # a little grain: no visible steps in the gradients
            arr = arr + (rng.random((H, W, 1)) - 0.5) * 5
        save(to_image(arr), draw.__name__, **({"lossless": True} if draw in (plain_waves, plain_pixels) else {"quality": 92}))


if __name__ == "__main__":
    main()
