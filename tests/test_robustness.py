"""Retries and error messages for the real providers. Fully offline: every network call is faked."""
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import offline  # noqa: F401  (drops YOUTUBE_API_KEY)
from ytpipe.providers import llm as llm_mod
from ytpipe.providers import tts as tts_mod
from ytpipe.retry import retry
from ytpipe.stages import research

NO_SLEEP = mock.patch("time.sleep", lambda s: None)
FAKE_KEY = "AIzaFAKEFAKEFAKE"


def http_error(code, body):
    return urllib.error.HTTPError("https://example.invalid", code, "err", {}, io.BytesIO(json.dumps(body).encode()))


class Retry(unittest.TestCase):
    @NO_SLEEP
    def test_succeeds_after_failures(self):
        calls = iter([ValueError("a"), ValueError("b"), "ok"])

        def fn():
            x = next(calls)
            if isinstance(x, Exception):
                raise x
            return x
        self.assertEqual(retry(fn, attempts=3, retry_on=(ValueError,)), "ok")

    @NO_SLEEP
    def test_gives_up_and_skips_other_errors(self):
        n = []

        def boom():
            n.append(1)
            raise ValueError("x")
        with self.assertRaises(ValueError):
            retry(boom, attempts=3, retry_on=(ValueError,))
        self.assertEqual(len(n), 3)
        n.clear()
        with self.assertRaises(KeyError):
            retry(lambda: n.append(1) or {}["k"], attempts=3, retry_on=(ValueError,))
        self.assertEqual(len(n), 1)


class YouTubeErrors(unittest.TestCase):
    def test_quota_exceeded_is_clear_and_hides_key(self):
        body = {"error": {"code": 403, "message": "The request cannot be completed because you have exceeded your quota.",
                          "errors": [{"reason": "quotaExceeded"}]}}
        with mock.patch("urllib.request.urlopen", side_effect=http_error(403, body)):
            with self.assertRaises(SystemExit) as cm:
                research._get("search", {"q": "x", "key": FAKE_KEY})
        msg = str(cm.exception)
        self.assertIn("quotaExceeded", msg)
        self.assertIn("resets at midnight Pacific", msg)
        self.assertNotIn(FAKE_KEY, msg)

    def test_invalid_key_hint(self):
        body = {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.",
                          "errors": [{"reason": "badRequest"}]}}
        with mock.patch("urllib.request.urlopen", side_effect=http_error(400, body)):
            with self.assertRaises(SystemExit) as cm:
                research._get("search", {"key": FAKE_KEY})
        self.assertIn("YOUTUBE_API_KEY is wrong or was regenerated", str(cm.exception))

    @NO_SLEEP
    def test_server_error_is_retried(self):
        ok = mock.MagicMock()
        ok.__enter__.return_value = io.BytesIO(b'{"items": []}')
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(503, {"error": {"message": "backend"}}), ok]) as u:
            self.assertEqual(research._get("videos", {"key": FAKE_KEY}), {"items": []})
        self.assertEqual(u.call_count, 2)


def reply(text, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])


class ClaudeReplies(unittest.TestCase):
    def make(self, *replies):
        llm = object.__new__(llm_mod.AnthropicLLM)  # skip __init__: no key, no network
        llm.model = "test"
        llm.client = SimpleNamespace(messages=SimpleNamespace(create=mock.Mock(side_effect=list(replies))))
        return llm

    @NO_SLEEP
    def test_bad_json_retried_once(self):
        llm = self.make(reply("Sure! Here you go"), reply('```json\n[{"a": 1}]\n```'))
        self.assertEqual(llm.complete("s", "p"), [{"a": 1}])

    def test_cut_off_reply_explains_max_tokens(self):
        llm = self.make(reply('[{"a": 1', stop="max_tokens"))
        with self.assertRaises(RuntimeError) as cm:
            llm.complete("s", "p", max_tokens=100)
        self.assertIn("max_tokens=100", str(cm.exception))
        self.assertEqual(llm.client.messages.create.call_count, 1)  # no pointless retry


class EdgeTTSRetry(unittest.TestCase):
    @NO_SLEEP
    def test_retries_then_writes_audio(self):
        attempts = []

        class FakeCommunicate:
            def __init__(self, text, voice):
                pass

            async def save(self, path):
                attempts.append(1)
                if len(attempts) < 3:
                    raise ConnectionError("endpoint hiccup")
                Path(path).write_bytes(b"ID3fake")

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=FakeCommunicate)}):
            out = Path(tmp) / "a.mp3"
            tts_mod.EdgeTTS("v").synth("hello", out)
            self.assertTrue(out.exists())
        self.assertEqual(len(attempts), 3)

    @NO_SLEEP
    def test_gives_clear_error_when_down(self):
        class Down:
            def __init__(self, *a):
                pass

            async def save(self, path):
                raise ConnectionError("503")

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict("sys.modules", {"edge_tts": SimpleNamespace(Communicate=Down)}):
            with self.assertRaises(RuntimeError) as cm:
                tts_mod.EdgeTTS("v").synth("hello", Path(tmp) / "a.mp3")
        self.assertIn("edge-tts failed 3 times", str(cm.exception))


