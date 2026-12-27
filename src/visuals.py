"""Visuals — background + caption PNGs, all rendered locally with Pillow.

Design: vertical 1080x1920, Pixabay photo (if available) or three-stop gradient,
floating bokeh dots, soft vignette. Ken Burns zoom is applied later by ffmpeg
(zoompan) so Pillow only renders ONE background image per video — fast.
Caption chunks render as transparent PNGs, overlaid by ffmpeg with
`enable=between(t,start,end)`.
"""
from __future__ import annotations

import json
import os
import random
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from .config import H, W


def _hex2rgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


def _fetch_pixabay_image(query: str) -> Image.Image | None:
    """Télécharge une photo verticale depuis Pixabay (sans stocker dans le repo)."""
    api_key = os.environ.get("PIXABAY_API_KEY")
    if not api_key or not query:
        return None

    try:
        params = urllib.parse.urlencode({
            "key": api_key,
            "q": query,
            "image_type": "photo",
            "orientation": "vertical",
            "per_page": 5,
            "safesearch": "true",
        })
        url = f"https://pixabay.com/api/?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "yt-machine/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        hits = data.get("hits", [])
        if not hits:
            return None

        # Prend une image parmi les premiers résultats selon le hasard pour varier
        img_url = random.choice(hits[:3]).get("largeImageURL") or hits[0].get("webformatURL")
        if not img_url:
            return None

        req_img = urllib.request.Request(img_url, headers={"User-Agent": "yt-machine/1.0"})
        with urllib.request.urlopen(req_img, timeout=20) as resp_img:
            img_bytes = resp_img.read()

        img = Image.open(BytesIO(img_bytes)).convert("RGB")
        # Recadrage centré propre en 1080x1920 (sans déformer)
        img = ImageOps.fit(img, (W, H), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        return img
    except Exception as e:
        print(f"[Pixabay] Impossible de récupérer une image ({e}) — retour au dégradé.")
        return None


def _build_gradient_base(cfg: dict) -> Image.Image:
    pal = cfg["palette"]
    top, mid, bot = (_hex2rgb(pal["bg_top"]), _hex2rgb(pal["bg_mid"]),
                     _hex2rgb(pal["bg_bottom"]))
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        if t < 0.5:                     # top → mid
            k = t / 0.5
            c = tuple(int(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:                           # mid → bottom
            k = (t - 0.5) / 0.5
            c = tuple(int(mid[i] + (bot[i] - mid[i]) * k) for i in range(3))
        for x in range(0, W, 4):
            px[x, y] = c
            if x + 1 < W: px[x + 1, y] = c
            if x + 2 < W: px[x + 2, y] = c
            if x + 3 < W: px[x + 3, y] = c
    return img


def render_background(cfg: dict, out: Path, seed: int = 0, topic: str | None = None) -> Path:
    pal = cfg["palette"]

    # 1) Essayer de récupérer une image Pixabay si activé et clé présente
    query = topic or cfg.get("topic") or cfg.get("title") or cfg.get("pixabay_query") or "vintage history"
    pix_img = None
    if cfg.get("use_pixabay", True):
        pix_img = _fetch_pixabay_image(str(query))

    if pix_img is not None:
        # Assombrir légèrement pour que les sous-titres blancs restent lisibles
        img = ImageEnhance.Brightness(pix_img).enhance(0.55)
        img = img.convert("RGBA")
    else:
        # Fallback : dégradé d'origine
        img = _build_gradient_base(cfg).convert("RGBA")

    # 2) Ajout des particules bokeh
    rng = random.Random(seed)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    accent = _hex2rgb(pal["accent"])
    for _ in range(int(cfg.get("bokeh", 24))):
        r = rng.randint(60, 260)
        x = rng.randint(-r, W + r)
        y = rng.randint(-r, H + r)
        a = rng.randint(14, 42)
        warm = rng.random() < 0.35
        col = (accent[0], accent[1], accent[2], a) if warm else (255, 255, 255, a)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(60))
    img = Image.alpha_composite(img, layer)

    # 3) Vignettage (plus fort si photo pour garder le texte lisible)
    vig = Image.new("L", (W, H), 0)
    dv = ImageDraw.Draw(vig)
    dv.ellipse([-W * 0.25, -H * 0.18, W * 1.25, H * 1.18], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(220))
    black_alpha = 150 if pix_img is not None else 115
    black = Image.new("RGBA", (W, H), (0, 0, 0, black_alpha))
    img = Image.composite(img, Image.alpha_composite(img, black), vig)

    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=92)
    return out


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def render_caption(cfg: dict, text: str, out: Path, from_config) -> Path:
    """One transparent caption PNG (white bold text, accent underline bar)."""
    font_path, size = from_config
    font = ImageFont.truetype(str(font_path), size)
    pal = cfg["palette"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lines = _wrap(d, text.upper(), font, W - 180)
    line_h = int(size * 1.14)
    total_h = line_h * len(lines)
    y = int(H * 0.60) - total_h // 2
    max_line_w = max(d.textlength(l, font=font) for l in lines)
    for line in lines:
        x = (W - d.textlength(line, font=font)) // 2
        # soft shadow
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        ds.text((x + 5, y + 7), line, font=font, fill=(0, 0, 0, 200))
        sh = sh.filter(ImageFilter.GaussianBlur(8))
        img = Image.alpha_composite(img, sh)
        d = ImageDraw.Draw(img)
        d.text((x, y), line, font=font, fill=_hex2rgb(pal["text"]) + (255,))
        y += line_h
    # accent bar under the caption block
    bar_w = min(int(max_line_w * 0.55), 420)
    d.rectangle([(W - bar_w) // 2, y + 18, (W + bar_w) // 2, y + 30],
                fill=_hex2rgb(pal["accent"]) + (230,))
    img.save(out)
    return out


def render_hook_title(cfg: dict, title: str, out: Path, from_config) -> Path:
    """Big title card near the top (shown during the first seconds)."""
    font_path, size = from_config
    font = ImageFont.truetype(str(font_path), int(size * 0.78))
    pal = cfg["palette"]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    lines = _wrap(d, title.upper(), font, W - 160)
    line_h = int(size * 0.78 * 1.12)
    y = int(H * 0.13)
    for line in lines:
        x = (W - d.textlength(line, font=font)) // 2
        d.text((x + 4, y + 5), line, font=font, fill=(0, 0, 0, 190))
        d.text((x, y), line, font=font, fill=_hex2rgb(pal["accent"]) + (255,))
        y += line_h
    img.save(out)
    return out
