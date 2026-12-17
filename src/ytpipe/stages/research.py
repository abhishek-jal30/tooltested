"""Stage 1: find outlier videos in the niche and propose ranked ideas.

Outlier = a recent video whose views are far above its channel's subscriber count, i.e. demand
that is not explained by an already-big channel. Needs YOUTUBE_API_KEY; falls back to mock ideas.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from ..config import learn_file
from ..providers.llm import get_llm
from ..retry import retry

API = "https://www.googleapis.com/youtube/v3"

SYSTEM = (
    "You are a YouTube strategist for a faceless channel about: {niche}. Audience: {countries}, {language}. "
    "From the outlier videos given, propose 5 ORIGINAL video ideas (not copies). {backing} Reply with JSON only: "
    '[{{"title": str, "angle": str, "query": str, "why_now": str}}].'
)
BACKING_NOTES = "Each must have a concrete angle the creator can back with a real demo or test."
BACKING_EXPLAINER = ("Each must be an explainer, comparison or how-to that can be made from well-established "
                     "general knowledge, with no personal test, benchmark or first-person experience.")


class _Transient(Exception):
    """A YouTube error worth retrying (5xx, 429)."""


HINTS = {
    "quotaExceeded": "The daily YouTube quota (10,000 units) is used up; one research run costs about 500. "
                     "It resets at midnight Pacific time.",
    "accessNotConfigured": "Enable 'YouTube Data API v3' in your Google Cloud project.",
    "keyInvalid": "YOUTUBE_API_KEY is wrong or was regenerated: update the environment variable.",
    "API_KEY_INVALID": "YOUTUBE_API_KEY is wrong or was regenerated: update the environment variable.",
}


def _get(path: str, params: dict) -> dict:
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"  # holds the key: never print or log it

    def call():
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode("utf-8", "replace"))["error"]
                msg = err.get("message", "")
                reasons = [x.get("reason", "") for x in err.get("errors", [])]
                reasons += [d.get("reason", "") for d in err.get("details", [])]
            except (ValueError, KeyError, TypeError, AttributeError):
                msg, reasons = e.reason, []
            if e.code >= 500 or e.code == 429:
                raise _Transient(f"HTTP {e.code} {msg}") from None
            if "API key not valid" in msg:
                reasons.append("keyInvalid")
            hint = next((HINTS[r] for r in reasons if r in HINTS), "")
            raise SystemExit(f"YouTube API '{path}' failed: HTTP {e.code} {'/'.join(filter(None, reasons))}: {msg}\n{hint}".rstrip())

    return retry(call, retry_on=(_Transient, urllib.error.URLError, TimeoutError), what=f"YouTube {path}")


def find_outliers(cfg: dict, key: str) -> list[dict]:
    rc = cfg["research"]
    after = (datetime.now(timezone.utc) - timedelta(days=rc["lookback_days"])).strftime("%Y-%m-%dT%H:%M:%SZ")
    video_ids: set[str] = set()
    for q in rc["seed_queries"]:
        res = _get("search", {
            "part": "snippet", "type": "video", "q": q, "order": "viewCount", "maxResults": 15,
            "publishedAfter": after, "regionCode": rc["region"], "relevanceLanguage": cfg["channel"]["language"],
            "key": key,
        })
        video_ids.update(i["id"]["videoId"] for i in res.get("items", []))
    ids = list(video_ids)
    vids = []
    for i in range(0, len(ids), 50):
        vids += _get("videos", {"part": "snippet,statistics", "id": ",".join(ids[i:i + 50]), "key": key})["items"]
    chan_ids = list({v["snippet"]["channelId"] for v in vids})
    subs = {}
    for i in range(0, len(chan_ids), 50):
        for c in _get("channels", {"part": "statistics", "id": ",".join(chan_ids[i:i + 50]), "key": key})["items"]:
            subs[c["id"]] = int(c["statistics"].get("subscriberCount", 0))
    rows = []
    for v in vids:
        views = int(v["statistics"].get("viewCount", 0))
        s = subs.get(v["snippet"]["channelId"], 0)
        ratio = views / max(s, 1000)
        if ratio >= rc["min_outlier_ratio"]:
            rows.append({"title": v["snippet"]["title"], "views": views, "channel_subs": s,
                         "ratio": round(ratio, 1), "url": f"https://youtu.be/{v['id']}"})
    return sorted(rows, key=lambda r: -r["ratio"])[:25]


def made_topics(run) -> list[str]:
    """Titles of ideas already chosen in other runs, so research does not propose them again."""
    titles = []
    for f in sorted(run.root.parent.glob("*/idea.json")):
        if f.parent == run.root:
            continue
        try:
            t = json.loads(f.read_text(encoding="utf-8")).get("title")
        except (ValueError, OSError, AttributeError):
            continue
        if t and t not in titles:
            titles.append(t)
    return titles


def run(run, cfg):
    key = os.environ.get("YOUTUBE_API_KEY")
    cached = run.p("research", "outliers.json")
    if key and cached.exists() and datetime.fromtimestamp(cached.stat().st_mtime).date() == datetime.now().date():
        print("[research] reusing today's YouTube results (no quota spent)", flush=True)
        outliers = run.load("research/outliers.json")
    else:
        outliers = find_outliers(cfg, key) if key else []
        run.save("research/outliers.json", outliers)

    lf = learn_file(cfg)
    learned = json.loads(lf.read_text(encoding="utf-8"))[-10:] if lf.exists() else []

    mock = [
        {"title": "I Let an AI Agent Do My Job for a Week (Honest Results)",
         "angle": "Timed test of an agent on real work tasks", "query": "AI agent do my job", "why_now": "mock"},
        {"title": "5 AI Workflows That Save Software Engineers 10 Hours a Week",
         "angle": "Before/after timings on real tasks", "query": "AI workflow developers", "why_now": "mock"},
        {"title": "Will AI Replace Junior Developers? What I Actually Saw",
         "angle": "Evidence from your own team/projects", "query": "AI replace developers", "why_now": "mock"},
    ]
    llm = get_llm(cfg)
    ideas = llm.complete(
        SYSTEM.format(niche=cfg["channel"]["niche"], countries=", ".join(cfg["channel"]["target_countries"]),
                      language=cfg["channel"].get("language_name", "English"),
                      backing=cfg["research"].get("idea_rules")
                      or (BACKING_NOTES if cfg["review"]["require_notes"] else BACKING_EXPLAINER)),
        f"Outlier videos:\n{json.dumps(outliers, indent=1)}\n\nOur past results (learn from them):\n{json.dumps(learned)}"
        f"\n\nTopics we already made or planned (do NOT propose these or close variants):\n"
        f"{json.dumps(made_topics(run), ensure_ascii=False)}",
        mock=mock, max_tokens=8000,  # non-Latin scripts (Hindi) use far more tokens per idea
    )
    run.save("research/ideas.json", ideas)
    run.save("idea.json", ideas[0])  # edit idea.json to choose a different one before the script stage
