#!/usr/bin/env python3
"""Deterministic arXiv collector and idempotent history manager for the research newspaper.

Commands:
  init                       create history.sqlite3 and rotation_state.json
  collect --json             fetch recent arXiv candidates for all topics, print JSON
  mark-sent IDS... --run-id  record exact arXiv IDs as delivered (after a successful send)
  record-usage --run-id ID   optional: record Hermes cron token usage for this run
  status                     counts of unsent/sent papers and runs

Settings (environment):
  NEWSPAPER_CONTACT       contact e-mail placed in the arXiv User-Agent (arXiv asks for one)
  NEWSPAPER_MCP_COST_USD  optional per-MCP-call cost for usage bookkeeping (default 0)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import yaml
except ImportError as exc:  # pragma: no cover
    raise SystemExit("PyYAML is required: pip install pyyaml") from exc

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "topics.yaml"
DB = ROOT / "history.sqlite3"
ROTATION = ROOT / "rotation_state.json"
ARXIV = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom"}
CONTACT = os.environ.get("NEWSPAPER_CONTACT", "unknown@example.org")
MCP_COST = float(os.environ.get("NEWSPAPER_MCP_COST_USD", "0") or 0)


def load_config() -> dict:
    if not CONFIG.exists():
        raise SystemExit(f"Missing {CONFIG}: copy topics.example.yaml to topics.yaml and edit it")
    with CONFIG.open() as f:
        return yaml.safe_load(f)


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS papers (
          arxiv_id TEXT PRIMARY KEY,
          base_id TEXT NOT NULL,
          version INTEGER,
          title TEXT NOT NULL,
          authors TEXT,
          abstract TEXT,
          published TEXT,
          updated TEXT,
          categories TEXT,
          topics TEXT NOT NULL,
          first_seen TEXT NOT NULL,
          last_seen TEXT NOT NULL,
          sent_at TEXT,
          sent_run TEXT
        );
        CREATE TABLE IF NOT EXISTS runs (
          run_id TEXT PRIMARY KEY,
          started_at TEXT NOT NULL,
          rotation_topic TEXT,
          status TEXT NOT NULL,
          candidate_count INTEGER DEFAULT 0,
          errors TEXT
        );
        CREATE TABLE IF NOT EXISTS usage_ledger (
          run_id TEXT PRIMARY KEY,
          recorded_at TEXT NOT NULL,
          cron_sessions INTEGER NOT NULL,
          input_tokens INTEGER NOT NULL,
          output_tokens INTEGER NOT NULL,
          total_tokens INTEGER NOT NULL,
          reasoning_tokens INTEGER NOT NULL,
          api_calls INTEGER NOT NULL,
          tool_calls INTEGER NOT NULL,
          mcp_calls INTEGER NOT NULL,
          mcp_cost_usd REAL NOT NULL,
          estimated_llm_cost_usd REAL,
          cost_status TEXT
        );
        """
    )
    return db


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def base_id(arxiv_id: str) -> str:
    return arxiv_id.split("v", 1)[0]


