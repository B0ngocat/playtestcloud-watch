#!/usr/bin/env python3
"""Check Nathan's Gmail for new PlaytestCloud invites.

Runs in GitHub Actions every 15 minutes. Uses a Gmail API OAuth refresh
token stored as repo secrets (GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET,
GMAIL_REFRESH_TOKEN), read-only scope.

Updates state.json (last seen message id) and flag.json (public flag the
Muse hook polls). flag.json contains NO survey link and NO auth token --
only the Gmail message id, subject and date, so the hook can wake Muse
and Muse reads the real email itself.

Write policy (keeps the repo quiet and the scheduled workflow alive):
- new invite -> write state + flag, commit.
- no new invite -> only write flag if its updated_at is from a previous
  day (one heartbeat commit per day), so GitHub doesn't disable the
  scheduled workflow after 60 days of no repo activity.
- credentials missing -> same daily-heartbeat rule, status
  "waiting_for_credentials".
"""

import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(HERE, "state.json")
FLAG_PATH = os.path.join(HERE, "flag.json")

QUERY = "from:playtestcloud.com"


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def today_utc():
    return datetime.now(timezone.utc).date().isoformat()


def heartbeat_due(flag):
    """True if flag.json's updated_at is from a previous day (or missing)."""
    updated = (flag.get("updated_at") or "")[:10]
    return updated != today_utc()


def main():
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    client_id = os.environ.get("GMAIL_CLIENT_ID")
    client_secret = os.environ.get("GMAIL_CLIENT_SECRET")
    refresh_token = os.environ.get("GMAIL_REFRESH_TOKEN")

    if not (client_id and client_secret and refresh_token):
        print("Gmail credentials not configured yet (GMAIL_CLIENT_ID / "
              "GMAIL_CLIENT_SECRET / GMAIL_REFRESH_TOKEN). Skipping check.")
        flag = load_json(FLAG_PATH, {})
        if heartbeat_due(flag):
            flag["updated_at"] = now
            flag["watcher_status"] = "waiting_for_credentials"
            save_json(FLAG_PATH, flag)
        return 0

    # Import here so a missing-credentials run doesn't need the libs.
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/gmail.readonly"],
    )
    service = build("gmail", "v1", credentials=creds)

    result = service.users().messages().list(
        userId="me", q=QUERY, maxResults=5
    ).execute()
    messages = result.get("messages", [])
    if not messages:
        print("No PlaytestCloud messages found.")
        return 0

    newest = messages[0]
    newest_id = newest["id"]
    state = load_json(STATE_PATH, {})
    last_seen = state.get("last_seen_id")

    if newest_id == last_seen:
        print(f"No new invite. Newest still {newest_id}.")
        flag = load_json(FLAG_PATH, {})
        if heartbeat_due(flag):
            flag["new_invite"] = False
            flag["updated_at"] = now
            flag["watcher_status"] = "ok"
            save_json(FLAG_PATH, flag)
        return 0

    # New invite: fetch its subject + date for the flag (no body, no link).
    msg = service.users().messages().get(
        userId="me", id=newest_id, format="metadata",
        metadataHeaders=["Subject", "Date"],
    ).execute()
    headers = {h["name"]: h["value"]
               for h in msg.get("payload", {}).get("headers", [])}

    print(f"New PlaytestCloud invite: {newest_id} | {headers.get('Subject')}")
    state["last_seen_id"] = newest_id
    state["last_seen_date"] = headers.get("Date", "")
    save_json(STATE_PATH, state)

    flag = {
        "new_invite": True,
        "gmail_id": newest_id,
        "subject": headers.get("Subject", ""),
        "date": headers.get("Date", ""),
        "updated_at": now,
        "watcher_status": "ok",
    }
    save_json(FLAG_PATH, flag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
