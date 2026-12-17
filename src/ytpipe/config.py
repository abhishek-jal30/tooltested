import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHANNEL = "tooltested"


def load_config(path: Path | None = None, channel: str | None = None) -> dict:
    """config/channel.toml is the default channel; config/channels/<name>.toml are the others."""
    channel = channel or os.environ.get("YTPIPE_CHANNEL") or None
    if path is None:
        if channel and channel != DEFAULT_CHANNEL:
            path = ROOT / "config" / "channels" / f"{channel}.toml"
            if not path.exists():
                names = sorted(p.stem for p in (ROOT / "config" / "channels").glob("*.toml"))
                raise SystemExit(f"No channel '{channel}'. Known: {[DEFAULT_CHANNEL, *names]}")
        else:
            path = ROOT / "config" / "channel.toml"
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_channel"] = channel or DEFAULT_CHANNEL
    return cfg


def is_default(cfg: dict) -> bool:
    return cfg.get("_channel", DEFAULT_CHANNEL) == DEFAULT_CHANNEL


def suffix(cfg: dict) -> str:
    return "" if is_default(cfg) else f"-{cfg['_channel']}"


def runs_dir(cfg: dict) -> Path:
    return ROOT / f"runs{suffix(cfg)}"


def batches_dir(cfg: dict) -> Path:
    return ROOT / f"batches{suffix(cfg)}"


def token_file(cfg: dict) -> Path:
    """Each channel keeps its own Google sign-in, so one channel's token can never upload to another."""
    return ROOT / "secrets" / f"token{suffix(cfg)}.json"


def learn_file(cfg: dict) -> Path:
    return ROOT / "data" / f"learn{suffix(cfg)}.json"
