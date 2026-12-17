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


def run(run, cfg):
    need_ffmpeg()
    w, h, fps = cfg["video"]["width"], cfg["video"]["height"], cfg["video"]["fps"]
    scenes, timings = run.load("script.json"), run.load("timings.json")
    clips = []
    for s, t in zip(scenes, timings):
        out = run.p("clips", f"scene_{s['id']:02d}.mp4")
        audio, dur = str(run.root / t["audio"]), str(t["duration"])
        demo = demo_path(run, s["id"])
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-ar", "44100", "-ac", "2"]
        if demo.exists():
            vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                  f"tpad=stop_mode=clone:stop_duration=120,format=yuv420p")
            ffmpeg("-i", str(demo), "-i", audio, "-vf", vf, "-af", "apad", "-t", dur,
                   "-map", "0:v", "-map", "1:a", *enc, str(out))
        else:
            frame = run.p("frames", f"scene_{s['id']:02d}.png")
            ffmpeg("-loop", "1", "-framerate", str(fps), "-i", str(frame), "-i", audio, "-af", "apad",
                   "-t", dur, *enc, str(out))
        clips.append(out)

    listing = run.p("clips", "list.txt")
    listing.write_text("".join(f"file '{c.name}'\n" for c in clips))
    joined = run.p("clips", "joined.mp4")
    ffmpeg("-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(joined))

    srt = run.p("captions.srt")
    srt.write_text(build_srt(scenes, timings), encoding="utf-8")  # ffmpeg reads SRT as UTF-8
    ffmpeg("-i", str(joined), "-i", str(srt), "-c", "copy", "-c:s", "mov_text",
           "-metadata:s:s:0", "language=eng", str(run.p("final.mp4")))
