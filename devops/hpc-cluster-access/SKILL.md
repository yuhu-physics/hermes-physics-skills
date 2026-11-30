---
name: hpc-cluster-access
description: "Use when working on HPC clusters (LRC, NERSC, BNL SDCC) from a local Hermes agent. Persistent SSH ControlMaster tunnels; edit files, submit jobs, read logs without installing anything on the cluster."
version: 1.1.0-shared
author: Yu Hu (LBNL) — shared starter version
license: MIT
metadata:
  hermes:
    tags: [hpc, ssh, cluster, slurm, lawrencium, nersc, sdcc, bnl, globus]
    related_skills: [hpc-job-submission-and-analysis, project-session-log]
---

# HPC Cluster Access

You run Hermes on your laptop/desktop; your data and jobs live on a cluster
(Lawrencium/LRC, NERSC Perlmutter, ...). Installing the agent on the cluster is
not needed. Instead: authenticate ONCE per day with an SSH ControlMaster
tunnel, and the agent runs every command through that tunnel.

Replace placeholders: `<USER>` = your cluster username, `<ACCOUNT>` = your
Slurm account, `<PROJECT_DIR>` = your project directory.

## 1. One-time setup

### ~/.ssh/config

```
# Lawrencium (certificate auth, 12 h certs)
Host lrc-login
    User <USER>                       # MUST equal the cert "Principals"
    HostName lrc-login.lbl.gov
    IdentityFile ~/.ssh/ssh_certs/lrc_cert
    CertificateFile ~/.ssh/ssh_certs/lrc_cert-cert.pub
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
    ServerAliveInterval 60

# NERSC Perlmutter (key registered in iris.nersc.gov, or sshproxy key)
Host nersc
    User <USER>
    HostName perlmutter-p1.nersc.gov
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
    ServerAliveInterval 60
```

```bash
mkdir -p ~/.ssh/sockets && chmod 600 ~/.ssh/config
```

Details: `references/lawrencium-setup.md`, `references/nersc-setup.md`.

### Daily warm-up (the human does this, in a normal terminal)

```bash
# LRC: renew cert first if expired (PIN + OTP are typed by the human)
./request_cert.sh -p lrc
ssh lrc-login 'echo connected'
ssh nersc 'echo connected'      # password+OTP if needed
ssh -O check lrc-login          # expect "Master running"
```

After this, every `ssh lrc-login '...'` the agent runs reuses the socket — no
more prompts until ControlPersist expires.

**Secrets rule:** the agent never types passwords, PINs or OTPs. It may tell
you the exact command to run in another terminal.

## 2. How the agent works through the tunnel

```bash
ssh lrc-login 'cat /path/run.sh'                         # read
cat local.sh | ssh lrc-login 'cat > /path/run.sh'        # write (safe for any content)
ssh lrc-login 'ls -la /path/'                            # list
ssh lrc-login 'cd /path && sbatch submit.sh'             # submit
ssh lrc-login 'squeue -u <USER>'                         # monitor
ssh lrc-login 'cat /path/out.csv' > out.csv              # download small text
```

Typical loop: read script → edit locally → write back → `bash -n` → submit →
monitor → download small outputs → plot locally.

## 3. Rules that prevent most problems

1. **Never use `ControlMaster=no`** and never loop on fresh connections. Each
   one is a new login; repeated failures can get the account blocked.
2. **LRC accepts only ONE session per SSH connection** (tested: 1 of 12
   concurrent sessions). A remote process keeps that slot even after its local
   ssh client is killed, until it exits — then every new command fails with
   `Session open refused by peer` / `mux_client_request_session: session
   request failed`. So:
   - run ONE LRC command at a time; never leave `tail -f`, `watch` or sleep
     loops open over ssh — use sbatch plus short periodic `squeue` checks;
   - wrap anything that might hang in a REMOTE timeout:
     `ssh lrc-login 'timeout 300 <cmd>'`, so a killed local command cannot
     leave a process holding the slot;
   - if you run several agents, give each its own master socket (e.g. a
     `Match exec "test \"$HERMES_HOME\" = ..."` block in `~/.ssh/config` with a
     per-agent `ControlPath`), so one stuck agent can't block the others;
   - on refusal do NOT reset sockets by hand or loop retries: find and end
     this agent's own leftover ssh clients on that socket, wait ~30 s, retry
     once; if it still refuses, close only this agent's master
     (`ssh -O exit`) and do ONE fresh login. If that needs a cert/OTP, STOP
     and ask the human.
   NERSC masters accept several concurrent sessions, but new NERSC logins need
   password+OTP, so agents must never replace the NERSC master themselves.
