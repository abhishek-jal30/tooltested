import asyncio
import math
import struct
import wave
from pathlib import Path


class MockTTS:
    """Writes silence sized to the text (~2.5 words/sec). Offline, stdlib only."""

    ext = ".wav"

    def synth(self, text: str, out: Path) -> None:
        seconds = max(1.0, len(text.split()) / 2.5)
        rate = 22050
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(struct.pack("<h", 0) * math.ceil(seconds * rate))


class EdgeTTS:
    """Free neural voices via the `edge-tts` package (unofficial Microsoft endpoint)."""

    ext = ".mp3"

    def __init__(self, voice: str):
        self.voice = voice

    def synth(self, text: str, out: Path) -> None:
        import edge_tts

        asyncio.run(edge_tts.Communicate(text, self.voice).save(str(out)))


def get_tts(cfg: dict):
    kind = cfg["providers"]["tts"]
    if kind == "mock":
        return MockTTS()
    if kind == "edge":
        return EdgeTTS(cfg["providers"]["tts_voice"])
    raise SystemExit(f"Unknown tts provider: {kind}")
