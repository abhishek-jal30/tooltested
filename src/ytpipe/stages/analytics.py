"""Stage 9: pull stats for uploaded videos into data/learn.json, which research reads next time."""
import json

from ..config import ROOT


def run(run, cfg):
    up = run.load("upload.json")
    if up.get("dry_run") or "video_id" not in up:
        run.save("analytics.json", {"skipped": "dry run or not uploaded yet"})
        return
    from ..providers.google_auth import youtube_service

    item = youtube_service().videos().list(part="statistics,snippet", id=up["video_id"]).execute()["items"][0]
    st = item["statistics"]
    row = {"video_id": up["video_id"], "title": item["snippet"]["title"],
           "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
           "comments": int(st.get("commentCount", 0))}
    run.save("analytics.json", row)
    f = ROOT / "data" / "learn.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rows = [r for r in rows if r["video_id"] != row["video_id"]] + [row]
    f.write_text(json.dumps(rows, indent=2))
