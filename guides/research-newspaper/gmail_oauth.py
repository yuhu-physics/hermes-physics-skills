#!/usr/bin/env python3
"""One-time Gmail OAuth for send_email.py (scope: gmail.send only).

Prerequisite: a Google Cloud project with the Gmail API enabled and an OAuth client
of type "Desktop app"; download its JSON as
  ~/.config/research-newspaper/gmail-client-secret.json
(override the folder with NEWSPAPER_OAUTH_DIR).

Step 1:  python3 gmail_oauth.py
         -> prints a URL. Open it in a browser, sign in, allow "send email".
         The browser then fails to load http://localhost:1/?... — that is expected.
Step 2:  python3 gmail_oauth.py 'http://localhost:1/?state=...&code=...'
         (paste the full URL from the browser address bar)
         -> saves gmail-token.json (mode 600) next to the client secret.

Needs: pip install google-auth google-auth-oauthlib google-api-python-client
"""
import json
import os
import sys
from pathlib import Path

from google_auth_oauthlib.flow import Flow

BASE = Path(os.environ.get('NEWSPAPER_OAUTH_DIR', str(Path.home() / '.config' / 'research-newspaper')))
CLIENT = BASE / 'gmail-client-secret.json'
TOKEN = BASE / 'gmail-token.json'
PENDING = BASE / 'gmail-oauth-pending.json'
SCOPES = ['https://www.googleapis.com/auth/gmail.send']
REDIRECT = 'http://localhost:1'

BASE.mkdir(parents=True, exist_ok=True)
os.chmod(BASE, 0o700)
if not CLIENT.exists():
    raise SystemExit(f'Missing client secret: {CLIENT}')

if len(sys.argv) == 1:
    flow = Flow.from_client_secrets_file(str(CLIENT), scopes=SCOPES)
    flow.redirect_uri = REDIRECT
    url, state = flow.authorization_url(access_type='offline', prompt='consent', include_granted_scopes='true')
    verifier = flow.code_verifier
    if not verifier:
        raise SystemExit('Could not obtain PKCE verifier')
    PENDING.write_text(json.dumps({'state': state, 'code_verifier': verifier, 'redirect_uri': REDIRECT}, indent=2))
    PENDING.chmod(0o600)
    print(url)
elif len(sys.argv) == 2:
    pending = json.loads(PENDING.read_text())
    flow = Flow.from_client_secrets_file(str(CLIENT), scopes=SCOPES, state=pending['state'])
    flow.redirect_uri = pending['redirect_uri']
    flow.fetch_token(authorization_response=sys.argv[1], code_verifier=pending['code_verifier'])
    TOKEN.write_text(flow.credentials.to_json())
    TOKEN.chmod(0o600)
    PENDING.unlink(missing_ok=True)
    print(f'Authenticated; token saved to {TOKEN}')
else:
    raise SystemExit('Usage: gmail_oauth.py [REDIRECTED_URL]')
