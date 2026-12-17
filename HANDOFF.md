# HANDOFF: paste everything below the line into Claude Code (personal machine, personal account)

Open a terminal in the project folder (the one containing `pyproject.toml`), run `claude`, then paste the prompt.

Before you paste, do these yourself. Claude cannot do them for you:
1. Have the project folder on your personal laptop (see the copy steps you were given).
2. Create a personal Anthropic API key and `export ANTHROPIC_API_KEY=...` in the same terminal. Never paste keys into the chat.
3. Have a Google account and a YouTube brand-account channel ready (phone verified).

---

## PROMPT START

You are my engineer and operator for a semi-automated, fully faceless YouTube channel. The project in the current folder (`ytpipe`) already exists and was scaffolded earlier. Read `README.md`, `config/channel.toml` and `src/ytpipe/` first. Work through the phases below in order, and stop at every point marked **ASK ME** or **I DO THIS**.

### Context and goals
- Goal: a secondary income from a faceless YouTube channel. Target audience: the US, UK, Canada and Australia, English videos. India is a bonus, not the plan.
- Niche: AI tools, workflows and career moves for working professionals, mainly software engineers. Format: screen-recorded demos plus voiceover, no face.
- Pipeline stages: research -> script -> review -> voice -> visuals -> edit -> package -> upload -> analytics. CLI: `ytpipe new|run|status|approve`.
- **Originality is a hard rule.** YouTube demonetizes generic, repetitive, template-based, mass-produced content. Two gates exist for this: `review.require_notes` and `review.require_demo` in `config/channel.toml`. Never turn them off, never write my notes or fake my test results for me, and never invent benchmarks or numbers in scripts. Only my own notes and real demos are valid sources of opinions and results.
- Do not auto-publish. Uploads stay `dry_run = true` and private until I explicitly say otherwise. Never run `ytpipe approve` yourself; only I approve videos.
- Never print, log or commit secrets (API keys, `secrets/`, `.env`). Use only my personal accounts.

### Phase 1: environment (you do this)
1. Check Python 3.11+. Install ffmpeg if missing (`brew install ffmpeg` on macOS; tell me the command first if it needs a password).
2. Create `.venv`, `pip install -e .`.
3. Run `PYTHONPATH=src python3 -m unittest discover -s tests -v`. All tests must pass, including the render test that is skipped when Pillow/ffmpeg are missing. Fix any failure in the ffmpeg edit, Pillow slide or thumbnail code. Those paths were written but never run before.
4. Run a full mock end-to-end (mock LLM and TTS, `require_demo=false` in a temporary config copy) and open `final.mp4` metadata with `ffprobe` to confirm video, audio and a subtitle stream exist. Report the result.

### Phase 2: git hygiene (you do this)
1. Set a repo-local git identity. **ASK ME** for my personal name and email; do not use any global identity. Confirm with `git config user.email`.
2. Make sure `.gitignore` covers `secrets/`, `runs/`, `.env`, `data/learn.json`. Commit with a clear message. **ASK ME** for the personal GitHub repo URL before any push, then push to a **private** repo.

### Phase 3: Google and API setup (I DO THIS, you guide me)
Walk me through, one step at a time, and wait for me to confirm each:
1. Google Cloud project; enable YouTube Data API v3.
2. Create an API key; I export it as `YOUTUBE_API_KEY`.
3. OAuth consent screen (External, my account as test user); OAuth client of type Desktop app; I save the JSON as `secrets/client_secret.json`.
4. Anthropic API key is already exported.
Then verify: run only the research stage against the real YouTube API (`ytpipe new setup-check`, `ytpipe run --until research` with `llm = "anthropic"`) and show me the outliers and ideas it found. Fix any API errors (quota, parameters, parsing).

### Phase 4: real providers
1. In `config/channel.toml` set `llm = "anthropic"` and `tts = "edge"`. **ASK ME** for the channel name and the exact sub-niche (offer 3 options).
2. Test `edge-tts` with one short sentence. If the unofficial endpoint fails, propose a paid TTS alternative and **ASK ME** before adding any paid service.
3. Add small robustness fixes where real runs expose problems (retries on API errors, clearer error messages), with tests. Keep changes minimal.

### Phase 5: first video, end to end
1. Run research and propose the top 5 ideas with the reasoning. **ASK ME** which one to make.
2. Tell me exactly what to put in `inputs/notes.md` (questions to answer from my own real testing). **I DO THIS**: I do the real test, write the notes and record the screen demos listed in `demo_brief.md`.
3. After I say the notes and demos are ready, run the rest up to `package`. Review the script against my notes: flag any claim not backed by my notes. Show me the title options, description, chapters and thumbnail path.
4. I watch `final.mp4` and decide. Only if I say so, I run `ytpipe approve`. Then do the **dry-run** upload and show me `upload.json`.
5. Real upload only when I explicitly say "upload for real". Then set `dry_run = false`, upload as **private/scheduled**, and confirm the video appears in YouTube Studio. First OAuth sign-in opens a browser; I complete it.

### Phase 5b: batch mode (the normal way to run after video 1)
Use `ytpipe batch new <name> -n 3`, `ytpipe batch run <name>` (repeat as I finish notes/demos), `ytpipe batch status <name>`, then `ytpipe batch schedule <name> --days mon,wed,fri --hour 14` once I have approved runs. `ytpipe approve <run>` is **mine only**, per video, after I watch it. Never approve for me, never disable `require_notes`/`require_demo`. Uploads are private with a `publishAt` slot. **Known caveat:** an unaudited Google API project may lock API uploads to private; tell me, and either have me flip videos to public in YouTube Studio or help me apply for the API audit. This is not fully unattended: my weekly job is notes + demos + approve (about 2-3 hours for 3 videos).

### Phase 6: operating loop
1. Write a short `docs/RUNBOOK.md`: the per-video routine (about 30-45 minutes of my time), commands, and common failures.
2. After the first upload has some data, run `analytics` and show me what it learned.
3. Document the weekly batch routine in the runbook. Suggest the next 10 video ideas ranked by outlier evidence and by fit with my real experience, and a weekly schedule I can sustain.
4. Propose, but do not build without asking, improvements: A/B title testing, a Shorts cut-down stage, multi-language captions.

### Reporting rules
- After each phase, give a short status: what passed, what failed, what is untested, and what you need from me.
- If something fails, show the real error and your fix. Do not claim success without running the check.
- Keep changes small and tested. Ask before adding dependencies, paid services or anything that spends money.

## PROMPT END
