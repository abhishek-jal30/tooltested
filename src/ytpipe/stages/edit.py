"""Stage 6: assemble final.mp4 (scene clips -> concat -> soft subtitles) with ffmpeg."""
import re

from ..media import ffmpeg, need_ffmpeg
from .review import demo_path


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_srt(scenes: list[dict], timings: list[dict], chunk_words: int = 10) -> str:
    out, n = [], 1
    for s, t in zip(scenes, timings):
        words = s["narration"].split()
        chunks = [words[i:i + chunk_words] for i in range(0, len(words), chunk_words)] or [[]]
        speech = t["duration"]
        cursor = t["start"]
        for c in chunks:
            span = speech * len(c) / max(len(words), 1)
            out.append(f"{n}\n{srt_time(cursor)} --> {srt_time(cursor + span)}\n{' '.join(c)}\n")
            cursor += span
            n += 1
    return "\n".join(out)


LANG3 = {"en": "eng", "hi": "hin"}


def ken_burns(scene_id: int, frames: int, w: int, h: int, fps: int) -> str:
    """Slow zoom or pan over a still image; the move changes from scene to scene."""
    c = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    moves = [
        (f"1+0.10*on/{frames}", *c),                                     # zoom in
        (f"1.10-0.10*on/{frames}", *c),                                  # zoom out
        ("1.10", f"(iw-iw/zoom)*on/{frames}", c[1]),                     # pan left to right
        ("1.10", f"(iw-iw/zoom)*(1-on/{frames})", c[1]),                 # pan right to left
    ]
    z, x, y = moves[scene_id % len(moves)]
    return (f"scale={2 * w}:{2 * h},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},"
            f"format=yuv420p")


def run(run, cfg):
    need_ffmpeg()
    w, h, fps = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    scenes, timings = run.load("script.json"), run.load("timings.json")
    story = cfg.get("format", {}).get("kind") == "story"
    animated = cfg.get("format", {}).get("kind") == "animated"
    clips = []
    for s, t in zip(scenes, timings):
        out = run.p("clips", f"scene_{s['id']:02d}.mp4")
        if animated:  # already rendered with its narration by the visuals stage
            if not out.exists():
                raise SystemExit(f"Missing {out}: re-run from visuals.")
            clips.append(out)
            continue
        audio, dur = str(run.root / t["audio"]), str(t["duration"])
        demo = demo_path(run, s["id"])
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-ar", "44100", "-ac", "2"]
        if demo.exists():
            vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                  f"tpad=stop_mode=clone:stop_duration=120,format=yuv420p")
            ffmpeg("-i", str(demo), "-i", audio, "-vf", vf, "-af", "apad", "-t", dur,
                   "-map", "0:v", "-map", "1:a", *enc, str(out))
        elif story:
            frame = run.p("frames", f"scene_{s['id']:02d}.png")
            frames = int(t["duration"] * fps) + 1
            ffmpeg("-i", str(frame), "-i", audio, "-filter_complex",
                   f"[0:v]{ken_burns(s['id'], frames, w, h, fps)}[v]", "-map", "[v]", "-map", "1:a",
                   "-af", "apad", "-t", dur, *enc, str(out))
        else:
            frame = run.p("frames", f"scene_{s['id']:02d}.png")
            ffmpeg("-loop", "1", "-framerate", str(fps), "-i", str(frame), "-i", audio, "-af", "apad",
                   "-t", dur, *enc, str(out))
        clips.append(out)

    listing = run.p("clips", "list.txt")
    listing.write_text("".join(f"file '{c.name}'\n" for c in clips))
    joined = run.p("clips", "joined.mp4")
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(joined))

    music = cfg["video"].get("music_file")
    if music:
        from pathlib import Path

        from ..config import ROOT
        mp = Path(music) if Path(music).is_absolute() else ROOT / music
        if not mp.exists():
            raise SystemExit(f"video.music_file not found: {mp}")
        mixed = run.p("clips", "with_music.mp4")
        vol = cfg["video"].get("music_volume", 0.12)
        ffmpeg("-i", str(joined), "-stream_loop", "-1", "-i", str(mp), "-filter_complex",
               f"[1:a]volume={vol}[m];[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
               "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-ar", "44100", str(mixed))
        joined = mixed

    lang = LANG3.get(cfg["channel"].get("language", "en"), "eng")
    srt = run.p("captions.srt")
    srt.write_text(build_srt(scenes, timings), encoding="utf-8")  # ffmpeg reads SRT as UTF-8
    ffmpeg("-i", str(joined), "-i", str(srt), "-c", "copy", "-c:s", "mov_text",
           "-metadata:s:s:0", f"language={lang}", "-metadata:s:a:0", f"language={lang}", str(run.p("final.mp4")))
