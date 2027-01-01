"""Visuals — background + caption PNGs + Subscribe + Scientific Sources badges."""
from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from .config import H, W


def _hex2rgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


def _load_font(font_path, size: int) -> ImageFont.FreeTypeFont:
    """Charge la police avec repli fiable sur GitHub Actions."""
    candidates = [
        str(font_path) if font_path else "",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    for c in candidates:
        if c and Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                continue
    return ImageFont.load_default()  # type: ignore


def _clean_text(text: str) -> str:
    """Supprime les emojis et symboles non supportés par les polices TTF."""
    cleaned = re.sub(r"[^\w\s'’\-\.,!?:;%]", "", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _singularize(word: str) -> str:
    if len(word) <= 3:
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "zes", "ses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _clean_query(text: str) -> str:
    """Extrait 1 ou 2 mots-clés visuels précis pour la recherche d'image."""
    stopwords = {
        "the", "of", "in", "to", "a", "an", "and", "or", "for", "with", "on",
        "is", "are", "aren", "isn", "was", "were", "wasn", "weren", "be",
        "been", "being", "this", "that", "these", "those", "you", "your",
        "will", "never", "believe", "shocking", "secret", "secrets",
        "fact", "facts", "did", "know", "shorts", "actually", "really",
        "botanically", "but", "not", "no", "yes", "can", "could", "would",
        "have", "has", "had", "more", "most", "than", "every", "each",
        "le", "la", "les", "un", "une", "des", "de", "du", "et", "ou",
        "en", "ce", "cette", "ces", "qui", "que", "quoi", "dont", "où",
        "est", "sont", "pas", "incroyable", "histoire", "mais",
    }
    compound_second = {
        "hole", "holes", "age", "wall", "sea", "ocean", "war", "star",
        "stars", "system", "moon", "planet", "bear", "shark", "whale",
        "spider", "snake", "bird", "fish", "tree", "flower", "fruit",
    }

    first_sentence = re.split(r"[.!?]", text)[0]
    words = re.findall(r"[a-zà-ÿ0-9]+", first_sentence.lower())
    keywords = [w for w in words if w not in stopwords and len(w) > 2]

    if not keywords:
        words_all = re.findall(r"[a-zà-ÿ0-9]+", text.lower())
        keywords = [w for w in words_all if w not in stopwords and len(w) > 2]

    if not keywords:
        return text.strip()[:30] or "science"

    first = _singularize(keywords[0])
    if len(keywords) >= 2 and _singularize(keywords[1]) in compound_second:
        second = _singularize(keywords[1])
        return f"{first} {second}"
    return first


def _download_image(url: str) -> Image.Image | None:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 (compatible; yt-machine/1.0)"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        img = Image.open(BytesIO(data)).convert("RGB")
        if img.width < 320 or img.height < 320:
            return None
        resample = getattr(Image, "LANCZOS", Image.BICUBIC)
        return ImageOps.fit(img, (W, H), method=resample, centering=(0.5, 0.45))
    except Exception as e:
        print(f"[Visuals] Téléchargement image échoué ({e})")
        return None


def _wikipedia_image(query: str) -> Image.Image | None:
    """Image principale de l'article Wikipédia (ex: 'Banana' -> vraies bananes)."""
    bad_name_words = (
        "map", "flag", "logo", "icon", "seal", "coat_of_arms", "disambig",
        "question", "edit", "ambox", "symbol", "emblem",
    )
    try:
        candidates = [query.strip(), query.strip().title()]
        for title in dict.fromkeys(candidates):
            t = urllib.parse.quote(title)
            url = (
                "https://en.wikipedia.org/w/api.php?action=query"
                f"&titles={t}&prop=pageimages&pithumbsize=1200&format=json"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "yt-machine/1.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            pages = list(data.get("query", {}).get("pages", {}).values())
            for page in pages:
                pname = str(page.get("pageimage", "")).lower()
                thumb = (page.get("thumbnail") or {}).get("source")
                if thumb and not any(b in pname for b in bad_name_words):
                    img = _download_image(thumb)
                    if img:
                        print(f"[Visuals] Image Wikipédia trouvée pour {query!r} (page: {page.get('title')})")
                        return img

        q = urllib.parse.quote(query)
        url = (
            "https://en.wikipedia.org/w/api.php?action=query"
            f"&generator=search&gsrsearch={q}&gsrlimit=1"
            "&prop=pageimages&pithumbsize=1200&format=json"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "yt-machine/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        pages = list(data.get("query", {}).get("pages", {}).values())
        for page in pages:
            pname = str(page.get("pageimage", "")).lower()
            thumb = (page.get("thumbnail") or {}).get("source")
            if thumb and not any(b in pname for b in bad_name_words):
                img = _download_image(thumb)
                if img:
                    print(f"[Visuals] Image Wikipédia (recherche) pour {query!r} (page: {page.get('title')})")
                    return img
    except Exception as e:
        print(f"[Visuals] Wikipédia échoué ({e})")
    return None


def _pixabay_image(query: str) -> Image.Image | None:
    """Photos réelles via Pixabay — ordre de pertinence conservé."""
    api_key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not api_key:
        print("[Visuals] PIXABAY_API_KEY absente.")
        return None
    try:
        params = urllib.parse.urlencode({
            "key": api_key,
            "q": query,
            "image_type": "photo",
            "per_page": 5,
            "safesearch": "true",
        })
        req = urllib.request.Request(
            f"https://pixabay.com/api/?{params}",
            headers={"User-Agent": "yt-machine/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("hits", [])
        if not hits:
            print(f"[Visuals] Pixabay : aucun résultat pour {query!r}")
            return None

        for h in hits[:3]:
            img_url = h.get("largeImageURL") or h.get("webformatURL")
            if img_url:
                img = _download_image(img_url)
                if img:
                    print(f"[Visuals] Image Pixabay pertinente trouvée pour {query!r}")
                    return img
    except Exception as e:
        print(f"[Visuals] Pixabay échoué ({e})")
    return None


def _wikimedia_image(query: str) -> Image.Image | None:
    """Wikimedia Commons en dernier recours — filtré (pas de peintures/éventails)."""
    bad_words = (
        "fan", "painting", "drawing", "illustration", "herbarium",
        "botanical", "plate", "engraving", "lithograph", "sketch",
        "woodblock", "ukiyo", "manuscript", "codex", "fresco", "mural",
        "stamp", "map", "diagram", "chart", "logo", "icon", "coat of arms",
        "flag", "seal", "emblem", "book", "page", "text", "letter",
    )
    try:
        q = urllib.parse.quote(f"filetype:bitmap {query}")
        url = (
            "https://commons.wikimedia.org/w/api.php?action=query"
            f"&generator=search&gsrsearch={q}&gsrnamespace=6&gsrlimit=10"
            "&prop=imageinfo&iiprop=url&iiurlwidth=1080&format=json"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "yt-machine/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        pages = list(data.get("query", {}).get("pages", {}).values())
        for page in pages:
            title = str(page.get("title", "")).lower()
            if any(b in title for b in bad_words):
                continue
            if not title.endswith((".jpg", ".jpeg", ".webp")):
                continue
            info = page.get("imageinfo", [{}])[0]
            img_url = info.get("thumburl") or info.get("url")
            if img_url:
                img = _download_image(img_url)
                if img:
                    print(f"[Visuals] Image Wikimedia trouvée pour {query!r} ({title})")
                    return img
    except Exception as e:
        print(f"[Visuals] Wikimedia échoué ({e})")
    return None


def _fallback_gradient(cfg: dict) -> Image.Image:
    pal = cfg["palette"]
    top = _hex2rgb(pal["bg_top"])
    mid = _hex2rgb(pal["bg_mid"])
    bot = _hex2rgb(pal["bg_bottom"])
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        if t < 0.5:
            k = t / 0.5
            c = tuple(int(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.5) / 0.5
            c = tuple(int(mid[i] + (bot[i] - mid[i]) * k) for i in range(3))
        for x in range(0, W, 4):
            px[x, y] = c
            if x + 1 < W: px[x + 1, y] = c
            if x + 2 < W: px[x + 2, y] = c
            if x + 3 < W: px[x + 3, y] = c
    return img


def render_background(cfg: dict, out: Path, seed: int = 0, topic: str | None = None) -> Path:
    query = _clean_query(str(topic or cfg.get("topic") or cfg.get("title") or "science"))
    print(f"[Visuals] Recherche image pour : {query!r}")

    img = (
        _wikipedia_image(query)
        or _pixabay_image(query)
        or _wikimedia_image(query)
        or _fallback_gradient(cfg)
    )

    img = ImageEnhance.Contrast(img).enhance(1.05).convert("RGBA")

    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gp = grad.load()
    start_y = int(H * 0.45)
    for y in range(start_y, H):
        alpha = int(185 * ((y - start_y) / (H - start_y)) ** 1.4)
        for x in range(W):
            gp[x, y] = (0, 0, 0, alpha)
    img = Image.alpha_composite(img, grad)

    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=95)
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


def _draw_subscribe_badge(img: Image.Image, font_path) -> None:
    """Dessine un bouton SUBSCRIBE rouge avec cloche blanche."""
    d = ImageDraw.Draw(img)
    badge_w = 400
    badge_h = 70
    cx = W // 2
    cy = int(H * 0.75)
    x0, y0 = cx - badge_w // 2, cy - badge_h // 2
    x1, y1 = x0 + badge_w, y0 + badge_h

    d.rounded_rectangle(
        [x0 + 2, y0 + 5, x1 + 2, y1 + 5],
        radius=badge_h // 2,
        fill=(0, 0, 0, 130),
    )
    d.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=badge_h // 2,
        fill=(230, 33, 23, 250),
        outline=(255, 255, 255, 255),
        width=4,
    )

    bell_color = (255, 255, 255, 255)
    icon_cx = x0 + 52
    icon_cy = cy
    d.pieslice([icon_cx - 14, icon_cy - 19, icon_cx + 14, icon_cy + 9], 180, 360, fill=bell_color)
    d.rectangle([icon_cx - 14, icon_cy - 5, icon_cx + 14, icon_cy + 6], fill=bell_color)
    d.rectangle([icon_cx - 19, icon_cy + 6, icon_cx + 19, icon_cy + 11], fill=bell_color)
    d.ellipse([icon_cx - 5, icon_cy + 11, icon_cx + 5, icon_cy + 19], fill=bell_color)

    sub_font = _load_font(font_path, 32)
    label = "SUBSCRIBE"
    tw = d.textlength(label, font=sub_font)
    tx = icon_cx + 24 + ((x1 - (icon_cx + 24) - tw) // 2) - 4
    ty = cy - 20

    d.text((tx + 2, ty + 2), label, font=sub_font, fill=(0, 0, 0, 200))
    d.text((tx, ty), label, font=sub_font, fill=(255, 255, 255, 255))


def _draw_sources_badge(img: Image.Image, font_path, cfg: dict) -> None:
    """Dessine un bandeau bleu cyan scientifique avec 2 sources fiables (sans URL)."""
    sources = cfg.get("_display_sources") or ["Nature", "Science.org"]
    s1 = _clean_text(str(sources[0]))[:22].upper()
    s2 = _clean_text(str(sources[1] if len(sources) > 1 else "Science.org"))[:22].upper()

    label = f"SOURCE: {s1}  •  {s2}"
    d = ImageDraw.Draw(img)
    font = _load_font(font_path, 26)
    tw = d.textlength(label, font=font)
    badge_w = int(tw) + 56
    badge_h = 52
    cx = W // 2
    cy = int(H * 0.825)
    x0, y0 = cx - badge_w // 2, cy - badge_h // 2
    x1, y1 = x0 + badge_w, y0 + badge_h

    # Ombre
    d.rounded_rectangle(
        [x0 + 2, y0 + 4, x1 + 2, y1 + 4],
        radius=badge_h // 2,
        fill=(0, 0, 0, 140),
    )
    # Fond bleu nuit + contour cyan lumineux (couleur distincte et fiable)
    d.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=badge_h // 2,
        fill=(10, 25, 55, 225),
        outline=(56, 189, 248, 255),
        width=3,
    )
    # Petit point cyan à gauche
    dot_r = 7
    d.ellipse(
        [x0 + 18, cy - dot_r, x0 + 18 + dot_r * 2, cy + dot_r],
        fill=(56, 189, 248, 255),
    )
    # Texte cyan clair
    d.text(
        (x0 + 40, cy - 15),
        label,
        font=font,
        fill=(186, 230, 253, 255),
    )


def render_caption(cfg: dict, text: str, out: Path, from_config) -> Path:
    """Sous-titre propre + bouton SUBSCRIBE + badge des 2 sources scientifiques."""
    font_path, base_size = from_config
    clean = _clean_text(text).upper()
    pal = cfg["palette"]
    max_w = W - 120

    size = max(40, int(base_size))
    dummy = ImageDraw.Draw(Image.new("RGBA", (W, H)))
    while size > 38:
        font = _load_font(font_path, size)
        lines = _wrap(dummy, clean, font, max_w)
        if len(lines) <= 3:
            break
        size -= 4

    font = _load_font(font_path, size)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    line_h = int(size * 1.18)
    total_h = line_h * len(lines)
    y = int(H * 0.60) - total_h // 2
    stroke_w = max(3, size // 12)

    for line in lines:
        x = (W - d.textlength(line, font=font)) // 2
        d.text(
            (x, y),
            line,
            font=font,
            fill=_hex2rgb(pal["text"]) + (255,),
            stroke_width=stroke_w,
            stroke_fill=(0, 0, 0, 255),
        )
        y += line_h

    max_line_w = max((d.textlength(l, font=font) for l in lines), default=0)
    bar_w = min(int(max_line_w * 0.45), 320)
    d.rounded_rectangle(
        [(W - bar_w) // 2, y + 10, (W + bar_w) // 2, y + 19],
        radius=5,
        fill=_hex2rgb(pal["accent"]) + (255,),
    )

    # Bouton SUBSCRIBE + Bandeau des 2 sources fiables
    _draw_subscribe_badge(img, font_path)
    _draw_sources_badge(img, font_path, cfg)

    img.save(out)
    return out
def render_hook_title(cfg: dict, title: str, out: Path, from_config) -> Path:
    """Bandeau HOOK très contrasté affiché plein centre-haut dès 0.00s."""
    font_path, base_size = from_config
    clean = _clean_text(title).upper()
    pal = cfg["palette"]
    max_w = W - 140
    size = max(44, int(base_size * 0.90))

    dummy = ImageDraw.Draw(Image.new("RGBA", (W, H)))
    while size > 40:
        font = _load_font(font_path, size)
        lines = _wrap(dummy, clean, font, max_w)
        if len(lines) <= 2:
            break
        size -= 4

    font = _load_font(font_path, size)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    line_h = int(size * 1.15)
    total_h = line_h * len(lines)
    pad_x, pad_y = 36, 24
    max_line_w = max((d.textlength(l, font=font) for l in lines), default=0)

    box_w = int(max_line_w) + pad_x * 2
    box_h = total_h + pad_y * 2
    cx = W // 2
    cy = int(H * 0.20)
    x0 = cx - box_w // 2
    y0 = cy - box_h // 2
    x1 = x0 + box_w
    y1 = y0 + box_h

    d.rounded_rectangle([x0 + 4, y0 + 6, x1 + 4, y1 + 6], radius=24, fill=(0, 0, 0, 150))
    d.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=24,
        fill=(0, 0, 0, 220),
        outline=_hex2rgb(pal["accent"]) + (255,),
        width=5,
    )

    y = y0 + pad_y
    stroke_w = max(2, size // 14)
    for line in lines:
        x = (W - d.textlength(line, font=font)) // 2
        d.text(
            (x, y),
            line,
            font=font,
            fill=_hex2rgb(pal["accent"]) + (255,),
            stroke_width=stroke_w,
            stroke_fill=(0, 0, 0, 255),
        )
        y += line_h

    img.save(out)
    return out

