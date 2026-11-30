#!/usr/bin/env python3
"""E-mail one newspaper digest via the Gmail API (send-only OAuth), or write an HTML preview.

Usage:
    python3 send_email.py digests/<run_id>.md --to you@example.org [--test]
    python3 send_email.py digests/<run_id>.md --dry-run            # subject + authors only
    python3 send_email.py digests/<run_id>.md --preview out.html   # render the HTML, no sending

Credentials: an OAuth token with ONLY the gmail.send scope, created by gmail_oauth.py.
Default location ~/.config/research-newspaper/gmail-token.json (override with
NEWSPAPER_GMAIL_TOKEN). Keep it on the machine that runs the job; never commit or share it.
Recipient: --to, or NEWSPAPER_TO.
Header subtitle: NEWSPAPER_SUBTITLE (default "Daily research literature digest").

Prints one JSON line. Exit code 0 only on success, so the scheduled job can mark
papers sent only after a successful send.
"""
import argparse
import base64
import html
import json
import os
import re
import sqlite3
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from email.message import EmailMessage
from pathlib import Path

TOKEN = Path(os.environ.get('NEWSPAPER_GMAIL_TOKEN',
                            str(Path.home() / '.config' / 'research-newspaper' / 'gmail-token.json')))
HISTORY = Path(__file__).resolve().parent / 'history.sqlite3'
SCOPES = ['https://www.googleapis.com/auth/gmail.send']
ACCENT = '#2457a6'
SUBTITLE = os.environ.get('NEWSPAPER_SUBTITLE', 'Daily research literature digest')


def plain(s: str) -> str:
    """Unicode math-bold -> ASCII (e.g. 𝗥𝗲𝘀𝗲𝗮𝗿𝗰𝗵 -> Research)."""
    return unicodedata.normalize('NFKC', s)


def parse(text: str):
    lines = text.splitlines()
    opening = plain(lines[0]).strip()
    sections, current, paper = [], None, None

    def finish():
        nonlocal paper
        if paper is not None:
            if current is None:
                sections.append({'heading': '', 'focus': '', 'papers': []})
            (current or sections[-1])['papers'].append(paper)
        paper = None

    for raw in lines[1:]:
        line = plain(raw).strip()
        if not line:
            continue
        if re.match(r'^[\U0001F534-\U0001F7EB\u2B50]', line):          # 🔵🟣🟢🟠 section heads
            finish()
            current = {'heading': line, 'focus': '', 'papers': []}
            sections.append(current)
        elif re.match(r'^\d+\.\s', line):                                # paper title
            finish()
            paper = {'title': re.sub(r'^\d+\.\s*', '', line), 'link': '', 'meta': '',
                     'summary': '', 'recommended': '', '_part': None}
        elif paper is not None:
            if line.startswith('Link:'):
                paper['link'] = line[5:].strip()
            elif re.match(r'^20\d\d-\d\d-\d\d', line) and not paper['meta']:
                paper['meta'] = line
            elif line == '[Summary]':
                paper['_part'] = 'summary'
            elif line == '[Recommended]':
                paper['_part'] = 'recommended'
            elif paper['_part']:
                k = paper['_part']
                paper[k] += (' ' if paper[k] else '') + line
        elif current is not None:
            current['focus'] += (' ' if current['focus'] else '') + line
        else:
            sections.append({'heading': '', 'focus': line, 'papers': []})
            current = sections[-1]
    finish()
    return opening, sections


def fixed_title(opening: str, digest_name: str, n: int) -> str:
    """Always 'Research Newspaper · YYYY-MM-DD · N papers · <focus>' so mail filters on the
    subject keep working, whatever title the agent wrote on the first line."""
    m = re.match(r'(\d{4})(\d{2})(\d{2})T', digest_name)
    date = f'{m[1]}-{m[2]}-{m[3]}' if m else ''
    parts = [p.strip() for p in opening.split('·')]
    focus = parts[-1] if len(parts) >= 2 and not re.search(r'\bpapers?\b|\d{4}', parts[-1]) else ''
    return ' · '.join(x for x in ['Research Newspaper', date, f'{n} papers', focus] if x)


