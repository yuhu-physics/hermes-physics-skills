---
name: gpu-accelerating-physics-models
description: Use when speeding up a simulation. Measure, then choose.
---
# Accelerating a physics simulation chain (GPU port, CPU fixes, or neither)

A model-agnostic method for making an existing scientific simulation chain (initial state -> hydro /
transport / Monte Carlo -> afterburner -> analysis) much faster without losing trust in its results.
It covers how to decide WHAT to accelerate, HOW (I/O fixes, output-identical CPU optimisation, faithful
GPU port, parallelism across events, or a new algorithm), how to validate each step, how to run
production, and how to hand the result back to the model authors.

Example of what it gives: a 2+1D viscous hydro on a ~260 x 260 grid went from ~70 s to ~0.25 s per event
on one A100 (~280x), with results below the CPU compiler-to-compiler difference. The CPU hadronic
afterburner that then dominated was profiled instead of ported: ~86% of its time was one search loop.

## 0. Principles
- Measure before deciding; every number in a decision or report has a provenance (job/sample/command).
- Decide up front whether you keep the SAME MODEL or accept a DIFFERENT MODEL (section 2). This sets
  the acceptance test for everything that follows.
- Never edit the original: keep a read-only reference tree and the original binaries as the baseline.
- Small steps, each with a gate: plan -> small change -> test against the baseline -> independent review.
- Report honestly: what was measured, what is an estimate, what was not tested.

## 1. Measure the whole chain first
- Run one representative event of the WHOLE chain and write a per-stage table: wall time, CPU core-s,
  I/O bytes, memory, fixed cost per event vs cost per sample, and how many times each stage runs.
- Part of the end-to-end gain usually comes from non-compute fixes: text formats between stages,
  GB-size intermediate files, tables regenerated every event, work on network filesystems, unused
  outputs still computed. Fix these first; they are cheap and safe.
- Profile every stage that matters, down to routines (perf, gprof, or a small sampling profiler when
  perf is not allowed). Group the time by purpose (search, physics kernels, I/O, setup). The intuition
  "this stage is slow, so port it" is often wrong: the cost may sit in one search loop that a cheap
  algorithmic change removes.
- Amdahl: chain speed-up = 1 / (fraction left unaccelerated). Estimate it before any port.

## 2. Same model or a different model?
- SAME MODEL: the fast version must reproduce the original's decisions exactly. Acceptance is
  byte-identical output (CPU changes) or differences below the original's own compiler-to-compiler
  floor (GPU arithmetic). No physics re-validation needed; the original authors can use it directly.
- DIFFERENT MODEL: anything that changes the algorithm's choices (reordering interactions, a new
  collision criterion, time stepping instead of event ordering, a different code or an ML surrogate).
  In an event-ordered cascade the ordering rule itself is part of the model. Needs physics validation on
  the observables that matter, with error bars, and must be presented as "<model>-like", not <model>.
- Prefer SAME MODEL when results must match an established model or published numbers.

## 3. Choose a route per stage
| Stage type | Route |
|---|---|
| I/O, setup, regenerated tables | fix the plumbing (memory/binary handoff, load once, node-local tmp) |
| Grid/stencil PDE, per-cell or per-particle independent work, big integrals | faithful GPU port (sec. 5) |
| Branchy, time-ordered, dynamic-list code (cascades, event-driven MC) | output-identical CPU optimisation (sec. 4); parallelise across independent events; add CPU nodes |
| Anything where the above is not enough | algorithm change = different model (sec. 2), only with a validation plan |
- Survey existing GPU codes and other fields before writing your own (licenses!). Lessons that
  transfer: GPU wins for ordered/event problems came from changing the algorithm (many independent
  histories in flight with one kernel per event type; time-stepped local collisions), not from
  parallelising a strict time order; physics left on the CPU caps the total gain.
- FP64: consumer GeForce/RTX and A40 have 1/32-1/64 FP64 rate; A100/H100 are the targets for double
  precision. AMD needs a HIP port and gives non-bitwise libm.

