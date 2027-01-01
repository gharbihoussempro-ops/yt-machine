"""Title / description / tags — template-based, fully offline & SEO-optimized."""
from __future__ import annotations

import random
import re

# Motifs courts : le sujet reste toujours en tête et lisible sur mobile
TITLE_PATTERNS = [
    "{title} #shorts",
    "{title} 🤯 #shorts",
    "{title} 😳 #shorts",
    "{title} — wait for it #shorts",
    "{title} 🔥 #shorts",
]

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "been",
    "will", "were", "they", "their", "there", "what", "when", "which",
    "your", "about", "into", "over", "more", "most", "than", "really",
    "actually", "just", "like", "very", "much", "some", "only", "also",
    "le", "la", "les", "des", "une", "pour", "avec", "dans", "sur",
    "pas", "plus", "mais", "est", "sont", "qui", "que", "quoi",
}


def _clean_title(raw: str, max_base_len: int = 48) -> str:
    """Nettoie le titre pour qu'il tienne sans être coupé sur Shorts."""
    t = re.sub(r"\s+", " ", raw).strip()
    # Enlève les points/points d'exclamation en trop à la fin
    t = t.rstrip(".!? ")
    if len(t) > max_base_len:
        t = t[:max_base_len].rsplit(" ", 1)[0].rstrip(" ,:;—-")
    return t


def _extract_tags(script: dict, cfg: dict) -> list[str]:
    """Génère jusqu'à 20 tags propres et utiles pour la recherche."""
    raw_text = f"{script.get('title', '')} {script.get('hook', '')}"
    words = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", raw_text.lower())
    clean_words = [
        w for w in words
        if len(w) > 3 and w not in STOPWORDS
    ]

    # Déduplique tout en gardant l'ordre
    keywords = list(dict.fromkeys(clean_words))[:10]

    niche = cfg.get("niche", "facts")
    defaults = [
        f"{niche} shorts", "daily facts", "did you know", "amazing facts",
        "mind blowing facts", "science facts", "shorts", "educational shorts",
    ]

    all_tags = keywords + defaults
    # Déduplique final et limite à 20 tags (limite sûre pour l'API YouTube)
    return list(dict.fromkeys(all_tags))[:20]


def build_metadata(cfg: dict, script: dict, rng: random.Random) -> dict:
    # 1) Titre optimisé
    base_title = _clean_title(script["title"], max_base_len=46)
    pattern = rng.choice(TITLE_PATTERNS)
    title = pattern.format(title=base_title)[:65]

    # 2) Hashtags : max 4 (dont #shorts) pour éviter le spam
    cfg_tags = cfg.get("hashtags", ["#shorts", "#facts", "#didyouknow"])
    short_tag = "#shorts"
    chosen_tags = [short_tag]
    for h in cfg_tags:
        h_clean = h if h.startswith("#") else f"#{h}"
        if h_clean.lower() != short_tag and len(chosen_tags) < 4:
            chosen_tags.append(h_clean)
    hashtags_line = " ".join(chosen_tags)

    # 3) Description propre (les sources sont ajoutées automatiquement après par main.py)
    hook_text = re.sub(r"\s+", " ", script.get("hook", "")).strip()
    cta = cfg.get("description_cta", "Follow for a daily fact!").strip()
    question = cfg.get("engagement_question", "").strip()

    desc_parts = [hook_text]
    if question:
        desc_parts.append(question)
    desc_parts.append(f"{cta}\n\n{hashtags_line}")
    description = "\n\n".join(p for p in desc_parts if p)[:4800]

    # 4) Tags
    tags = _extract_tags(script, cfg)

    return {
        "title": title,
        "description": description,
        "tags": tags,
        "categoryId": cfg.get("category_id", "27"),
    }
