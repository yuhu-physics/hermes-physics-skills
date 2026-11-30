---
name: time-aware-project-recall
description: Use when recalling work by relative dates ("yesterday", "last week"). Resolve the time window, then search project logs before session history.
version: 1.0.0-shared
author: Yu Hu (LBNL) — shared starter version
license: MIT
metadata:
  hermes:
    tags: [time, dates, session-search, project-memory, recall]
    related_skills: [project-session-log]
---

# Time-Aware Project Recall

## When to Use

Whenever the user asks what happened at a relative time, asks to continue prior
project work, or needs the latest project state reconstructed.

## Purpose

Make "what did we do yesterday?", "continue yesterday afternoon's work", and
"what happened last week?" work without asking for an exact date, unless the
request is genuinely ambiguous.

## Retrieval policy

1. **Resolve the time first**, in the configured Hermes timezone. Use the
   current date from the system prompt or `date`. "Yesterday" = previous local
   calendar day; "afternoon" ≈ 12:00–18:00 local unless stated.
2. **Identify the project** from the request: project names, profile names,
   repo paths, filenames, distinctive technical terms.
3. **Search project logs first** (see the `project-session-log` skill):
   - `<project_log>/<project>/README.md` for the latest state and next step;
   - `<project_log>/<project>/session_log_YYYY-MM-DD.md` for daily work.
4. Use file search (or a knowledge base, if configured) over that project
   folder. A semantic hit is not proof when the actual log can be read.
5. Use `session_search` only after scoping project and date. Include project
   keywords and concrete date terms, prefer newest-first for recent work, and
   check session timestamps before summarizing.
6. For "yesterday afternoon", search that date (± a small window), not the
   whole history.
7. State the resolved date/time window in the answer, then the evidence.
   Don't ask the user to restate the date just because the first search was
   mixed.
8. Ask one short clarification only if several projects or dates remain
   indistinguishable after the scoped search.

## Undated recall ("a while ago I sent you X")

If no date/project is given and `session_search` finds nothing:

1. Read-only scan of `~/.hermes/state.db` (and `~/.hermes/profiles/*/state.db`)
   with Python `sqlite3`, opened as `file:...?mode=ro`. Filter user messages by
   distinctive keywords or a regex for the artifact (e.g. arXiv IDs
   `\d{4}\.\d{4,5}`).
2. Report the earliest date each database covers, so a miss can be explained
   (older than retained history, or done on another machine).
3. If not found, say so and ask for details. Never guess the value.

## Boundaries

- A memory hit does not prove what happened; verify against the log,
  transcript, or real output.
- Don't search all profiles when the user names one bot/project.
- File modification times alone are not evidence of when work happened.

## Compact response pattern

```text
Time window: <resolved local date/time>
Project: <scope>
Found: <most relevant sessions/files>
Result: <concise verified summary>
Uncertainty: <only if something remains unresolved>
```
