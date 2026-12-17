import shutil
import subprocess
import wave
from pathlib import Path


def have_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def need_ffmpeg() -> None:
    if not have_ffmpeg():
        raise SystemExit("ffmpeg/ffprobe not found. Install it (macOS: brew install ffmpeg; Windows: winget install Gyan.FFmpeg).")


def duration(path: Path) -> float:
    path = Path(path)
    if path.suffix == ".wav":
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / w.getframerate()
    need_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def ffmpeg(*args: str, cwd: Path | None = None) -> None:
    need_ffmpeg()
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()}")