def query_arxiv(topic: dict, days: int, max_results: int) -> list[dict]:
    terms = topic.get("queries", [])
    cats = topic.get("categories", [])
    term_expr = " OR ".join(f'all:"{t}"' for t in terms)
    cat_expr = " OR ".join(f"cat:{c}" for c in cats)
    if term_expr and cat_expr:
        query = f"({term_expr}) AND ({cat_expr})"
    elif cat_expr:
        query = f"({cat_expr})"
    elif term_expr:
        query = f"({term_expr})"
    else:
        raise ValueError("topic must define queries or categories")
    params = {
        "search_query": query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    url = ARXIV + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": f"Research-Newspaper/0.1 (digest; contact {CONTACT})"})
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as response:
                root = ET.fromstring(response.read())
            break
        except (urllib.error.HTTPError, TimeoutError, urllib.error.URLError) as exc:
            last_error = exc
            if attempt == 3:
                raise
            # arXiv asks clients to keep requests several seconds apart; back off.
            retry_after = 0
            if isinstance(exc, urllib.error.HTTPError):
                try:
                    retry_after = int(exc.headers.get("Retry-After", "0"))
                except (TypeError, ValueError):
                    retry_after = 0
            time.sleep(max(retry_after, 10 * (attempt + 1)))
    else:  # pragma: no cover
        raise last_error or RuntimeError("arXiv request failed")
    results = []
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    for entry in root.findall("a:entry", NS):
        raw_id = (entry.findtext("a:id", default="", namespaces=NS) or "").strip()
        aid = raw_id.rsplit("/abs/", 1)[-1]
        published = (entry.findtext("a:published", default="", namespaces=NS) or "").strip()
        try:
            pub_dt = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
        except ValueError:
            pub_dt = cutoff
        if pub_dt < cutoff:
            continue
        authors = ", ".join(
            (a.findtext("a:name", default="", namespaces=NS) or "").strip()
            for a in entry.findall("a:author", NS)
        )
        cats_found = ",".join(c.attrib.get("term", "") for c in entry.findall("a:category", NS))
        results.append({
            "arxiv_id": aid,
            "base_id": base_id(aid),
            "version": int(aid.rsplit("v", 1)[1]) if "v" in aid and aid.rsplit("v", 1)[1].isdigit() else None,
            "title": " ".join((entry.findtext("a:title", default="", namespaces=NS) or "").split()),
            "authors": authors,
            "abstract": " ".join((entry.findtext("a:summary", default="", namespaces=NS) or "").split()),
            "published": published,
            "updated": (entry.findtext("a:updated", default="", namespaces=NS) or "").strip(),
            "categories": cats_found,
        })
    return results


def rotation_topic(cfg: dict) -> tuple[int, dict]:
    topics = cfg.get("rotating_topics", [])
    if not topics:
        raise RuntimeError("rotating_topics is empty")
    state = json.loads(ROTATION.read_text()) if ROTATION.exists() else {"index": 0}
    idx = int(state.get("index", 0)) % len(topics)
    return idx, topics[idx]


def collect() -> int:
    cfg = load_config()
    db = connect()
    run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    started = now()
    idx, rotating = rotation_topic(cfg)
    topics = list(cfg.get("core_topics", {}).items())
    topics.append((f"rotation_{idx}", rotating))
    discovery = cfg.get("discovery", {})
    if discovery.get("enabled", True):
        topics.append(("frontier_discovery", {
            "label": discovery.get("label", "Broad frontier discovery"),
            "categories": discovery.get("categories", []),
            "queries": [],
        }))
    all_rows: dict[str, dict] = {}
    errors = []
    for key, topic in topics:
        try:
            # One bounded request per topic keeps arXiv load reasonable.
            limit = int(discovery.get("max_recent_results", 25)) if key == "frontier_discovery" else 12
            rows = query_arxiv(topic, int(cfg["selection"]["recent_window_days"]), limit)
            for row in rows:
                row["topics"] = [topic.get("label", key)]
                if row["arxiv_id"] in all_rows:
                    all_rows[row["arxiv_id"]]["topics"].append(topic.get("label", key))
                else:
                    all_rows[row["arxiv_id"]] = row
            time.sleep(3)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{key}: {type(exc).__name__}: {exc}")
    inserted = []
    stamp = now()
    for row in all_rows.values():
        existing = db.execute("SELECT sent_at FROM papers WHERE arxiv_id=?", (row["arxiv_id"],)).fetchone()
        if existing and existing["sent_at"]:
            continue
        db.execute(
            """INSERT INTO papers
               (arxiv_id,base_id,version,title,authors,abstract,published,updated,categories,topics,first_seen,last_seen)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(arxiv_id) DO UPDATE SET
                 last_seen=excluded.last_seen,
                 topics=excluded.topics,
                 title=excluded.title,
                 abstract=excluded.abstract""",
            (row["arxiv_id"], row["base_id"], row["version"], row["title"], row["authors"], row["abstract"],
             row["published"], row["updated"], row["categories"], json.dumps(sorted(set(row["topics"]))), stamp, stamp),
        )
        inserted.append(row)
    db.execute(
        "INSERT INTO runs VALUES (?,?,?,?,?,?)",
        (run_id, started, rotating.get("label"), "collected", len(inserted), json.dumps(errors)),
    )
    db.commit()
    ROTATION.write_text(json.dumps({"index": (idx + 1) % len(cfg.get("rotating_topics", [])), "last_run": run_id}, indent=2) + "\n")
    print(json.dumps({
        "run_id": run_id,
        "rotation_topic": rotating.get("label"),
        "candidate_count": len(inserted),
        "errors": errors,
        "candidates": inserted,
        "instructions": "Rank/enrich these candidates (optionally with a paper-search MCP) and write the digest. "
                        "Mark exact delivered IDs with mark-sent only after successful delivery.",
    }, indent=2, ensure_ascii=False))
    return 0 if inserted or not errors else 2


def mark_sent(ids: list[str], run_id: str | None) -> int:
    db = connect()
    stamp = now()
    for aid in ids:
        db.execute("UPDATE papers SET sent_at=?, sent_run=? WHERE arxiv_id=?", (stamp, run_id, aid))
    db.commit()
    print(json.dumps({"marked_sent": ids, "timestamp": stamp}))
    return 0


def record_usage(run_id: str) -> int:
    """Optional bookkeeping: sum Hermes cron-session usage since run_id from Hermes' state.db (read-only)."""
    hermes_db = Path(os.environ.get("HERMES_STATE_DB", str(Path.home() / ".hermes" / "state.db")))
    try:
        start_ts = dt.datetime.strptime(run_id, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    except ValueError:
        raise SystemExit("run_id must look like YYYYMMDDTHHMMSSZ")
    hdb = sqlite3.connect(f"file:{hermes_db}?mode=ro", uri=True)
    hdb.row_factory = sqlite3.Row
    sessions = hdb.execute(
        "SELECT * FROM sessions WHERE source='cron' AND started_at >= ? ORDER BY started_at", (start_ts,)
    ).fetchall()
    ids = [r["id"] for r in sessions]
    ph = ",".join("?" for _ in ids) or "NULL"
    tool_calls = mcp_calls = 0
    if ids:
        tool_calls = int(hdb.execute(f"SELECT COUNT(*) FROM messages WHERE session_id IN ({ph}) AND role='tool'", ids).fetchone()[0] or 0)
        mcp_calls = int(hdb.execute(f"SELECT COUNT(*) FROM messages WHERE session_id IN ({ph}) AND role='tool' AND tool_name LIKE 'mcp_%'", ids).fetchone()[0] or 0)

    def total(field):
        return sum(int(r[field] or 0) for r in sessions if field in r.keys())

    est = [r["estimated_cost_usd"] for r in sessions if "estimated_cost_usd" in r.keys() and r["estimated_cost_usd"] is not None]
    usage = {
        "run_id": run_id,
        "recorded_at": now(),
        "cron_sessions": len(sessions),
        "input_tokens": total("input_tokens"),
        "output_tokens": total("output_tokens"),
        "total_tokens": total("input_tokens") + total("output_tokens") + total("reasoning_tokens"),
        "reasoning_tokens": total("reasoning_tokens"),
        "api_calls": total("api_call_count"),
        "tool_calls": tool_calls,
        "mcp_calls": mcp_calls,
        "mcp_cost_usd": round(mcp_calls * MCP_COST, 4),
        "estimated_llm_cost_usd": sum(float(v) for v in est) if est else None,
        "cost_status": json.dumps(sorted({str(r["cost_status"]) for r in sessions if "cost_status" in r.keys() and r["cost_status"]})),
    }
    db = connect()
    db.execute(
        """INSERT OR REPLACE INTO usage_ledger
        (run_id,recorded_at,cron_sessions,input_tokens,output_tokens,total_tokens,reasoning_tokens,api_calls,tool_calls,mcp_calls,mcp_cost_usd,estimated_llm_cost_usd,cost_status)
        VALUES (:run_id,:recorded_at,:cron_sessions,:input_tokens,:output_tokens,:total_tokens,:reasoning_tokens,:api_calls,:tool_calls,:mcp_calls,:mcp_cost_usd,:estimated_llm_cost_usd,:cost_status)""",
        usage,
    )
    db.commit()
    print(json.dumps(usage, indent=2))
    return 0


def status() -> int:
    db = connect()
    last = db.execute("SELECT run_id, status, candidate_count FROM runs ORDER BY started_at DESC LIMIT 1").fetchone()
    print(json.dumps({
        "unsent_candidates": db.execute("SELECT COUNT(*) FROM papers WHERE sent_at IS NULL").fetchone()[0],
        "sent_papers": db.execute("SELECT COUNT(*) FROM papers WHERE sent_at IS NOT NULL").fetchone()[0],
        "runs": db.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
        "last_run": dict(last) if last else None,
    }, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init")
    p_collect = sub.add_parser("collect")
    p_collect.add_argument("--json", action="store_true", help="Emit JSON output (default)")
    p_sent = sub.add_parser("mark-sent")
    p_sent.add_argument("ids", nargs="+")
    p_sent.add_argument("--run-id")
    p_usage = sub.add_parser("record-usage")
    p_usage.add_argument("--run-id", required=True)
    sub.add_parser("status")
    args = parser.parse_args()
    if args.command == "init":
        connect().close()
        if not ROTATION.exists():
            ROTATION.write_text('{"index": 0}\n')
        print(json.dumps({"database": str(DB), "rotation_state": str(ROTATION)}))
        return 0
    if args.command == "collect":
        return collect()
    if args.command == "mark-sent":
        return mark_sent(args.ids, args.run_id)
    if args.command == "record-usage":
        return record_usage(args.run_id)
    return status()


if __name__ == "__main__":
    sys.exit(main())
