"""Stage 4: one narration clip per scene; its duration drives all later timing."""
from ..media import duration
from ..providers.tts import get_tts


def run(run, cfg):
    tts = get_tts(cfg)
    pad = cfg["video"]["scene_pad_seconds"]
    timings, t = [], 0.0
    for s in run.load("script.json"):
        audio = run.p("audio", f"scene_{s['id']:02d}{tts.ext}")
        tts.synth(s["narration"], audio)
        d = duration(audio) + pad
        timings.append({"id": s["id"], "audio": str(audio.relative_to(run.root)), "start": round(t, 3), "duration": round(d, 3)})
        t += d
    run.save("timings.json", timings)
