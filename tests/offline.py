"""Keep tests offline and free, whatever config/channel.toml and the environment say."""
import copy
import os

from ytpipe.config import load_config

# Research calls the real YouTube API when this is set; tests must never spend quota.
os.environ.pop("YOUTUBE_API_KEY", None)


def offline_config() -> dict:
    cfg = copy.deepcopy(load_config())
    cfg["providers"].update(llm="mock", tts="mock")
    return cfg
