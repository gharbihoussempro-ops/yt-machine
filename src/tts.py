"""Voiceover — Edge-TTS neural voice with retries and fallback voices.

Free, no API key, no account. Falls back to alternate neural voices if
Microsoft drops the connection on GitHub Actions IPs.
"""
from __future__ import annotations

import asyncio
import re
import time

import edge_tts


async def _stream_once(text: str, voice: str, rate: str) -> tuple[bytes, list[dict]]:
    """Un seul appel Edge-TTS : retourne (audio_bytes, word_timings)."""
    words: list[dict] = []
    audio = bytearray()

    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            start = chunk["offset"] / 1e7            # 100ns → seconds
            dur = chunk["duration"] / 1e7
            words.append({
                "word": chunk["text"],
                "start": start,
                "end": start + dur,
            })

    if not audio:
        raise RuntimeError("TTS returned no audio (network?)")
    return bytes(audio), words


def synthesize(text: str, voice: str, rate: str, out_path) -> tuple[str, list[dict]]:
    """Text → mp3 + word timings, avec plusieurs essais et voix de secours."""
    fallback_voices = [voice]
    for v in ("en-US-GuyNeural", "en-US-JennyNeural", "en-US-AriaNeural"):
        if v not in fallback_voices:
            fallback_voices.append(v)

    last_error: Exception | None = None

    for attempt_voice in fallback_voices:
        for attempt in range(1, 4):  # 3 essais par voix
            try:
                print(f"[TTS] Essai voix={attempt_voice} (tentative {attempt}/3)...")
                audio_bytes, words = asyncio.run(_stream_once(text, attempt_voice, rate))
                if audio_bytes:
                    with open(out_path, "wb") as f:
                        f.write(audio_bytes)
                    print(f"[TTS] ✓ Voix {attempt_voice} OK ({len(audio_bytes)} octets).")
                    return str(out_path), words
            except Exception as e:
                last_error = e
                print(f"[TTS] Échec avec {attempt_voice} (essai {attempt}) : {e}")
                time.sleep(2 * attempt)  # pause 2s, 4s, 6s avant de réessayer

    raise RuntimeError(f"TTS échoué sur toutes les voix : {last_error}")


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
