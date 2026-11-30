# SLURM job dependencies

## Basic
```bash
sbatch simulation.sh                         # -> Submitted batch job 123
sbatch --dependency=afterok:123 analysis.sh  # starts only if 123 succeeded
```
Capture the ID safely: `jid=$(sbatch --parsable simulation.sh)`.

## Independent workstreams: separate dependencies
```bash
sbatch --dependency=afterok:123 analysis_a.sh
sbatch --dependency=afterok:456 analysis_b.sh
```
Don't use `afterok:123:456` unless the analysis truly needs both — it waits for both.

## Arrays
```bash
jid=$(sbatch --parsable --array=0-23 simulation_array.sh)
sbatch --dependency=afterok:$jid analysis.sh   # after ALL array tasks succeed
```
Other types: `afterany` (regardless of state), `afternotok` (only on failure,
useful for cleanup/notification jobs).

## Email
```bash
#SBATCH --mail-type=END,FAIL
#SBATCH --mail-user=<you>@lbl.gov
```

## QoS reminders
- NERSC: `regular` (default), `premium` (higher priority, max 5 submitted jobs per
  user), `preempt` (regular priority, preemptible), `debug`/`interactive` for tests.
- LRC: partition/QoS/account come from your group's condo — ask your group.

## Monitoring
```bash
squeue -u $USER
sacct -X -u $USER --starttime=$(date +%Y-%m-%d) --format=JobID,JobName,State,ExitCode,Elapsed
scancel <jobid>      # only with permission for running jobs
```
