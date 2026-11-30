# Slurm array log inspection for per-task progress

Use this when a wrapper submits an array and the main job `.out` only shows headers, while task-specific logs may contain the useful runtime details.

## What to inspect

- Main submission output: tells you whether the array launched at all.
- Per-task `.out` files: often contain the parameter echo (energy, angle, total events, output path).
- Per-task `.err` files: may contain failures or be empty.
- Task-specific logs under the project's notes directory are usually the best source for per-condition status.

## What to report

Only report progress that is actually printed by the job or wrapper, such as:
- `Events: 60000`
- `Beam energy: 13 keV`
- `Elapsed seconds: 43183`
- `Simulation ROOT written to ...`

If no live counter exists, say that the wrapper does not emit one. Do not infer a finished-event count from the total target unless the log explicitly prints it.

## Common log patterns seen in the gamma scan wrapper

Per-task `.out` files may include lines like:

- `energy_keV=5`
- `events_k=42`
- `events=42000`
- `Run tag: corrected_sub_angle0_5keV`
- `Beam energy: 5 keV`
- `Theta: 0 deg`
- `Beam side: sub`
- `Output: .../corrected_sub_angle0_5keV`
- `Elapsed seconds: 7154`
- `Simulation ROOT written to .../full_v3_gamma_collect.root`

The matching `.err` files may be empty even while the job is running.

## Caution

- Do not fabricate per-job event completion numbers if the wrapper never prints them.
- If the user asks for a per-job event-progress table, inspect the runtime output first; if none exists, say that the wrapper does not expose it.
