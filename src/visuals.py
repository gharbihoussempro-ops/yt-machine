"""Visuals — background + caption PNGs, all rendered locally with Pillow.

Image lookup order (lightweight, no extra dependencies):
  1. Wikipedia page image (exact subject match, e.g. "Banana" -> bananas)
  2. Pixabay top relevant photo (no random shuffle)
  3. Filtered Wikimedia Commons photo
  4. Local gradient fallback

Caption chunks render as transparent PNGs, overlaid by ffmpeg with
`enable=between(t,start,end)`.
"""
from __future__ import annotations

import json
import os
import random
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
        # Essai 1 : titre exact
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

        # Essai 2 : recherche Wikipédia si le titre exact n'existe pas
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
    """Photos réelles via Pixabay — SANS mélange aléatoire, ordre de pertinence gardé."""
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

        # IMPORTANT : on garde l'ordre de pertinence de Pixabay (pas de shuffle)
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

    # 1) Wikipédia (exact) -> 2) Pixabay (ordre pertinent) -> 3) Wikimedia filtré -> 4) dégradé
    img = (
        _wikipedia_image(query)
        or _pixabay_image(query)
        or _wikimedia_image(query)
        or _fallback_gradient(cfg)
    )

    # Léger contraste
    img = ImageEnhance.Contrast(img).enhance(1.05).convert("RGBA")

    # Dégradé sombre uniquement dans la moitié basse pour la lisibilité des sous-titres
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


def render_caption(cfg: dict, text: str, out: Path, from_config) -> Path:
    """Sous-titre propre : max 3 lignes, contour net noir, taille auto-ajustée."""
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
    y = int(H * 0.63) - total_h // 2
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
        [(W - bar_w) // 2, y + 12, (W + bar_w) // 2, y + 22],
        radius=5,
        fill=_hex2rgb(pal["accent"]) + (255,),
    )

    img.save(out)
    return out


def render_hook_title(cfg: dict, title: str, out: Path, from_config) -> Path:
    """Titre du haut : max 2 lignes, contour net noir, taille auto-ajustée."""
    font_path, base_size = from_config
    clean = _clean_text(title).upper()
    pal = cfg["palette"]
    max_w = W - 120
    size = max(34, int(base_size * 0.78))

    dummy = ImageDraw.Draw(Image.new("RGBA", (W, H)))
    while size > 34:
        font = _load_font(font_path, size)
        lines = _wrap(dummy, clean, font, max_w)
        if len(lines) <= 2:
            break
        size -= 4

    font = _load_font(font_path, size)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    line_h = int(size * 1.15)
    y = int(H * 0.11)
    stroke_w = max(3, size // 12)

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
