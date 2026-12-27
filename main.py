#!/usr/bin/env python3
"""THE MACHINE — daily single-channel YouTube Short generator.

  python main.py                # render + upload
  python main.py --dry-run      # render only (no upload, no history)

Pipeline (only external calls: Edge-TTS voice + YouTube upload):
  topic → script → voice → captions → visuals → music → assemble → upload
"""
from __future__ import annotations

import argparse
import random
import sys
import traceback

from src import assemble, captions, history, metadata, music, scriptwriter, tts, visuals
from src.config import font_path, load_channel, work_dir
from src.utils import is_dry_run, log, step


def run() -> dict:
    cfg = load_channel()
    work = work_dir()
    rng = random.Random()
    dry = is_dry_run()

    log(f"\n{'=' * 60}\n🎬  {cfg['display_name']} — the machine\n{'=' * 60}")
    if dry:
        log("   DRY RUN: will render, will NOT upload, will NOT save history")

    with step("topic", "Pick today's topic from the offline bank"):
        script = scriptwriter.write_script(cfg)
        log(f"   topic: {script['title']}  [{script['topic_id']}]")
        log(f"   cycle: {history.current_cycle()} | used before: "
            f"{len(history.used_ids())}")

    text = tts.voiceover_text(script)
    with step("tts", "Synthesize neural voiceover (Edge-TTS, free)"):
        voice_path, words = tts.synthesize(text, cfg["voice"],
                                           cfg.get("voice_rate", "+0%"),
                                           work / "voice.mp3")
        log(f"   {len(text.split())} words → {len(words)} timed words")

    with step("captions", "Group words into on-screen chunks"):
        chunks = captions.build_chunks(words)
        duration = captions.total_duration(chunks)
        log(f"   {len(chunks)} chunks | duration: {duration:.1f}s")

    fp = font_path(cfg)
    font_conf = (fp, int(cfg.get("caption_size", 92)))

    with step("visuals", "Render background + caption cards (Pillow)"):
        bg = visuals.render_background(
            cfg,
            work / "bg.png",
            seed=rng.randint(1, 10**6),
            topic=script["title"],
        )
        pngs, times = [], []
        for i, ch in enumerate(chunks):
            p = visuals.render_caption(cfg, ch["text"],
                                       work / f"cap_{i:02d}.png", font_conf)
            pngs.append(str(p))
            times.append((max(0.0, ch["start"] - 0.08), ch["end"] + 0.12))
        hook = visuals.render_hook_title(cfg, script["title"],
                                         work / "hook.png", font_conf)

    with step("music", "Synthesize ambient track (local, copyright-free)"):
        mus = music.render_ambient(duration, work / "music.wav",
                                   seed=rng.randint(1, 10**6))

    with step("assemble", "Assemble final video (ffmpeg)"):
        video = assemble.render(str(bg), str(hook), pngs, times,
                                voice_path, mus, str(work / "video.mp4"),
                                duration + 0.3, work)
        log(f"   ✓ {video}")

    meta = metadata.build_metadata(cfg, script, rng)
    log(f"\n📝  title: {meta['title']}")

    video_id = None
    if not dry:
        with step("upload", "Upload to YouTube (Data API v3)"):
            from src import youtube
            video_id = youtube.upload(cfg, video, meta)
        with step("history", "Mark topic as used"):
            history.mark_used(script["topic_id"])
    else:
        log("\n⏭️  DRY RUN — upload + history skipped")

    log(f"\n{'=' * 60}\n✅  DONE  topic={script['topic_id']}  "
        f"video_id={video_id}\n{'=' * 60}")
    return {"topic": script["topic_id"], "video_id": video_id,
            "dry_run": dry, "video": str(video)}


def main() -> int:
    ap = argparse.ArgumentParser(description="run the machine")
    ap.add_argument("--dry-run", action="store_true",
                    help="render only — no upload, no history")
    args = ap.parse_args()
    if args.dry_run:
        import os
        os.environ["DRY_RUN"] = "1"
    try:
        run()
        return 0
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