def short_authors(names: list) -> str:
    """'A, B, C' for up to 4 authors; 'A, B, C, et al. (N authors)' beyond that.
    A collaboration name, if present, is always shown."""
    names = [n.strip() for n in names if n.strip()]
    if not names:
        return ''
    collab = [n for n in names if re.search(r'collaboration', n, re.I)]
    if len(names) <= 4:
        return ', '.join(names)
    head = ', '.join(names[:3]) + f', et al. ({len(names)} authors)'
    return f'{collab[0]}: {head}' if collab and collab[0] not in names[:3] else head


def lookup_authors(arxiv_ids: list) -> dict:
    """arXiv id -> author string. History DB first (filled by newspaper.py collect),
    then one arXiv API call for any misses. Never raises: a missing author line must
    not block the newspaper."""
    out = {}
    try:
        con = sqlite3.connect(f'file:{HISTORY}?mode=ro', uri=True)
        for aid in arxiv_ids:
            base = re.sub(r'v\d+$', '', aid)
            row = con.execute('select authors from papers where arxiv_id=?', (aid,)).fetchone() or \
                con.execute('select authors from papers where base_id=? or arxiv_id like ? '
                            'order by version desc limit 1', (base, base + '%')).fetchone()
            if row and row[0]:
                out[aid] = short_authors(row[0].split(','))
        con.close()
    except Exception:  # noqa: BLE001
        pass
    missing = [a for a in arxiv_ids if a not in out]
    if missing:
        try:
            url = 'https://export.arxiv.org/api/query?max_results=50&id_list=' + ','.join(
                re.sub(r'v\d+$', '', a) for a in missing)
            with urllib.request.urlopen(url, timeout=20) as r:
                root = ET.fromstring(r.read())
            ns = {'a': 'http://www.w3.org/2005/Atom'}
            for e in root.findall('a:entry', ns):
                eid = re.sub(r'v\d+$', '', e.findtext('a:id', '', ns).rsplit('/abs/', 1)[-1])
                names = [x.findtext('a:name', '', ns) for x in e.findall('a:author', ns)]
                for a in missing:
                    if re.sub(r'v\d+$', '', a) == eid and names:
                        out[a] = short_authors(names)
        except Exception:  # noqa: BLE001
            pass
    return out


def arxiv_id(link: str) -> str:
    return link.rsplit('/abs/', 1)[-1].strip() if '/abs/' in link else ''


def add_authors_to_text(text: str, authors: dict) -> str:
    """Plain-text copy: insert 'Authors: ...' after each Link line."""
    out = []
    for line in text.splitlines():
        out.append(line)
        if line.startswith('Link:'):
            a = authors.get(arxiv_id(line[5:].strip()))
            if a:
                out.append(f'Authors: {a}')
    return '\n'.join(out)


