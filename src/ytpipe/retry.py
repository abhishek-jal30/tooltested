"""Small retry helper for flaky network calls (YouTube API, edge-tts, LLM JSON replies)."""
import time


def retry(fn, *, attempts: int = 3, base_delay: float = 2.0, retry_on=(Exception,), what: str = "call",
          sleep=None):
    """Call fn(); on an exception in `retry_on`, wait base_delay * 2**n and try again, up to `attempts` times."""
    sleep = sleep or time.sleep
    for i in range(attempts):
        try:
            return fn()
        except retry_on as e:
            if i == attempts - 1:
                raise
            delay = base_delay * 2 ** i
            print(f"[retry] {what} failed ({type(e).__name__}: {str(e)[:150]}); retry {i + 2}/{attempts} in {delay:.0f}s",
                  flush=True)
            sleep(delay)
