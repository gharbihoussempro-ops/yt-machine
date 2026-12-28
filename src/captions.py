"""Captions — groups word timings into readable, fluid on-screen chunks.

Shorts-style rhythm: 2-3 words per chunk, no overlap between consecutive
chunks after main.py's padding (-0.08s / +0.12s), and no blank flicker
during short voice pauses.
"""
from __future__ import annotations

import re


def _ends_sentence(word: str) -> bool:
    return bool(re.search(r"[.!?,;:]$", word.strip()))


def _mk(cur: list[dict]) -> dict:
    text = " ".join(w["word"] for w in cur).strip()
    return {
        "text": text,
        "start": float(cur[0]["start"]),
        "end": float(cur[-1]["end"]),
        "_n": len(cur),
    }


def build_chunks(
    words: list[dict],
    max_words: int = 3,
    max_len: float = 1.35,
) -> list[dict]:
    if not words:
        return []

    chunks: list[dict] = []
    cur: list[dict] = []

    for w in words:
        if cur:
            span = float(w["end"]) - float(cur[0]["start"])
            too_long = span >= max_len or len(cur) >= max_words
            prev_punct = _ends_sentence(cur[-1]["word"])
            if too_long or prev_punct:
                chunks.append(_mk(cur))
                cur = []
        cur.append(w)

    if cur:
        chunks.append(_mk(cur))

    # 1) Fusionner les blocs trop courts (1 petit mot < 0.45s) avec le voisin
    merged: list[dict] = []
    for ch in chunks:
        dur = ch["end"] - ch["start"]
        if (
            merged
            and ch["_n"] == 1
            and dur < 0.45
            and merged[-1]["_n"] + 1 <= max_words + 1
            and (ch["end"] - merged[-1]["start"]) <= max_len + 0.35
        ):
            prev = merged[-1]
            prev["text"] = f"{prev['text']} {ch['text']}".strip()
            prev["end"] = ch["end"]
            prev["_n"] += 1
        elif (
            merged
            and ch["_n"] == 1
            and dur < 0.45
            and len(merged) >= 2
        ):
            prev = merged[-1]
            prev["text"] = f"{prev['text']} {ch['text']}".strip()
            prev["end"] = ch["end"]
            prev["_n"] += 1
        else:
            merged.append(ch)

    # 2) Calage anti-chevauchement pour compenser (-0.08 / +0.12) de main.py
    #    On décale la fin du bloc précédent de -0.10s et le début du suivant
    #    de +0.10s autour de la frontière réelle => après padding de main.py
    #    les deux blocs se touchent exactement sans se superposer.
    for i in range(1, len(merged)):
        boundary = merged[i]["start"]
        prev_start = merged[i - 1]["start"]
        cur_end = merged[i]["end"]

        # Assurer une durée minimale lisible (~0.25s)
        new_prev_end = boundary - 0.10
        if new_prev_end < prev_start + 0.15:
            boundary = prev_start + 0.25
            new_prev_end = boundary - 0.10

        new_cur_start = boundary + 0.10
        if new_cur_start > cur_end - 0.10:
            new_cur_start = max(prev_start + 0.25, cur_end - 0.10)

        merged[i - 1]["end"] = new_prev_end
        merged[i]["start"] = new_cur_start

    # Nettoyer la clé interne
    for ch in merged:
        ch.pop("_n", None)

    return merged


def total_duration(chunks: list[dict], tail: float = 0.6) -> float:
    if not chunks:
        return 5.0
    return float(chunks[-1]["end"]) + tail


def estimate(text: str, wps: float = 2.6) -> float:
    """Rough duration estimate (used before TTS runs)."""
    return max(4.0, len(text.split()) / wps + 1.0)
