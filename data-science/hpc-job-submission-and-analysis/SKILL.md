---
name: hpc-job-submission-and-analysis
description: Use when running simulation/analysis productions on Slurm clusters and analyzing the output. Reuse existing scripts, smoke-test, chain jobs, merge and validate ROOT output, honest statistics.
version: 1.0.0-shared
author: Yu Hu (LBNL) — shared starter version
license: MIT
metadata:
  hermes:
    tags: [slurm, hpc, production, analysis, root, uproot, statistics]
    related_skills: [hpc-cluster-access, project-session-log, physics-analysis-note-writing]
---

# HPC Job Submission and Analysis

General workflow for physics productions on Slurm clusters (LRC, NERSC) and the
analysis of their output. Cluster access itself (tunnels, MOTD, quoting) is in
`hpc-cluster-access`.

## Core principle: reuse, don't rewrite

Scientific projects carry years of tested code. Rewriting a "simpler" version
silently drops details (e.g. a category split, a cut, a normalization).

1. Read the existing scripts, README and project log first.
2. Understand inputs, outputs, versions, conventions and the exact observable
   before proposing a run.
3. Compare candidate baselines directly; file names and dates don't prove which
   version is current.
4. Modify minimally. Prefer configuring existing submit scripts through their
   environment variables/arguments over writing new wrappers.
5. Exploratory inventory = read-only: no runs, edits, submissions unless asked.
6. Show the plan (download → analyze → plot, or what will be submitted) and get
   approval before executing multi-step operations.

## Submitting a production

1. **Derive and print the exact condition list** before submitting (every
   parameter column, event counts, seeds, tags). Check units of every column
   (e.g. a column in thousands of events). Distinguish "N jobs" from
   "N settings × M variants"; ask if the interpretation changes the array size.
2. **Unique seeds, output dirs, log dirs, job names** per replica/variant.
3. Everything referenced by `sbatch` lives on a shared filesystem, not `/tmp`.
4. **Validate cheaply first:** `bash -n wrapper.sh`, `sbatch --test-only`, then a
   small smoke run on the real site (debug/interactive QoS) before production.
5. **Ask which account/QoS** if not already specified.
6. After submitting, record job IDs and the initial queue state in the project log.

### Chaining stages
```bash
sbatch sim_array.sh                                 # -> 789
sbatch --dependency=afterok:789 analysis.sh         # runs after ALL tasks succeed
```
- Independent workstreams get **separate** dependent jobs
  (`afterok:123` and `afterok:456`, not `afterok:123:456`).
- Don't launch stage 2 inside every stage-1 task unless intended.
- Keep stage outputs in separate directories until validated.
- Optional notification: `#SBATCH --mail-type=END,FAIL` + `--mail-user=<you>`.
See `references/slurm-job-dependencies.md`.

### Reruns and backups
- Never cancel running jobs without permission. Check completed outputs before
  resubmitting; resubmit only what is missing.
- For a rerun/new variant, copy the validated package (`cp -a`) to a new
  directory and edit the copy; keep the original untouched.
- After relocating/upgrading ROOT or compilers, rebuild compiled wrappers before
  submitting, and rerun one real validation task.

## Monitoring

- `sacct -X -j <id> --format=JobID,State,ExitCode,Elapsed` is the ground truth
  for arrays; `squeue` can be stale.
- Read per-task logs, not only the main `.out`.
- Estimate remaining time from measured rate (events/s from finished tasks),
  then check again at ~70% of the estimate instead of fixed sleeps.
- Report only progress the job actually prints. If the wrapper has no live
  counter, say so.
- A job finishing in seconds with no output usually means the macro/script failed
  in the batch environment: read `.err`, rerun the command interactively.

## Handling output files

- **Never delete outputs or data without asking.** No `rm -rf` on staging or
  cleanup without explicit approval; use new uniquely named directories instead.
  Raw experimental data folders are never touched.
- Inspect before transfer: tree names, entry counts, branch schema, units, file
  sizes. Download one bounded file and validate a small chunk before processing
  everything.
- Analysis that needs the cluster's data or libraries runs on the cluster; bring
  back only compact results (CSV, histograms, plots).

### Merging ROOT files
- Keep per-job files unchanged; write merged products to a new directory with a
  manifest and an input list.
- Use `hadd` in **balanced chunks** (by entries, size as secondary check) rather
  than one giant file — very large outputs fail with
  `TBufferFile: bytecount too large` / `std::bad_alloc`.
- Merge a new sample separately into its own balanced chunks instead of
  appending it to old chunks.
- Validate: each merged tree's entries = sum of its inputs; files readable;
  file counts match. Only then switch the analysis to the new list.
- TTree entries ≠ generated events: count events from production metadata,
  report the two separately.

### Reading ROOT with uproot
```python
import uproot
f = uproot.open("file.root")
print(f.keys())                         # tree may have cycles: tree;95, tree;94
t = f["events"]
print(t.keys())                         # use FULL branch paths for nested classes
x = t["event/obj/obj.field"].array(library="np")
chain = uproot.concatenate(["a.root:events", "b.root:events"], ["x", "y"])
```

## Statistics that are easy to get wrong

- **Combine replicas by summing counts**, not averaging ratios:
  `p = sum(hits) / sum(events)`.
- If several replicas/files exist, use **all** of them, and state the total
  statistics.
- **Background subtraction:** with `s = N_src_events / N_bkg_events`,
  `net = src − s·bkg`, `σ = sqrt(src + s²·bkg)` — not `sqrt(net)` (which
  underestimates errors where background matters).
- Use ROOT histograms/profiles (or equivalent) for statistical quantities; always
  show error bars and say whether they are stat-only.
- Sanity-check normalizations against an independent summary before finalizing.
- When distribution shapes are compared, state the normalization used in the
  axis label.

## Results hygiene

- Remove or clearly mark plots/results found to be wrong, so they don't confuse
  later work.
- Update canonical outputs in place instead of creating `_v2` copies, and note
  the overwrite in the session log.
- Write a project log entry after every meaningful step (see `project-session-log`).

## Venv on a cluster (no conda)
```bash
python3 -m venv ~/.venvs/ana && source ~/.venvs/ana/bin/activate
pip install --upgrade pip numpy uproot awkward scipy matplotlib
```
Memory-heavy extraction of multi-GB ROOT files → run as a Slurm job
(`--mem=32G`), writing to a shared filesystem.
