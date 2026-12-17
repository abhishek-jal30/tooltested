# ytpipe runbook (Tool Tested)

How to run the channel week to week on this Windows machine. Commands are PowerShell, run from the
project folder:

```powershell
cd "$HOME\Documents\Faceless YT\faceless-yt\faceless-yt"
```

API keys come from your Windows user environment variables (`YOUTUBE_API_KEY`, `ANTHROPIC_API_KEY`),
so any new terminal already has them. Never paste a key into a command or a chat.

## The weekly loop (about 1 hour of your time)

| When | What | Command |
|---|---|---|
| Once a week | Make 3 videos in one go | `.\.venv\Scripts\ytpipe.exe batch new wk2 -n 3` then `.\.venv\Scripts\ytpipe.exe batch run wk2` |
| Same day | Watch each `final.mp4` fully, read `script.json` | see "Reviewing a video" |
| Same day | Approve the good ones (only you) | `.\.venv\Scripts\ytpipe.exe approve 2026-12-18-wk1-1` |
| Same day | Give approved videos release slots | `.\.venv\Scripts\ytpipe.exe batch schedule wk2 --days mon,wed,fri` |
| Same day | Upload them (private, scheduled) | `.\.venv\Scripts\ytpipe.exe batch run wk2` |
| After each upload | Thumbnail, visibility check in Studio | see "After an upload" |
| A week later | Pull stats so research learns | `.\.venv\Scripts\ytpipe.exe run <run> --from analytics` |

Use a new batch name each week (`wk2`, `wk3`, ...). `batch status wk2` shows where every video is.
Run folders live in `runs\<date>-<batch>-<n>\`.

### What the batch does

1. **Research once** for the whole batch: finds outlier videos in the niche (views far above the
   channel's size) and asks Claude for 5 new ideas. Topics already made in `runs\` are excluded.
   Each video gets a different idea; read them in `runs\<...>-1\research\ideas.json`.
2. **Script** per video (no-notes mode: general explainer, no first person, no invented numbers).
3. **Voice** (edge-tts), **visuals** (slides), **edit** (ffmpeg), **package** (titles, description,
   chapters, tags, thumbnail).
4. Stops at **upload** until you approve.

To swap a video's topic before its script is written: run `batch run wk2 --until research`, edit
`idea.json` in that run (copy another entry from `research\ideas.json`), then `batch run wk2`.
To redo a finished video from a stage: `.\.venv\Scripts\ytpipe.exe run <run> --from script`.

## Reviewing a video (do not skip)

The video goes out under your channel. Before `approve`:

- Watch `final.mp4` end to end with sound. Check that slides fit and the voice says nothing wrong.
- Read `script.json`. Look for invented facts, wrong file paths or commands, made-up numbers,
  prices, dates or quotes, and claims about tools you know are wrong. Fix the scene text and re-run
  `--from voice`, or ask Claude Code to fix it.
- Check `metadata.json`: title, description, tags. `thumbnail.png` is the custom thumbnail.

If a video is not good enough, don't approve it. An unapproved run never uploads.

## Uploading

- `dry_run = false` in `config\channel.toml`: uploads are real. Set it to `true` to rehearse.
- Every upload is **private with a scheduled publish time** (`publishAt`). Batch videos use their
  slot from `batch schedule`, and single runs go out the next day at `publish_at_utc_hour` (14:00
  UTC = 19:30 India = 09:00 New York).
- **Channel guard:** the upload refuses to run unless the signed-in channel is
  `upload.channel_id` (Tool Tested). If you see `Refusing to upload: this Google sign-in controls
  ...`, delete `secrets\token.json` and sign in again.
- **Sign-in:** the first upload, and again after the token expires (every 7 days while the Google
  app is in "Testing"), prints a Google link and does not open a browser by itself. Copy it into the
  **green "T" Chrome profile**
  (tooltested01) and pick **Tool Tested**. Your default profile is the personal "Abhishek Jaiswal"
  channel, and the guard will refuse it. Keep the terminal open until "The authentication flow has
  completed".
- A run is never uploaded twice: once `upload.json` has a `video_id`, re-running skips the upload.

## After an upload (YouTube Studio, Tool Tested channel)

1. **Thumbnail:** until the channel is phone-verified (youtube.com/verify), the API refuses custom
   thumbnails. Upload `thumbnail.png` in Studio, under Content, then the video, then Thumbnail.
2. **Publish check:** after the scheduled time, confirm the video is Public. Unverified Google API
   projects can lock API uploads to private. If so, set it to Public in Studio, or apply for the
   YouTube API audit (Google Cloud console, YouTube Data API, "API audit" form).
3. **Altered content:** the voice is synthetic and the slides are generated. Studio asks about
   "altered or synthetic content" only for realistic people, places or events. These explainers
   normally answer "No", but answer honestly per video.

## Analytics

The `analytics` stage runs right after upload, when there are no views yet. Re-run it after a week:

```powershell
.\.venv\Scripts\ytpipe.exe run 2026-12-17-video-1 --from analytics
```

Results go to `data\learn.json`, and the next research pass reads the last 10 rows. Use YouTube
Studio for retention, CTR and traffic sources; the pipeline only stores views, likes and comments.

## Limits and costs

- **YouTube quota:** 10,000 units a day, reset at midnight Pacific. A research pass costs about
  500. Uploads cost far more than reads; see the Quotas page of the YouTube Data API in Cloud
  Console. If you hit `quotaExceeded`, wait for the reset.
- **Claude:** every script, research pass and package uses your Anthropic credit. Check spend at
  console.anthropic.com, under Usage and Billing.
- **edge-tts** is free but unofficial. If it fails three times, try later.

## When something breaks

| Message | Fix |
|---|---|
| `Refusing to upload: this Google sign-in controls [...]` | Wrong channel. Delete `secrets\token.json`, re-run, and sign in in the green "T" profile choosing Tool Tested |
| `Access blocked: ytpipe has not completed the Google verification process` | Add the account under Google Auth Platform, then Audience, then Test users |
| `Saved Google sign-in expired` | Normal after 7 days in Testing; open the printed link in the green "T" profile |
| `custom thumbnail was refused` | Verify the channel by phone, then set the thumbnail in Studio |
| `quotaExceeded` | Daily YouTube quota used up; wait for midnight Pacific |
| `keyInvalid` / `API key not valid` | Update `YOUTUBE_API_KEY` in Windows Environment Variables, then open a new terminal |
| `Claude's reply was cut off at max_tokens` | Script too long; shorten `video.target_minutes` or re-run |
| `edge-tts failed 3 times` | TTS endpoint down; re-run later |
| `ffmpeg not found` | `winget install Gyan.FFmpeg`, then open a new terminal |
| `Assign a release slot first` | `batch schedule <batch>` before uploading batch videos |
| `Research returned N ideas but the batch has M videos` | Make the batch smaller or add `seed_queries` |

