# playtestcloud-watch

Watches Nathan's personal Gmail for new PlaytestCloud invites and raises a
public flag so Muse can act on it within minutes, instead of waiting on the
8-hour cron.

## How it works

1. **GitHub Actions** (`.github/workflows/check-inbox.yml`) runs
   `check_inbox.py` every 15 minutes. It lists the newest messages matching
   `from:playtestcloud.com` via the Gmail API.
2. When a message newer than `state.json`'s `last_seen_id` appears, the
   workflow updates `state.json` and `flag.json` and commits them.
3. **A Muse hook** polls the public `flag.json` every 5 minutes. When its
   `gmail_id` changes, the hook wakes Muse, Muse reads the real email from
   Gmail and fills the qualification survey.

## What flag.json contains

Only the Gmail message id, subject, and date of the newest invite. It
contains **no survey link and no auth token** — Muse reads the actual email
itself after waking. The flag being public is what lets the credential-less
hook read it.

## Secrets (needed before this does anything)

The workflow does nothing until these repo secrets exist
(Settings > Secrets and variables > Actions):

| Secret | What it is |
| --- | --- |
| `GMAIL_CLIENT_ID` | Google Cloud OAuth client ID (Desktop app) |
| `GMAIL_CLIENT_SECRET` | Google Cloud OAuth client secret |
| `GMAIL_REFRESH_TOKEN` | OAuth refresh token for nathan.moronta@gmail.com, Gmail read-only scope |

Until the secrets are set, the workflow runs green and `flag.json` reports
`watcher_status: waiting_for_credentials`. The refresh token is the one
step that needs Nathan's Google sign-in; everything else is built.

## Notes

- The script only commits when there is a new invite or once a day as a
  heartbeat, so GitHub doesn't disable the scheduled workflow after 60
  days of no repo activity.
- The 8-hour `playtestcloud-watch` cron stays enabled as a backup until
  this flow is proven end to end, then it can be removed.
