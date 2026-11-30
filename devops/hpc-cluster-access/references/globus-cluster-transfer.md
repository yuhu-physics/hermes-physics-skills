# Globus cluster-to-cluster transfer (LRC <-> NERSC)

Preferred for large LRC <-> NERSC copies: DTN-to-DTN, nothing crosses your laptop,
and it survives you disconnecting. (Direct ssh NERSC -> LRC:22 is blocked anyway.)

## One-time setup (human)
```bash
curl -s https://raw.githubusercontent.com/globus/globus-cli/main/scripts/install.sh | bash
globus login --no-browser        # open URL, authorize, paste code
```
Link institutional identities at https://app.globus.org/settings/identities if needed.

## Endpoints
- LRC: `lbnl#lrc` = `5791d5ee-c85a-4753-91f0-502a80d050d7` (LBNL-managed; whole FS incl. /global/scratch)
- NERSC Perlmutter = `6bdc7956-fc0f-4ad2-989c-7aa5ee643a79`

Traps: search hits named "Lawrencium ..." are usually other users' guest
collections (PermissionDenied). "LBNL DTN01" may be non-functional.

## CLI traps
- `globus endpoint search X --format unix` misaligns columns → wrong UUIDs.
  Use JSON:
  `globus endpoint search "X" --format json | python3 -c "import json,sys; [print(e['display_name'], e['id']) for e in json.load(sys.stdin)['DATA']]"`
- `--jq` expressions starting with `.` may fail; use python.

## Transfer
```bash
globus ls <SRC_EP>:/src/path/          # verify access on both sides first
globus ls <DST_EP>:/dst/path/
globus transfer "<SRC_EP>:/src/dir/" "<DST_EP>:/dst/dir/" --recursive --label "name"
```
- Trailing slashes copy directory *contents* into the destination.
- Task ID is on the `Task ID: <uuid>` line → `awk '{print $3}'`.
- Monitor: `globus task show <id> --format json` (status, files_transferred, nice_status).
- `GCS_MANAGER_UNAVAILABLE` is transient; it retries itself — don't resubmit.
- One transfer per logical folder makes verification easier.

## Verify
After SUCCEEDED, compare per-folder file counts and `du` sizes at source and
destination (ssh to both clusters). For critical data, also compare checksums
and check for name collisions at the destination *before* transferring.
