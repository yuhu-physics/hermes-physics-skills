# Research Newspaper: a daily arXiv digest by e-mail, written by Hermes

Each morning a Hermes scheduled job collects recent arXiv papers for your topics,
picks the 10–15 that are genuinely relevant, writes a short summary and a
"why this one" line for each, and e-mails a formatted digest to you. Papers are
never sent twice. A run that fails before delivery loses nothing; its
candidates stay eligible for the next run.

Split of work:
- `newspaper.py`: deterministic part. It queries arXiv, keeps the history (`history.sqlite3`),
  cycles a "learning area" topic, and marks papers as sent. No AI involved.
- The Hermes agent (cron job): ranking, selection, summaries, writing the digest file.
- `send_email.py`: turns the digest file into an HTML e-mail (plus plain-text copy) and
  sends it with the Gmail API. It exits non-zero on failure, so nothing is marked sent unless
  the mail really left.

To see the format without setting anything up, open `example/email_preview.html`
(rendered from `example/digests/20260115T150000Z.md`).

## Files

```
newspaper.py                 collector + history (init / collect / mark-sent / status)
send_email.py                digest -> HTML e-mail (Gmail API) ; --preview / --dry-run
gmail_oauth.py               one-time Gmail authorization (send-only scope)
topics.example.yaml          copy to topics.yaml and fill in your topics
cron_prompt.template.txt     the prompt for the Hermes scheduled job
example/digests/...md        sample digest in the exact layout send_email.py parses
example/email_preview.html   what that sample looks like as an e-mail
```

## Setup (a Hermes agent can do steps 1, 2, 4, 5; step 3 needs you in a browser)

1. Pick a folder you own, e.g. `~/research-newspaper/`, copy these files there, and install the dependencies
   into a venv:
   ```bash
   python3 -m venv ~/.venvs/newspaper && . ~/.venvs/newspaper/bin/activate
   pip install pyyaml google-auth google-auth-oauthlib google-api-python-client
   ```
   (Use this venv's python in the cron prompt, or install into the Python that Hermes uses.)
2. `cp topics.example.yaml topics.yaml` and fill in your core topics, learning topics, and
   arXiv categories. Then run `python3 newspaper.py init` and `python3 newspaper.py collect --json`
   once to check the queries return sensible papers. Set `NEWSPAPER_CONTACT=<your email>`,
   because arXiv asks API clients to identify themselves.
3. Gmail sending (once):
   - In Google Cloud Console: create a project, enable the Gmail API, configure the OAuth
     consent screen (External/Testing, add yourself as a test user), and create an OAuth client
     of type Desktop app. Download its JSON to
     `~/.config/research-newspaper/gmail-client-secret.json`.
   - `python3 gmail_oauth.py`, open the printed URL, and allow sending. The browser then fails
     on `http://localhost:1/...`; that is expected. Copy that full URL, then run
     `python3 gmail_oauth.py '<that URL>'`.
   - The token is saved to `~/.config/research-newspaper/gmail-token.json` (mode 600). It can
     only send mail, not read it. It stays on that one machine.
4. Test:
   ```bash
   python3 send_email.py example/digests/20260115T150000Z.md --preview /tmp/preview.html
   python3 send_email.py example/digests/20260115T150000Z.md --to <you@example.org> --test
   ```
5. Schedule it: give Hermes the prompt in `cron_prompt.template.txt` (fill `<NEWSPAPER_DIR>` and
   `<RECIPIENT_EMAIL>`), e.g. "create a cron job that runs every day at 07:00 with this prompt".
   Use local delivery for the job's own report, since the newspaper itself goes out by e-mail.

## The digest format (what the agent writes)

Plain text, one file per run: `digests/<run_id>.md` (`run_id` like `20260115T150000Z`).
- No Markdown markers (`**`, `#`, backticks). Bold is done with Unicode bold letters, so the
  same text also reads well in a chat app.
- Line 1: `𝗥𝗲𝘀𝗲𝗮𝗿𝗰𝗵 𝗡𝗲𝘄𝘀𝗽𝗮𝗽𝗲𝗿 · <date> · <N> papers · <focus>`
- Section lines start with an emoji: 🔵 core, 🟣 frontier/learning, 🟢 detector/sensor,
  🟠 especially recommended. An optional one-line focus follows the heading.
- Each paper: `𝟭. <bold title>` / `Link: https://arxiv.org/abs/<id>` / `YYYY-MM-DD · topic` /
  `[Summary]` + text / `[Recommended]` + text, with one blank line between papers.

`send_email.py` relies on exactly these markers (emoji section heads, `N.` titles, `Link:`,
the date line, and the two bracket labels). If you change the layout, update `parse()`.
The e-mail subject is always `Research Newspaper — <date> · <N> papers · <focus>`, so a mail
filter on "Research Newspaper" keeps working. Author lists are filled in automatically from
the history database or arXiv.

## Safety notes

- Never put the OAuth client secret or token in a shared/synced folder, in git, or in a chat.
  If a token leaks, revoke it at https://myaccount.google.com/permissions.
- Delivery order matters: send first, `mark-sent` only after a successful send.
- Keep arXiv load polite: one bounded query per topic, a few seconds apart (already built in).
  Don't run `collect` in a tight loop.
- Other delivery channels work too: Hermes can send the digest file to a configured chat
  platform with `hermes send --to <target> --file digests/<run_id>.md`. The format was designed
  to read well there as well.
