# Lawrencium (LBL) setup

## Auth: SSH certificates (valid 12 h)

Lawrencium uses certificate auth via the `lrc-scripts` package from LBL HPC.

```bash
# locate it (path differs per machine)
find ~ -maxdepth 4 -name request_cert.sh -path '*lrc*' 2>/dev/null
cd <that dir>
./request_cert.sh -p lrc        # asks username, PIN, OTP — human types these
```

Creates in `~/.ssh/ssh_certs/`: `lrc_cert`, `lrc_cert.pub`, `lrc_cert-cert.pub`.

### Check the principal (most common failure)
```bash
ssh-keygen -L -f ~/.ssh/ssh_certs/lrc_cert-cert.pub | grep -E 'Principals|Valid'
```
`Principals` must equal `User` in `~/.ssh/config`. If not, the cert is silently
rejected.

## SSH config
```
Host lrc-login
    User <USER>
    HostName lrc-login.lbl.gov
    IdentityFile ~/.ssh/ssh_certs/lrc_cert
    CertificateFile ~/.ssh/ssh_certs/lrc_cert-cert.pub
    ControlMaster auto
    ControlPath ~/.ssh/sockets/%r@%h-%p
    ControlPersist 12h
```

## Daily workflow
1. `./request_cert.sh -p lrc` (if cert expired)
2. `ssh lrc-login 'echo connected'`
3. Let the agent work through the tunnel.

## Environment notes
- Home: `/global/home/users/<USER>/`; group scratch: `/global/scratch/projects/<group>/<USER>/`
- Typical modules: `gcc/11.4.0 cmake/3.27.7 eigen/3.4.0 boost/...`; system Python 3.10.
- Slurm: partition / QoS / account depend on your group's condo — ask your group
  (e.g. `lr7` partition with a `condo_<group>_lr7` QoS and `lr_<group>` account).
- Login MOTD prints `Environment loaded.` — breaks rsync; use ssh cat / tar / Globus.
- sshfs does not work with cert auth.
- Long interactive builds: `screen -dmS name bash script.sh`.

## Safety rule
Never delete or modify raw beam-test/experimental data folders. Ask first before
any `rm -rf` on the cluster.

Official docs: https://it.lbl.gov/service/scienceit/high-performance-computing/