### Can a time-ordered stage be parallelised? Measure it (minutes, no new physics code)
1. Switch on the code's own interaction history (every collision/decay with time, position, particles).
2. Build the dependency graph between interactions:
   - lineage: B depends on A if B uses a particle A produced or changed (optimistic bound);
   - light cone: also if A lies within light travel time plus the maximum interaction range of B
     (exact conservative bound; use the code's own hard cutoff for the range).
3. Parallelism within one event = interactions / graph depth. Look at how it scales with the number of
   interactions and with time (dense early vs dilute late).
4. Validate the parser: history count = the code's own interaction count; lineage links checked by an
   independent phase-space match.
Measured for a hadronic afterburner: ~4-10x (light cone), growing only like sqrt(N). That is far less
than independent events give, so batch events and keep strict order inside each.

## 4. Output-identical CPU optimisation (strict protocol)
1. PLAN before code: for each change argue from the source why the output cannot change: random-number
   consumption (skipping a call that draws randoms shifts the whole stream), side effects and global
   state (COMMON blocks, caches), tie-breaking in "earliest next" searches, floating-point evaluation
   order. A change that cannot be argued safe is dropped or kept behind a default-off switch.
2. One small patch per change, commented with the reason; original code paths stay readable.
3. Typical candidates: skip expensive evaluations for candidates that can never be selected (use a
   rigorous bound, or evaluate lazily in selection order); hoist per-particle quantities out of pair
   loops; cache pure functions of discrete inputs; skip work for outputs that are switched off.
4. Compiler: accept only flags that keep the output identical with the production compiler (link-time
   optimisation often does; -march=native, -ffast-math and profile-guided optimisation often do not).
5. Validate on the production machine and compiler: byte-identical outputs over a large ensemble
   (thousands of samples, spanning the parameter space), change by change and all together, plus the
   full downstream chain on a few events.
6. Time lone on one pinned core AND under full-node load, several repeats, mean and spread.
7. Independent review (section 8) before anything replaces a production binary.

## 5. Faithful GPU port, CPU twin first
- Port into a new repo with git. Write the physics once as `__host__ __device__` functions; compile the
  same driver for CPU (g++) and GPU (nvcc). The CPU twin must reproduce the original bitwise (no
  -ffast-math, no -march, keep expression order). This separates porting bugs from GPU arithmetic.
  Also build the GPU with `--fmad=false` to separate FMA contraction effects from real bugs.
- One thread per grid cell; keep fields on the device for the whole evolution; replace text output
  between stages with device-to-device handoff (write only what downstream needs).

## 6. Validation ladder (do every rung, keep the evidence)
1. CPU twin vs original: byte-identical outputs on reference inputs.
2. GPU vs CPU: first step, then full run (max |diff|/max|x|, number of differing cells).
3. Ensemble (>= ~50 events spanning the parameter space): observables GPU vs CPU compared with a FLOOR =
   the original built with two compilers/flags. Below the floor = validated. Plot per-event log|rel diff|
   with the floor.
4. Physics QA on a pilot sample with error bars against the original chain and published numbers.
5. Independent review (section 8).
- GPU-only failures: replay the failing inputs on CPU, GPU with FMA and GPU with --fmad=false. Often a
  latent bug in the original triggered by roundoff: fix it behind a run-time switch (default fixed,
  0 = original), prove it changes nothing in events that already worked, report it to the authors. Do
  not silently drop failed events (non-random selection); rerun them with the fix and record it.

## 7. Throughput and balance
- One small event underfills a GPU. Fuse stages into one program, load tables once, keep K events in
  flight (host threads + per-thread streams). Choose K from a measured scan; prove outputs identical
  for any K.
- Run CPU stages concurrently on the node's cores; measure GPU busy fraction and CPU load to find the
  real bottleneck. Parallelise CPU stages across independent events, not threads within one event.
- When the CPU stage limits: add CPU-only nodes per GPU node, sized from measured core-s per event; do
  the output-identical CPU optimisation; pick the oversampling R (samples per expensive event) with the
  physics use in mind (ML train/test splits by parent event) and keep a small R = 1 check sample.

## 8. Independent review
- A reviewer (person or separate agent) who did not write the code gets the plan, the diffs and the
  invariants to check; does a clean rebuild, uses new inputs, runs sanitizers (compute-sanitizer for
  GPU), and recomputes every number in the report from raw files. Findings are fixed or explicitly
  accepted before production.

## 9. Production hygiene
- Every event: unique recorded seed (no clock seeds), md5 of outputs, status file, manifest row; write to
  a tmp dir and rename on success; failed events go to failed/ with logs; resubmission skips done events.
- Debug-queue test with the exact production settings before arrays; size tasks to ~60-70% of the wall
  limit from measured rates; record every job (id, account, QoS, node-h).
- Report: per-stage cost table, events per node-hour (charged, incl. start-up), speed-up per event and
  per node, GPU utilisation, cost for the target statistics, all with sample/job provenance.

## 10. Sharing back with the model authors
- Deliver like the original (e.g. an overlay zip of changed/new files plus a script that assembles it
  with the original package), a setup guide for other sites (toolchain versions, GPU arch flag, path
  limits, environment pitfalls), reference md5s and a self-test, and a short note for experts: what was
  done, how it was validated, performance, and the issues found in the original with fix and status.
- Remove personal paths, accounts, job ids and internal names; grep the files, PDF text and metadata.
- Test the package on the target hardware as a new user would (assemble, build, self-test, compare
  with the production binary) before sending.

## Pitfalls
- Hidden I/O dominates small events: text parsing, GB-size intermediate files, per-event table
  regeneration, unused outputs still computed.
- Legacy fixed-length path fields (e.g. 77 characters) silently fall back to rebuilding tables: keep
  work dirs short.
- Login-environment paths on network filesystems in batch jobs can stall everything: sanitise the env.
- Clock-based seeds give duplicate events when many run concurrently.
- An "end" or convergence check stricter than the original's resolution creates fake failures: compare
  with and without before calling it physics.
- Endless retry loops in samplers on rare inputs: add a timeout and a recorded seed-retry.
- compute-sanitizer can hang on multi-threaded per-thread-stream drivers: keep a single-thread build for
  sanitising.