3. **No sshfs.** It uses its own SSH stack, can't reuse the socket, and fails with
   cert auth. Use plain ssh commands.
4. **Never embed heredocs or multi-line Python in `ssh host '...'`.** The local
   shell expands `$`, backslashes, backticks before they reach the cluster. Write
   the file locally, check it, then `cat file | ssh host 'cat > remote'`.
   See `references/ssh-quoting-and-submit-wrappers.md`.
5. **Login-node MOTD pollutes output.** LRC prints `Environment loaded.` (19 bytes)
   on every connection. This breaks rsync/scp, corrupts binary files streamed
   with `ssh cat`, and turns `wc -l` into `Environmentloaded.11`. Filter with
   `grep -v 'Environment loaded'`, or `tr -cd '0-9'` for numbers, or strip the
   first 19 bytes for binaries (check with `hexdump -C file | head -2`).
   Note: `grep -v` returns exit 1 with empty output if *every* line matched — that
   is not a remote failure.
6. **`/tmp` is per-login-node.** Scripts, condition lists and configs used by
   `sbatch` must be on a shared filesystem (`/global/scratch`, `/global/home`,
   `/global/cfs`).
7. **Keep remote commands simple.** Absolute paths, no `$(...)` nesting. For
   anything complicated, upload a small script and run it on the cluster, return
   only a compact summary. Don't run heavy `find`/`ls -lt` over directories with
   10^5 files.
8. **CSV files may have `\r\n`.** `tr -d '\r'` before parsing.

## 4. Slurm essentials

```bash
sbatch script.sh
squeue -u <USER>
sacct -X -j <jobid> --format=JobID,State,ExitCode,Elapsed   # ground truth
scancel <jobid>
sbatch --test-only script.sh     # validates account/QoS/partition without submitting
```

- For arrays, **`sacct` is the truth**; `squeue` snapshots can be incomplete.
- Always **ask which account/QoS** to use when unsure (people often have several,
  e.g. one per experiment).
- **Never cancel running jobs** without explicit permission; check for completed
  outputs before resubmitting.
- For arrays, read the per-task `.out/.err` files, not only the main log
  (`references/slurm-array-log-inspection.md`). Don't invent progress numbers
  the job doesn't print.

### NERSC QoS notes
| QoS | Note |
|-----|------|
| regular | default, large arrays |
| premium | ~2x priority, **max 5 submitted jobs per user** |
| preempt | same priority as regular, preemptible |
| debug / interactive | short smoke tests |

GPU: use `-C gpu -q regular` (or `-q premium`). Passing `-q gpu_regular`
literally fails. Account is charged as `<ACCOUNT>_g` automatically. Need 80 GB
A100s: `--constraint=gpu,hbm80g`. Slurm `MaxRSS` is host RAM, not GPU memory.

## 5. Moving data between clusters: Globus

LRC ↔ NERSC transfers go DTN-to-DTN with the Globus CLI, never through your
laptop. Endpoints: LRC `lbnl#lrc` = `5791d5ee-c85a-4753-91f0-502a80d050d7`,
NERSC Perlmutter = `6bdc7956-fc0f-4ad2-989c-7aa5ee643a79`.
See `references/globus-cluster-transfer.md` (CLI traps included).

## 6. BNL SDCC (RCF): STAR and EIC

