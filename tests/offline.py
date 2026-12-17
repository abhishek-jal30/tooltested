"""Keep tests offline and free, whatever config/channel.toml and the environment say."""
import copy
import os

from ytpipe.config import load_config

# Research calls the real YouTube API when this is set; tests must never spend quota.
os.environ.pop("YOUTUBE_API_KEY", None)
os.environ.pop("YTPIPE_CHANNEL", None)


def offline_config(channel: str | None = None) -> dict:
    """Mock providers, dry-run uploads, and both originality gates ON so the gate tests test them; tests that need a gate
    off turn it off themselves."""
    cfg = copy.deepcopy(load_config(channel=channel))
    cfg["providers"].update(llm="mock", tts="mock", images="mock")
    cfg["review"].update(require_notes=True, require_demo=True)
    cfg["upload"]["dry_run"] = True  # never touch the real channel, whatever channel.toml says
    return cfg
