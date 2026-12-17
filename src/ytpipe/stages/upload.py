"""Stage 8: upload. Refuses to run until YOU approve (`ytpipe approve`); dry_run by default."""
import json
from datetime import datetime, timedelta, timezone

from ..state import NeedsInput


def build_request(run, cfg) -> dict:
    meta, up = run.load("metadata.json"), cfg["upload"]
    status = {"privacyStatus": up["privacy"], "selfDeclaredMadeForKids": False}
    hour = up.get("publish_at_utc_hour")
    slot = run.p("publish_at.json")
    if slot.exists():  # batch schedule wins over the config default
        status.update(privacyStatus="private", publishAt=json.loads(slot.read_text())["publish_at"])
    elif hour is not None:
        when = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=hour, minute=0, second=0, microsecond=0)
        status.update(privacyStatus="private", publishAt=when.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    return {
        "snippet": {"title": meta["title"], "description": meta["description_full"],
                    "tags": meta["tags"], "categoryId": up["category_id"],
                    "defaultLanguage": cfg["channel"]["language"]},
        "status": status,
    }


def run(run, cfg):
    if not run.p("approved.flag").exists():
        raise NeedsInput("Watch final.mp4, then approve with: ytpipe approve <run>")
    meta_file = run.p("meta.json")
    if meta_file.exists() and not run.p("publish_at.json").exists():
        batch = json.loads(meta_file.read_text()).get("batch")
        if batch:
            raise NeedsInput(f"Assign a release slot first: ytpipe batch schedule {batch}")
    body = build_request(run, cfg)
    if cfg["upload"]["dry_run"]:
        run.save("upload.json", {"dry_run": True, "request": body})
        return
    from googleapiclient.http import MediaFileUpload

    from ..providers.google_auth import youtube_service

    yt = youtube_service()
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(run.p("final.mp4")), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(run.p("thumbnail.png")))).execute()
    run.save("upload.json", {"dry_run": False, "video_id": vid, "request": body})
