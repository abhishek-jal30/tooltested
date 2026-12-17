from pathlib import Path

from ..config import ROOT

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
SECRETS = ROOT / "secrets"


def youtube_service():
    """OAuth installed-app flow. First call opens a browser; token is cached in secrets/token.json."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    token, client = SECRETS / "token.json", SECRETS / "client_secret.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.valid:
        return build("youtube", "v3", credentials=creds)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            # Apps in "Testing" status get refresh tokens that Google revokes after 7 days.
            print("Saved Google sign-in expired (normal every 7 days while the OAuth app is in Testing). "
                  "A browser window will open: sign in again with the channel's account.", flush=True)
            creds = None
    if not creds or not creds.valid:
        if not client.exists():
            raise SystemExit(f"Missing {client}. Create a Google OAuth 'Desktop app' client first (see README).")
        creds = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES).run_local_server(port=0)
    token.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)
