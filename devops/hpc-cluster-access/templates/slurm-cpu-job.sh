#!/bin/bash
#SBATCH -J <job_name>
#SBATCH -N 1
#SBATCH -n 32
#SBATCH -C cpu          # Required on NERSC Perlmutter (cpu or gpu)
#SBATCH -q regular
#SBATCH -A <account>    # Ask user which account to use
#SBATCH -t 04:00:00

cd /path/to/work
bash your_build_script.sh
