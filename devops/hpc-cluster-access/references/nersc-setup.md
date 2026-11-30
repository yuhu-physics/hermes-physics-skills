# NERSC Perlmutter setup

## Auth
SSH key registered at https://iris.nersc.gov (Manage SSH Keys), or a short-lived
`sshproxy` key. First login of the day may need password + OTP.

```
Host nersc
    User <USER>
    HostName perlmutter-p1.nersc.gov
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
```

```bash
ssh nersc 'echo connected'
ssh -O check nersc
```

## Directories and accounts
- Home: `/global/homes/<u>/<USER>/`; project space: `/global/cfs/projectdirs/<project>/<USER>/`
- You may have several allocations (e.g. one per experiment). **Ask which account
  to charge** when it isn't obvious.

## Environment
- `module purge` alone doesn't restore defaults; first:
  `source /opt/cray/pe/cpe/<ver>/restore_lmod_system_defaults.sh 2>/dev/null || true`
- Common modules: `cmake/3.30.2`, `gcc-native/14`, `python/3.11-...`.
  No ROOT/Geant4 modules — build or use a container.
- If `.bashrc` auto-activates conda, build scripts must deactivate it first.
- `gcc-native/14` doesn't provide `cc/c++` symlinks → pass explicit compiler paths to CMake.
- System Boost is old; install your own if needed.

## Interactive node (faster than sbatch for short work)
```bash
salloc --nodes 1 --qos interactive --time 01:00:00 --constraint cpu --account <ACCOUNT>
```

## GPU jobs
`-C gpu -q regular` (or `-q premium`, max 5 submitted jobs/user). Don't pass
`-q gpu_regular`. Validate first with `sbatch --test-only`.
80 GB GPUs: `--constraint=gpu,hbm80g`.

## Permission denied on a new laptop
```bash
ssh -v nersc hostname 2>&1 | grep 'Offering public key'
```
Compare with keys in iris; copy the registered key or register a new one.
If the key has a passphrase: `ssh-add ~/.ssh/id_rsa` before warm-up.

Docs: https://docs.nersc.gov/
