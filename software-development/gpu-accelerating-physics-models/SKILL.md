---
name: gpu-accelerating-physics-models
description: Use when moving a model to GPUs. Port, then validate.
---
# GPU-accelerating an existing physics model (hydro, transport, Monte Carlo)

A model-agnostic procedure. Example of what it gives: a 2+1D viscous hydro on a ~260 x 260 grid went from
~70 s to ~0.25 s per event on one A100 (~280x), with results below the CPU compiler-to-compiler difference.

## 0. Decide whether the GPU is worth it (1-2 days)
- Profile one representative event of the WHOLE chain first (per step: wall, CPU core-s, I/O bytes, fixed
  vs per-sample cost). Write a per-step table; part of the end-to-end gain often comes from non-GPU fixes
  (I/O, tables regenerated every event, text formats between stages).
- GPU-friendly: grid/stencil PDEs (hydro, diffusion, field solvers), per-cell or per-particle independent
  work, large integrals over surfaces. GPU-hostile: event-ordered cascades (collision lists ordered in
  time), heavy branching, dynamic lists, global-state Fortran. Keep those on CPU or move them to CPU nodes.
- Amdahl: speed-up of the chain = 1 / (CPU-remaining fraction). Estimate it before porting.
- Survey existing GPU codes (check licenses) before writing your own; decide between (A) adopting a
  different GPU model (needs physics re-validation) and (B) a faithful port of the model in use (validation
  is mechanical). Choose B when results must match the established model.
- Check FP64 needs: consumer GeForce/RTX and A40 have 1/32-1/64 FP64 rate; A100/H100 are the targets for
  double-precision physics. AMD (MI100/MI250) needs a HIP port (hipify) and gives non-bitwise libm.

## 1. Faithful port, CPU twin first
- Copy the original into a read-only reference tree; never edit it. Port into a new repo with git.
- Write the physics once as `__host__ __device__` functions; compile the same driver for CPU (g++) and
  GPU (nvcc). The CPU twin must reproduce the original bitwise (no -ffast-math, no -march, keep
  expression order). This isolates GPU arithmetic from porting bugs. Build the GPU also with
  `--fmad=false` to separate FMA contraction effects from real bugs.
- One thread per grid cell; keep fields on the device for the whole evolution; replace text output
  between stages with device-to-device handoff (only write what downstream needs).

## 2. Validation ladder (do every rung, keep the evidence)
1. CPU twin vs original: byte-identical outputs on reference inputs.
2. GPU vs CPU: first step, then full run (max |diff|/max|x|, number of differing cells).
3. Ensemble (>= ~50 events spanning the parameter space): physics observables GPU vs CPU compared with a
   FLOOR = the same original code built with two compilers/flags (e.g. -march=native vs generic). GPU
   differences below the floor = validated. Plot log|rel diff| per event with the floor.
4. Physics QA on a pilot sample with error bars against the CPU chain and published model numbers.
5. Independent review by someone (or an agent) who did not write the code: clean rebuild, new inputs,
   compute-sanitizer, recompute every number in the report from raw files.
- GPU-only failures: replay the failing inputs on CPU g++, nvcc FMA and nvcc --fmad=false. Often a latent
  bug in the original hit by roundoff: fix it behind a run-time switch (default fixed, 0 = original),
  prove it changes nothing in events that already worked, report it to the model authors. Do not just
  drop failed events (non-random selection).

## 3. Throughput: many events per GPU
- One small event (~1e5 cells) underfills an A100 and is launch/host-overhead bound. Fuse stages into one
  program, load tables once, keep K events in flight (host threads + per-thread streams).
- Choose K from a measured K scan (knee of s/event), not from memory size. Prove outputs are identical for
  any K.
- Use the node's CPU cores for the CPU stages concurrently (scheduler feeding GPU and CPU workers);
  measure GPU busy fractions and CPU load to find the real bottleneck.
- For costly downstream sampling, reuse each expensive event R times (oversampling); choose R with the
  physics use in mind (ML train/test splits must be by parent event), and run a small R = 1 check sample.

## 4. Production hygiene
- Every event: unique seed recorded (no clock seeds), md5 of outputs, status file, manifest row; write to
  a tmp dir and rename on success; failed events go to failed/ with logs; resubmission skips done events.
- Test job (debug queue) with the exact production settings before submitting arrays; size tasks to
  ~60-70% of the wall limit from measured rates; record every job (id, account, QoS, node-h).
- Report: per-step cost table, events per node-hour (charged, incl. start-up), speed-up per event and per
  node, GPU utilisation, cost for the target statistics, with sample/job provenance.

## Pitfalls
- Hidden I/O dominates small events: text parsing, GB-size intermediate files, per-event table
  regeneration.
- Login-environment paths on network filesystems in batch jobs can stall everything: sanitize the job env.
- Clock-based seeds in legacy codes give duplicate events when many run concurrently.
- A ported "end" or convergence check stricter than the original algorithm's resolution creates fake
  failures: compare outputs with and without before calling it a physics problem.
- compute-sanitizer can hang on multi-threaded per-thread-stream drivers: keep a single-thread legacy-stream
  build for sanitizing.
