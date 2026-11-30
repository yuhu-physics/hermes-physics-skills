---
name: project-session-log
description: Use at the start and end of any project work. Keep one README + append-only daily session logs per project so new chats recover context fast.
version: 1.0.0-shared
author: Yu Hu (LBNL) — shared starter version
license: MIT
metadata:
  hermes:
    tags: [project-memory, logging, session-log, readme, context-recovery]
    related_skills: [time-aware-project-recall]
---

# Project Session Log

Hermes forgets between chats. A small per-project log folder lets every new
session (or another agent, or you) pick up exactly where the last one stopped,
instead of rediscovering the codebase.

## Layout

Choose ONE root and state it in your Hermes memory, e.g.
"Project logs live in ~/project_log/<project>/" (or a synced folder such as
Dropbox, or `notes/` inside each repo).

```
<project_log>/<project>/
├── README.md                     # current state (kept up to date)
└── session_log_YYYY-MM-DD.md     # append-only, one file per day
```

## README.md (living document)

- Overview — one paragraph: what and why
- Current goals
- Latest status (dated)
- Key results with dates — especially bug fixes, and which earlier results they invalidate
- Canonical scripts and outputs (exact paths)
- Cluster/environment notes that matter for this project
- Open questions / Todo

Example:
```markdown
# Project: detector_sim_scan

## Overview
Simulation scan of sensor response vs energy; compare with source-test data.

## Key Results
- **Field-map ordering bug** (fixed 2026-06-10): depth order was reversed.
  Results produced before this date are invalid.

## Current Status (2026-06-17)
- Energy scan on cluster: complete
- Source simulation: running (job 12345)

## Canonical
- Analysis: analysis/summarize_scan.py -> output/scan_summary.csv
- Plot: plots/fig1_energy_panel.png (overwritten in place)

## Todo
- [ ] Source analysis
- [ ] Compare with measurements
```

## session_log_YYYY-MM-DD.md (append-only)

- **Never delete or rewrite** earlier entries; only append.
- Pick one date convention and keep it (local date, or UTC — be consistent).
- Each entry:
  - timestamp and machine (`hostname`)
  - goal of the session
  - actions taken (job IDs, commands that matter)
  - outputs produced/updated, with paths (say when a canonical file was overwritten)
  - key numbers and what was learned
  - what remains / next step

```markdown
## 2026-06-17 14:20 (my-laptop)
Goal: submit source simulation.
- Submitted array 12345 (24 tasks) with list conditions/source_v2.list
- Updated README status
Next: run analysis when 12345 finishes; check per-task logs.
```

## Rules for the agent

1. **Session start:** identify which project the work belongs to, then read its
   README and the most recent session log(s) before changing anything.
2. **Right project only.** If it's unclear which project a task belongs to,
   ASK before writing — logs in the wrong project mislead future sessions.
   (Classify by the scientific question, not by the tool used.)
3. **Bootstrap** `README.md` automatically the first time meaningful work is
   done on a project that has no log yet.
4. **Log proactively** after meaningful work (job submissions, analysis
   results, new/changed scripts, plots, data fixes) — don't wait to be asked.
5. Update the README whenever status, canonical files, or open problems change.
6. Record only what actually happened and verified results; mark anything
   unverified as such.
7. Describe failed or superseded attempts in the session log, not as current
   status in the README.

## Tip
Add one line to your Hermes memory (or the profile's SOUL.md) so the agent
always follows this:
"For every project: read and maintain <project_log>/<project>/README.md and
append-only session_log_YYYY-MM-DD.md."
