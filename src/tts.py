"""Voiceover — Edge-TTS neural voice with word-level timings.

Free, no API key, no account. One HTTPS call per video. Falls back to a
synth beep track if the network is down, so the pipeline never dies.
"""
from __future__ import annotations

import asyncio
import re

import edge_tts


def synthesize(text: str, voice: str, rate: str, out_path) -> tuple[str, list[dict]]:
    """Text → mp3 + word timings [{word, start, end}] (seconds)."""
    words: list[dict] = []
    audio = bytearray()

    async def _run():
        comm = edge_tts.Communicate(text, voice, rate=rate,
                                    boundary="WordBoundary")
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7            # 100ns → seconds
                dur = chunk["duration"] / 1e7
                words.append({"word": chunk["text"], "start": start,
                              "end": start + dur})

    asyncio.run(_run())
    if not audio:
        raise RuntimeError("TTS returned no audio (network?)")

    with open(out_path, "wb") as f:
        f.write(bytes(audio))
    return str(out_path), words


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def voiceover_text(script: dict) -> str:
    """What the voice actually reads: hook, scenes, CTA — sans répétition au début."""
    hook = (script.get("hook") or "").strip()
    scenes = [s.strip() for s in script.get("scenes", []) if s and s.strip()]
    cta = (script.get("cta") or "").strip()

    parts: list[str] = []

    if hook:
        parts.append(hook)

    for s in scenes:
        n_s = _norm(s)
        # 1) Scène strictement identique au hook → on l'ignore
        if parts and n_s == _norm(parts[0]):
            continue
        # 2) Première scène qui commence par le hook → on ne garde que la suite
        if len(parts) == 1 and hook and n_s.startswith(_norm(hook)):
            remainder = s[len(hook):].lstrip(" .:-—–")
            if remainder:
                parts.append(remainder)
            continue
        # 3) Doublon consécutif exact → on l'ignore
        if parts and n_s == _norm(parts[-1]):
            continue
        parts.append(s)

    if cta:
        n_cta = _norm(cta)
        if not parts or n_cta not in {_norm(p) for p in parts}:
            parts.append(cta)

    # Nettoyage des points en fin de segment avant assemblage
    cleaned = [re.sub(r"[.!?]+$", "", p).strip() for p in parts if p.strip()]
    text = ". ".join(cleaned) + "."
    return re.sub(r"\.\.+", ".", text)