def build_html(opening, sections, test):
    b = ['<!doctype html><html><head><meta charset="utf-8"></head>'
         '<body style="margin:0;background:#f4f7fb;color:#1f2937;'
         'font-family:Arial,Helvetica,sans-serif;line-height:1.5">',
         '<div style="max-width:760px;margin:0 auto;padding:28px 16px">',
         '<div style="background:linear-gradient(135deg,#173b70,#2b6cb0);color:white;'
         'border-radius:14px;padding:24px 26px;margin-bottom:18px">',
         f'<div style="font-size:22px;font-weight:700">{html.escape(opening)}</div>',
         f'<div style="font-size:13px;opacity:.9;margin-top:8px">{html.escape(SUBTITLE)}</div></div>']
    for sec in sections:
        if sec['heading']:
            b.append(f'<h2 style="font-size:19px;color:{ACCENT};margin:22px 0 4px">{html.escape(sec["heading"])}</h2>')
        if sec['focus']:
            b.append(f'<div style="font-size:13px;color:#5b677a;margin-bottom:10px">{html.escape(sec["focus"])}</div>')
        for p in sec['papers']:
            link = p['link']
            aid = link.rsplit('/abs/', 1)[-1] if '/abs/' in link else link
            b.append('<div style="background:white;border:1px solid #dbe3ef;border-radius:11px;'
                     'padding:16px 18px;margin:10px 0 14px">')
            b.append(f'<div style="font-size:16px;font-weight:700;color:#173b70">{html.escape(p["title"])}</div>')
            if p.get('authors'):
                b.append(f'<div style="font-size:13px;color:#374151;margin-top:3px">{html.escape(p["authors"])}</div>')
            b.append(f'<div style="margin:7px 0;font-size:13px"><a href="{html.escape(link, quote=True)}" '
                     f'style="color:{ACCENT};font-weight:600">arXiv: {html.escape(aid)}</a> '
                     f'<span style="color:#64748b">· {html.escape(p["meta"])}</span></div>')
            if p['summary']:
                b.append(f'<div style="font-size:13px;margin-top:9px"><strong>Summary</strong><br>{html.escape(p["summary"])}</div>')
            if p['recommended']:
                b.append('<div style="font-size:13px;margin-top:9px;background:#eef5ff;border-left:3px solid #5b8bd9;'
                         f'padding:8px 10px"><strong>Recommended</strong><br>{html.escape(p["recommended"])}</div>')
            b.append('</div>')
    if test:
        b.append('<div style="font-size:11px;color:#718096;margin-top:22px">Test copy of the Research Newspaper email delivery.</div>')
    b.append('</div></body></html>')
    return ''.join(b)


def send(msg: EmailMessage) -> dict:
    # Imported here so --dry-run / --preview work without the Google libraries.
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not TOKEN.exists():
        raise SystemExit(f'Missing OAuth token {TOKEN}; run gmail_oauth.py first')
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json())
        TOKEN.chmod(0o600)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    return build('gmail', 'v1', credentials=creds, cache_discovery=False).users().messages().send(
        userId='me', body={'raw': raw}).execute()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('digest')
    ap.add_argument('--to', default=os.environ.get('NEWSPAPER_TO', ''))
    ap.add_argument('--test', action='store_true')
    ap.add_argument('--dry-run', action='store_true', help='print subject/authors, do not send')
    ap.add_argument('--preview', metavar='HTML', help='write the HTML e-mail to this file, do not send')
    a = ap.parse_args()

    text = Path(a.digest).read_text(encoding='utf-8').strip()
    opening, sections = parse(text)
    n = sum(len(s['papers']) for s in sections)
    opening = fixed_title(opening, Path(a.digest).name, n)
    papers = [p for s in sections for p in s['papers']]
    authors = {} if a.preview and os.environ.get('NEWSPAPER_OFFLINE') else \
        lookup_authors([arxiv_id(p['link']) for p in papers if arxiv_id(p['link'])])
    for p in papers:
        p['authors'] = authors.get(arxiv_id(p['link']), '')
    if a.dry_run:
        print(json.dumps({'subject': opening, 'papers': n,
                          'authors_found': sum(1 for p in papers if p['authors']),
                          'sample': [(p['title'][:50], p['authors']) for p in papers]},
                         ensure_ascii=False, indent=1))
        return
    if a.preview:
        Path(a.preview).write_text(build_html(opening, sections, a.test), encoding='utf-8')
        print(json.dumps({'status': 'preview', 'file': a.preview, 'subject': opening, 'papers_parsed': n}))
        return
    if not a.to:
        raise SystemExit('No recipient: pass --to or set NEWSPAPER_TO')

    msg = EmailMessage()
    msg['To'] = a.to
    msg['Subject'] = ('[TEST] ' if a.test else '') + opening.replace(' · ', ' — ', 1)
    msg.set_content(add_authors_to_text(plain(text), authors))
    msg.add_alternative(build_html(opening, sections, a.test), subtype='html')
    res = send(msg)
    if not res.get('id'):
        print(json.dumps({'status': 'failed', 'response': res}))
        sys.exit(1)
    print(json.dumps({'status': 'sent', 'message_id': res['id'], 'to': a.to,
                      'subject': msg['Subject'], 'papers_parsed': n}))


if __name__ == '__main__':
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        print(json.dumps({'status': 'failed', 'error': f'{type(e).__name__}: {e}'}))
        sys.exit(1)