The old `rcf-login`-style hosts are gone; BNL SDCC is reached through the SSH
gateway `ssh.sdcc.bnl.gov`, then you hop to the experiment's interactive
nodes. STAR and EIC are usually **separate SDCC accounts** (different
usernames) on the same gateway — give each its own gateway alias so the
sockets don't collide. Other experiments (e.g. sPHENIX) follow the same
pattern with their own node names.

```
# STAR
Host star-sdcc-gateway
    User <STAR_USER>
    HostName ssh.sdcc.bnl.gov
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
    ServerAliveInterval 60
Host starsub01 starsub02
    User <STAR_USER>
    HostName %h
    ProxyJump star-sdcc-gateway
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
    ServerAliveInterval 60

# EIC
Host eic-sdcc-gateway
    User <EIC_USER>
    HostName ssh.sdcc.bnl.gov
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
    ServerAliveInterval 60
Host eicsub01 eicsub02
    User <EIC_USER>
    HostName %h
    ProxyJump eic-sdcc-gateway
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
    ServerAliveInterval 60
```
(Add `ForwardX11 yes` if you need X windows.)

Daily warm-up (human, once): `ssh starsub01 'echo connected'` /
`ssh eicsub01 'echo connected'`. Keys are managed through your SDCC account
page; see https://www.sdcc.bnl.gov/information/ssh and
https://www.sdcc.bnl.gov/information/getting-started.

SDCC pitfalls:
- **Check the login shell first** (`ssh eicsub01 'echo $0; ps -p $$'`). Some
  nodes default to `tcsh`, so bash loops, `$(...)`, and `2>&1` redirections
  sent through ssh fail or mislead. Keep remote commands simple, or upload a
  script and run it with `bash script.sh`.
- Don't assume old AFS paths (`/afs/rhic/...`) still exist; verify paths with
  `ls` on the node. Check `module`, CVMFS and containers (e.g. `eic-shell`) for
  software before building anything.
- Inspect shared production data in place first (shallow `ls`, metadata,
  one small file); don't scan or copy huge trees.
- Paths seen inside a container can differ from host paths; use the path
  the container's setup script uses.

## 7. Software builds on clusters (short version)

- Start build scripts with `conda deactivate; unset CONDA_PREFIX; module purge;
  module load ...` — conda in `.bashrc` silently contaminates builds.
  Template: `templates/conda-safe-build.sh`.
- NERSC: `gcc-native/14` does not set `cc/c++`; pass
  `-DCMAKE_C_COMPILER=/opt/cray/pe/gcc-native/14/bin/gcc
  -DCMAKE_CXX_COMPILER=/opt/cray/pe/gcc-native/14/bin/g++`. After a wrong
  compiler, wipe the build dir — CMake caches it.
- Long builds: separate sbatch jobs per component, chained with
  `--dependency=afterok:<id>`. Template: `templates/slurm-cpu-job.sh`.

## 8. Troubleshooting

| Symptom | Likely cause / fix |
|---------|--------------------|
| LRC: cert silently rejected, falls back to keyboard-interactive | `User` ≠ cert principal: `ssh-keygen -L -f ~/.ssh/ssh_certs/lrc_cert-cert.pub \| grep -E 'Principals\|Valid'` |
| LRC: cert request fails | check issuance service: `curl -I https://msm.scs.lbl.gov/v1/cert` (521 = service down, not your config) |
| `Permission denied (publickey)` on a new laptop | that key isn't registered (NERSC iris) — copy the right key or register a new one |
| socket dead after sleep/WiFi change | `ssh -O check host`; if not running: `ssh -O exit host`, then human re-runs warm-up |
| rsync "protocol version mismatch" | MOTD; use `ssh host 'cat f' > f` or `tar czf - dir` over ssh, or Globus |
| job "finishes" in seconds, no output | script/macro failed in batch env; read `.err`, try the command interactively |

## 9. Agent hygiene

- Put agent-created temporary scripts in one scratch folder (e.g. `hermes_tmp/`
  in the project, or a dedicated cache dir), not scattered in the project root.
- Show the plan before multi-step remote operations (download → analyze → plot).
- Check `hostname` instead of assuming which machine you are on.
