import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_config(path: Path | None = None) -> dict:
    path = path or ROOT / "config" / "channel.toml"
    with open(path, "rb") as f:
        return tomllib.load(f)
