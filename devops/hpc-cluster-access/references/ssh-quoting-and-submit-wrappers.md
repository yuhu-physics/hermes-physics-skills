# SSH Quoting and Submit-Wrapper Pitfalls

Session-learned fixes for remote edits and Slurm wrapper launches over SSH.

## What went wrong

A remote command failed with:
- `unexpected EOF while looking for matching \'` during `ssh host '...'`

Root cause:
- nested quoting around a multiline heredoc / inline Python block
- the local shell consumed or mangled the remote heredoc before it reached the cluster

## Safer patterns

- Prefer a local temp script, then pipe it to the remote host.
- Prefer a single remote `python3 -c '...'` or `perl -0pi -e '...'` for small edits.
- For submit wrappers, avoid embedding heredocs inside quoted SSH commands.

## Verification before submit

Before launching a new array from a cloned package:
1. Run `bash -n <wrapper>`.
2. Check the default condition-list path points inside the new package.
3. Check log/output roots point inside the new package.
4. Use `sbatch --test-only` or a tiny smoke run before the real array.
