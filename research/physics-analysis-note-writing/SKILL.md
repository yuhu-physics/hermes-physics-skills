---
name: physics-analysis-note-writing
description: Use when writing a LaTeX analysis note or QA report for a data or simulation study. Modular sections, script-generated numbers, decision boxes, build checks.
version: 1.1.0-shared
author: Yu Hu (LBNL) — shared starter version
license: MIT
metadata:
  hermes:
    tags: [latex, analysis-note, QA-report, physics, provenance]
    related_skills: [project-session-log]
---

# Physics analysis note (LaTeX)

## When to Use
The user asks for a "tex report", "analysis note", or QA document describing a
data/simulation study (e.g. dataset QA before an analysis, a detector simulation
study). It is a technical report, not a paper: written so the user knows exactly
what was done, as if they did it themselves, so hidden mistakes can surface.

## Always-on rules
- Location: the user's LOCAL analysis area (they name it), e.g.
  `<analysis>/<study>_QA/{analysis_note/{main.tex,sections/,figures/,tables/,build/},scripts/,data/,logs/,README.md}`.
  Heavy production stays on the cluster; only merged/reduced files are copied to `data/`.
- One note per analysis object: a different particle pair or study gets its OWN
  sibling folder with its own analysis_note/, scripts/, data/, logs/, README.md —
  not a section in another note. Shared infrastructure (transfers, run QA,
  production bookkeeping) is summarised in a few lines and cited to the companion
  note; everything specific (selection, calibration, how every quantity is
  calculated: formulas, constants, binning, normalisation, errors) is written out.
- The compiled PDF must also exist OUTSIDE build/: `build.sh` ends with
  `cp -p build/main.pdf <folder_name>_note.pdf` and prints that path.
- `main.tex` = preamble, macros, `\input` lines only. One file per section,
  `sections/NN_name.tex`; later inserts get letter suffixes (`07b_...`) so nothing renumbers.
- Section order: overview (findings + one-line summary of every choice) ->
  dataset/software/computing -> method/definitions -> results sections ->
  proposed cuts -> audit -> open issues -> glossary.
- Coloured boxes defined as macros: `\choice{}` (blue: decision + reason),
  `\caveat{}` (red: caveat/open), `\decision{}` (orange: needs the user). One box
  per decision, placed where it is used; the abstract explains the colours.
- Audit section split into "checks that passed" (script + sample size each) and
  "not verified (assumptions)". Open issues ordered by importance; items the user
  must decide tagged [decision].
- Describe the current, correct procedure. Do not present already-fixed bugs as
  findings; failed/superseded attempts go in the session log, not the note body
  (at most one provenance sentence).
- Numbers in text/tables come from script output (`logs/*.txt`), never retyped
  from a plot. Generate LaTeX tables and number sentences with scripts (`tables/*.tex`).
- Figures: one canonical `figures/` dir, overwritten in place (no v2 copies);
  PNG ~170 dpi + PDF. No figure titles; captions are self-contained (what each
  panel/colour/line is, selection, binning, one-sentence takeaway with its number).
  Large fonts, legends inside panels, error bars always (state stat-only vs syst).
  Provenance (sample, script path, counts) in the caption or section intro.
- Software table from verified sources (build info files, version banners), not
  script names; say "not verified" when unknown.
- State limitations in the abstract (e.g. "test sample", trigger mix, excluded runs).

## Build and verify
1. `build.sh`: write `build_date.tex`, run
   `pdflatex -interaction=nonstopmode -output-directory=build main.tex` three
   times, then grep `build/main.log` for undefined references/missing files,
   count overfull boxes, check every referenced `figures/...` exists and list
   unused figures, print page count, copy the PDF to `<folder_name>_note.pdf`
   next to main.tex and print that absolute path. Tables copied from a companion
   note may carry `\ref{}` labels that don't exist in the new one — build.sh
   reports them as undefined references; edit the copy.
2. Macros `\fpath{}` (`\nolinkurl`) for paths and `\fcmd{}`
   (`\texttt{\detokenize{}}`) for commands so underscores don't break the build;
   use `xurl`, `\sloppy`, `\emergencystretch`.
3. Before editing a finished section keep a timestamped `.bak`; before a big
   rerun snapshot the whole note into `archive_<tag>_<date>/`.
4. Visual check before reporting: `pdftoppm -r 50 -png build/main.pdf`, tile
   pages into a contact sheet to spot empty pages/overflows; open every NEW
   figure and compare colours/legend with the caption.
5. When the production changes (new pass, new trigger mask, new output dirs),
   grep the method/dataset sections for old program names, paths and definitions
   and update them; `build.sh` doesn't catch stale prose.
6. Audit items must name the script/log that verified them; drop any claimed
   equality you did not actually compute.
7. Give the user the absolute path of the PDF copy (outside build/) and the list
   of decisions they need to make.

## Review rounds with collaborators
- Share versioned PDFs (`<folder>_note_vN_<date>.pdf`); never overwrite a version
  already sent; verify the upload (checksum).
- Put each review study where it belongs in the analysis order, not in a
  "Review round N" section at the end; the answers go in a separate Q&A document.
- Answer each round in `review/roundN/` (own main.tex + build.sh): quote every
  comment verbatim, then answer / what was done / result / status, with decision
  boxes. Copy the figures/tables it uses into `review/roundN/` so later in-place
  figure updates cannot silently change an answer already sent.
- Say plainly where you disagree, and correct earlier statements that were wrong.
