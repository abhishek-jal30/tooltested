# ytpipe - semi-automated faceless YouTube pipeline

Automates ~80% of a video: research -> script -> voice -> visuals -> edit -> package -> upload -> analytics.
You supply the 20% that makes each video original (notes, real screen demos, a final watch).

**Operating it week to week: see [docs/RUNBOOK.md](docs/RUNBOOK.md).**

**Originality gates:** YouTube demonetizes generic, repetitive, template-based mass-produced content
(July 2026 clarification of its inauthentic-content policy). Two gates in `config/channel.toml`,
`require_notes` and `require_demo`, require your own notes and screen demos. With both off, scripts
run in "no-notes mode": general explainers, no first-person claims, no invented numbers.

## Flow

```
ytpipe new my-topic          # creates runs/<date>-my-topic/
ytpipe run                   # research -> script   (stops: write inputs/notes.md first)
ytpipe run                   # script -> review      (stops: record demos listed in demo_brief.md)
ytpipe run                   # voice -> visuals -> edit -> package -> upload (stops: approve)
ytpipe approve && ytpipe run # upload, then analytics
```

| Stage | What it does | Needs |
|---|---|---|
| research | YouTube outlier search (views >> subs), LLM ranks ideas -> `idea.json` (edit to pick another) | `YOUTUBE_API_KEY`, LLM |
| script | scenes JSON from idea + **your notes** | LLM |
| review | writes `demo_brief.md`, waits for `inputs/demo/scene_NN.mp4` | you |
| voice | per-scene TTS, durations drive timing | TTS |
| visuals | slide PNGs per scene (Pillow) | Pillow |
| edit | demo clip or slide + narration per scene, concat, soft subtitles | ffmpeg |
| package | titles, description + chapters, tags, thumbnail | LLM, Pillow |
| upload | scheduled upload; blocked until `ytpipe approve`; `dry_run = true` by default | Google OAuth |
| analytics | stats -> `data/learn.json`, fed back into research | Google OAuth |

## Batch mode (weekly routine: 3 videos in one sitting)

```
ytpipe batch new wk1 -n 3        # 3 runs, each gets a different idea
ytpipe batch run wk1             # shared research once, then each run advances until it needs you
# write inputs/notes.md and record demos in each run, then:
ytpipe batch run wk1             # repeat until every run reaches "approve"
ytpipe batch status wk1          # table of stage / waiting reason per run
ytpipe approve <run>             # YOU, per video, after watching final.mp4
ytpipe batch schedule wk1 --days mon,wed,fri --hour 14
ytpipe batch run wk1             # uploads each approved run with its release slot
```

One waiting run never blocks the others. `approve` stays manual and per run. Releases are staggered
into free weekday slots (private + `publishAt`). Caveat: an unaudited Google API project may force
API uploads to private; then upload as private and set public in YouTube Studio, or apply for the
YouTube API audit.

## Setup

```bash
brew install ffmpeg                      # Windows: winget install Gyan.FFmpeg
python3 -m venv .venv && source .venv/bin/activate   # Windows: py -m venv .venv
pip install -e .                         # Windows: .\.venv\Scripts\pip install -e .
```

Defaults use **mock** providers (offline, no keys). To go real, edit `config/channel.toml`:
`llm = "anthropic"` (needs `ANTHROPIC_API_KEY`), `tts = "edge"`, set `YOUTUBE_API_KEY`, and put a Google
OAuth *Desktop app* client at `secrets/client_secret.json` (YouTube Data API v3 enabled), and set
`upload.channel_id` to your channel's `UC...` id (uploads refuse any other channel). The first upload
prints a sign-in link to open in the browser profile of the channel's account. Keep `dry_run = true`
until you've inspected `upload.json` from a dry run.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Render tests skip automatically until Pillow and ffmpeg are installed.

## Notes

- Disclose realistic synthetic/altered content in YouTube Studio where required.
- Don't copy others' videos or scripts. Research output is for spotting demand, not for reuse.
- `edge-tts` uses an unofficial endpoint; swap `providers/tts.py` for a paid TTS for production.
