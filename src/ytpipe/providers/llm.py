import json
import os
import re

from ..retry import retry


def extract_json(text: str):
    """Pull the first JSON object/array out of an LLM reply (handles ``` fences)."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.M)
    start = min((i for i in (text.find("{"), text.find("[")) if i != -1), default=-1)
    if start == -1:
        raise ValueError(f"No JSON in LLM reply: {text[:200]!r}")
    obj, _ = json.JSONDecoder().raw_decode(text[start:])
    return obj


class MockLLM:
    """Returns the canned `mock` payload each stage supplies. Lets the whole pipeline run offline."""

    def complete(self, system: str, prompt: str, mock=None, max_tokens: int = 4096):
        return mock


class AnthropicLLM:
    def __init__(self, model: str):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("ANTHROPIC_API_KEY is not set (or set providers.llm = \"mock\").")
        import anthropic

        self.client = anthropic.Anthropic(max_retries=4)  # SDK retries 429/5xx/connection errors with backoff
        self.model = model

    def complete(self, system: str, prompt: str, mock=None, max_tokens: int = 4096):
        def call():
            msg = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
            if msg.stop_reason == "max_tokens":  # retrying would cut off at the same place
                raise RuntimeError(f"Claude's reply was cut off at max_tokens={max_tokens}, so its JSON is incomplete. "
                                   "Raise max_tokens for this stage or shorten video.target_minutes.")
            return extract_json("".join(b.text for b in msg.content if b.type == "text"))

        return retry(call, attempts=2, base_delay=1.0, retry_on=(ValueError,), what="Claude JSON reply")


def get_llm(cfg: dict):
    kind = cfg["providers"]["llm"]
    if kind == "mock":
        return MockLLM()
    if kind == "anthropic":
        return AnthropicLLM(cfg["providers"]["llm_model"])
    raise SystemExit(f"Unknown llm provider: {kind}")
