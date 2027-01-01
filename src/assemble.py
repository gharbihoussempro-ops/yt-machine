"""Assembler — one ffmpeg command turns stills + audio into the final Short."""
from __future__ import annotations

import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image

from .config import FPS, H, W
from .utils import log


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def build_overlay_track(hook_png: str | None, caption_pngs: list[str],
                        times: list[tuple[float, float]], duration: float,
                        work: Path) -> str:
    """Compose overlay segment PNGs (hook/title + captions) + concat list."""
    # Hook affiché de 0.00s à 2.60s exactement (aucun délai au démarrage)
    hook_end = min(2.6, duration)
    marks = {0.0, duration, hook_end}
    for t0, t1 in times:
        marks.add(max(0.0, t0))
        marks.add(min(t1, duration))
    marks = sorted(m for m in marks if 0.0 <= m < duration)

    hook = Image.open(hook_png).convert("RGBA") if hook_png else None
    caps = [Image.open(p).convert("RGBA") for p in caption_pngs]

    lines: list[str] = []
    last_name = ""
    for a, b in zip(marks, marks[1:]):
        mid = (a + b) / 2.0
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if hook is not None and 0.0 <= mid <= hook_end:
            canvas = Image.alpha_composite(canvas, hook)
        for img, (t0, t1) in zip(caps, times):
            if t0 <= mid <= t1:
                canvas = Image.alpha_composite(canvas, img)
        last_name = f"ovl_{len(lines):02d}.png"
        canvas.save(work / last_name)
        lines.append(f"file '{last_name}'\nduration {b - a:.3f}")
    if not lines:
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        last_name = "ovl_00.png"
        canvas.save(work / last_name)
        lines = [f"file '{last_name}'\nduration {duration:.3f}"]
    lines.append(f"file '{last_name}'")
    (work / "ovl_list.txt").write_text("\n".join(lines) + "\n")
    return str(work / "ovl_list.txt")


def render(background: str, hook_png: str | None, caption_pngs: list[str],
           caption_times: list[tuple[float, float]],
           voice: str, music: str, out_path: str, duration: float,
           work_dir: Path) -> str:
    """Build and run the ffmpeg command. Returns the mp4 path."""
    zoom = 1.12
    frames = max(int(duration * FPS), FPS)

    ovl_list = build_overlay_track(hook_png, caption_pngs, caption_times,
                                   duration, Path(work_dir))

    # Zoom aller-retour (sinus) : commence à 1.00, zoome à 1.12 au milieu,
    # puis revient à 1.00 sur la dernière image => boucle visuelle invisible.
    vf = (f"scale={int(W * 1.5)}:{int(H * 1.5)},"
          f"zoompan=z='1+({zoom}-1)*sin(PI*on/{frames})':d={frames}:"
          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
          f"s={W}x{H}:fps={FPS}[bg];"
          f"[1:v]fps={FPS},format=rgba[ovl];"
          f"[bg][ovl]overlay=0:0,format=yuv420p[vout]")

    # Entrée rapide (0.4s) et sortie très courte (0.25s) pour enchaîner
    # immédiatement sur le début sans blanc sonore.
    afilter = ("[3:a]volume=0.16,afade=t=in:d=0.4[m];"
               f"[2:a][m]amix=inputs=2:duration=first:dropout_transition=2,"
               f"afade=t=out:st={max(0.0, duration - 0.25):.2f}:d=0.25[aout]")

    cmd = [ffmpeg_exe(), "-y", "-nostdin",
           "-i", background,
           "-f", "concat", "-safe", "0", "-i", ovl_list,
           "-i", voice, "-i", music,
           "-filter_complex", vf + ";" + afilter,
           "-map", "[vout]", "-map", "[aout]",
           "-t", f"{duration:.2f}",
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
           "-crf", "22",
           "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", "-r", str(FPS),
           out_path]

    log("   ffmpeg: assembling video…")
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900,
                          stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + proc.stderr[-1500:])
    return out_path
