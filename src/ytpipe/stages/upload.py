"""Stage 8: upload. Refuses to run until YOU approve (`ytpipe approve`); dry_run by default."""
import json
from datetime import datetime, timedelta, timezone

from ..state import NeedsInput


def build_request(run, cfg) -> dict:
    meta, up = run.load("metadata.json"), cfg["upload"]
    status = {"privacyStatus": up["privacy"], "selfDeclaredMadeForKids": bool(up.get("made_for_kids", False))}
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
    prior = run.load("upload.json") if run.p("upload.json").exists() else {}
    if prior.get("video_id"):  # never post the same video twice, even if a later step failed
        print(f"Already uploaded as https://youtu.be/{prior['video_id']}; not uploading again.")
        return
    body = build_request(run, cfg)
    if cfg["upload"]["dry_run"]:
        run.save("upload.json", {"dry_run": True, "request": body})
        return
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    from ..config import token_file
    from ..providers.google_auth import youtube_service

    yt = youtube_service(token_file(cfg))
    want = cfg["upload"].get("channel_id")
    if not want:
        raise SystemExit("Set upload.channel_id in config/channel.toml (the UC... id of the channel to upload to) "
                         "so a sign-in to the wrong channel can never publish there.")
    mine = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    got = [(c["id"], c["snippet"]["title"]) for c in mine]
    if want not in [cid for cid, _ in got]:
        raise SystemExit(f"Refusing to upload: this Google sign-in controls {got or 'no channel'}, not {want}. "
                         f"Delete secrets/{token_file(cfg).name} and sign in again, choosing the right channel.")
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(run.p("final.mp4")), chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    record = {"dry_run": False, "video_id": vid, "request": body, "thumbnail_set": False}
    run.save("upload.json", record)  # saved first: a failure below must not cause a duplicate upload
    print(f"Uploaded: https://youtu.be/{vid}", flush=True)
    try:
        yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(run.p("thumbnail.png")))).execute()
        record["thumbnail_set"] = True
    except HttpError as e:
        record["thumbnail_error"] = str(getattr(e, "reason", e))
        print(f"WARNING: video uploaded, but the custom thumbnail was refused ({record['thumbnail_error']}). "
              "Custom thumbnails need a phone-verified channel (youtube.com/verify); then set thumbnail.png "
              "in YouTube Studio.", flush=True)
    run.save("upload.json", record)
