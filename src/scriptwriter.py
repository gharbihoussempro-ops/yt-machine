"""Script assembly — turns a bank topic into today's script."""
from __future__ import annotations

import datetime
import re

from . import history
from .content_bank import BANK


def _day_number() -> int:
    return datetime.date.today().toordinal()


def pick_topic() -> dict:
    ids = [t["id"] for t in BANK]
    history.reset_if_complete(ids)
    used = history.used_ids()
    cycle = history.current_cycle()
    order = (cycle - 1) * 7 % len(BANK)
    ordered = BANK[order:] + BANK[:order]
    for topic in ordered:
        if topic["id"] not in used:
            return topic
    return BANK[0]


def _strip_slow_intro(text: str) -> str:
    """Enlève les débuts lents pour rentrer dans le vif du sujet."""
    patterns = [
        r"^(did you know that|did you know|here's why|here is why|"
        r"have you ever heard that|have you ever wondered|"
        r"scientists say that|it turns out that)\s+",
    ]
    cleaned = text.strip()
    for pat in patterns:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _make_visual_hook(hook: str) -> str:
    """Crée un texte choc ultra court (max 6 mots) pour les 3 premières secondes."""
    words = re.findall(r"[A-Za-zÀ-ÿ0-9'’\-]+", hook)
    short = " ".join(words[:6]).upper()
    if len(words) > 6:
        short += "..."
    return short or "WAIT FOR IT"


def write_script(cfg: dict) -> dict:
    topic = pick_topic()
    scenes = [_strip_slow_intro(s) for s in topic["scenes"]]

    if len(scenes) > 3:
        shift = (history.current_cycle() + _day_number()) % (len(scenes) - 2)
        middle = scenes[1:-1]
        middle = middle[shift:] + middle[:shift]
        scenes = [scenes[0]] + middle + [scenes[-1]]

    hook_text = scenes[0]
    visual_hook = _make_visual_hook(hook_text)

    script = {
        "topic_id": topic["id"],
        "title": topic["title"],
        "visual_hook": visual_hook,
        "hook": hook_text,
        "scenes": scenes,
        "cta": cfg.get("engagement_question", "Comment below."),
    }
    return script