class RealUpload(unittest.TestCase):
    """Real-upload path with a fake YouTube client: a refused thumbnail must not lose the video id."""

    def setUp(self):
        from offline import offline_config
        from ytpipe.state import Run

        self.tmp = tempfile.TemporaryDirectory()
        self.run = Run.create(Path(self.tmp.name), "up")
        self.run.save("metadata.json", {"title": "t", "description_full": "d", "tags": []})
        self.run.p("final.mp4").write_bytes(b"x")
        self.run.p("thumbnail.png").write_bytes(b"x")
        self.run.p("approved.flag").write_text("approved")
        self.cfg = offline_config()
        self.cfg["upload"]["dry_run"] = False
        self.cfg["upload"]["channel_id"] = "UCright"
        self.yt = mock.MagicMock()
        self.yt.videos.return_value.insert.return_value.next_chunk.return_value = (None, {"id": "VID123"})
        self.yt.channels.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "UCright", "snippet": {"title": "Tool Tested"}}]}

    def tearDown(self):
        self.tmp.cleanup()

    def upload(self):
        from ytpipe.stages import upload
        with mock.patch("ytpipe.providers.google_auth.youtube_service", return_value=self.yt), \
                mock.patch("googleapiclient.http.MediaFileUpload"):
            upload.run(self.run, self.cfg)

    def test_refused_thumbnail_keeps_video_id(self):
        from googleapiclient.errors import HttpError
        resp = mock.Mock(status=403, reason="The authenticated user doesn't have permissions")
        self.yt.thumbnails.return_value.set.return_value.execute.side_effect = HttpError(resp, b"{}")
        self.upload()
        rec = self.run.load("upload.json")
        self.assertEqual(rec["video_id"], "VID123")
        self.assertFalse(rec["thumbnail_set"])
        self.assertIn("permissions", rec["thumbnail_error"])

    def test_wrong_channel_is_refused_before_upload(self):
        self.yt.channels.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "UCwrong", "snippet": {"title": "Abhishek Jaiswal"}}]}
        with self.assertRaises(SystemExit) as cm:
            self.upload()
        self.assertIn("Refusing to upload", str(cm.exception))
        self.assertIn("Abhishek Jaiswal", str(cm.exception))
        self.yt.videos.return_value.insert.assert_not_called()
        self.assertFalse(self.run.p("upload.json").exists())

    def test_missing_channel_id_is_refused(self):
        self.cfg["upload"]["channel_id"] = ""
        with self.assertRaises(SystemExit):
            self.upload()
        self.yt.videos.return_value.insert.assert_not_called()

    def test_second_run_does_not_upload_again(self):
        self.upload()
        self.assertTrue(self.run.load("upload.json")["thumbnail_set"])
        self.upload()
        self.assertEqual(self.yt.videos.return_value.insert.call_count, 1)


class GoogleSignInExpiry(unittest.TestCase):
    def test_revoked_refresh_token_falls_back_to_browser_sign_in(self):
        from google.auth.exceptions import RefreshError

        from ytpipe.providers import google_auth

        stale = mock.Mock(valid=False, expired=True, refresh_token="r")
        stale.refresh.side_effect = RefreshError("invalid_grant: Token has been expired or revoked.")
        fresh = mock.Mock(valid=True)
        fresh.to_json.return_value = '{"token": "new"}'
        with tempfile.TemporaryDirectory() as tmp:
            secrets = Path(tmp)
            (secrets / "token.json").write_text("{}")
            (secrets / "client_secret.json").write_text("{}")
            flow = mock.Mock()
            flow.run_local_server.return_value = fresh
            with mock.patch.object(google_auth, "SECRETS", secrets), \
                    mock.patch("google.oauth2.credentials.Credentials.from_authorized_user_file", return_value=stale), \
                    mock.patch("google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file", return_value=flow), \
                    mock.patch("googleapiclient.discovery.build", return_value="yt") as build:
                self.assertEqual(google_auth.youtube_service(), "yt")
            build.assert_called_once_with("youtube", "v3", credentials=fresh)
            self.assertEqual((secrets / "token.json").read_text(), '{"token": "new"}')


if __name__ == "__main__":
    unittest.main()