Real errors are printed in full; keys and tokens never are.

## More than one channel

`config/channel.toml` is Tool Tested. Each other channel has its own file in `config/channels/`, and
every command takes `--channel <name>`:

```powershell
.\.venv\Scripts\ytpipe.exe --channel bhakti batch new wk1 -n 3
```

Each channel keeps its own runs (`runs-bhakti\`), batches, stats and Google sign-in
(`secrets\token-bhakti.json`), and its own `upload.channel_id` guard. A new channel starts with
`dry_run = true` and an empty `channel_id`, so it cannot upload until you set both.

### Bhakti (story format)

- `format.kind = "story"`: Hindi narration (edge-tts `hi-IN-MadhurNeural`) over one illustration per
  scene, with a slow pan or zoom, Hindi subtitles, and an optional music bed (`video.music_file`).
- Recurring cast and art style live in `[story]` in `config/channels/bhakti.toml`. Every image prompt
  repeats them, so the characters stay recognisable.
- `providers.images = "mock"` draws free placeholder cards. A real image generator costs money per
  image and is chosen by you. Switching generator redraws every image on the next run.
- Check every episode for faithfulness to the traditional story and respectful depiction before approving.

## Rules that stay

- Only you approve videos. Claude Code never runs `ytpipe approve`.
- Never commit `secrets\`, `.env` or tokens. `git status` before every commit; `secrets\` is gitignored.
- Fully-AI mode is your choice (2026-12-17). YouTube's inauthentic-content policy targets mass-produced,
  repetitive videos. Keep topics distinct, check facts, and add your own notes in
  `inputs\notes.md` whenever you can: a script uses them when present, even with the gate off.
- Tests (offline, never upload): `$env:PYTHONPATH='src'; .\.venv\Scripts\python.exe -m unittest discover -s tests`

## Open to-dos

- Rotate the YouTube API key that was pasted in chat on 2026-12-17.
- Verify the Tool Tested channel by phone (custom thumbnails, longer videos).
