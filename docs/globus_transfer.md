# Globus Transfer (optional)

Only needed if the agent host and the compute system do **not** see the same
filesystem, or if you want to publish results to collaborators. If everything is
on one filesystem, skip this entirely — the agent never touches it.

Two things people confuse, so worth stating once:

- **Globus Compute** runs your function on a remote machine. That is the agent's
  job submission path and is required.
- **Globus Transfer** moves files between machines. That is this document, and it
  is optional.

## Make the agent host a Globus collection

Only needed for a machine that is not already a registered Globus endpoint (a
workstation or small VM). HPC systems usually already have one — check the Globus
web app first and skip this if so.

```
cd ~                      # keep it out of the repo
wget https://downloads.globus.org/globus-connect-personal/linux/stable/globusconnectpersonal-latest.tgz
tar xzf globusconnectpersonal-latest.tgz && cd globusconnectpersonal-*/
./globusconnectpersonal -setup --no-gui
```

Headless, it prints a URL: open it, log in, paste the code back, then give the
collection a display name. Setup prints the collection ID — that is what goes in
`cas_agent/scripts/sync_shared.sh`. You can find it again under Collections in the
Globus web app.

Expose the directory you want to sync by adding it to
`~/.globusonline/lta/config-paths` (keep the existing `$HOME,0,1` line):

```
/path/to/your/shared/,0,1
```

Format is `<path>,<sharing 0|1>,<read-write 0|1>`.

Then start it:

```
./globusconnectpersonal -start &
```

It must be running for transfers to work.

## Log in to the CLI

```
pip install globus-cli
globus login
globus endpoint search --filter-scope my-endpoints    # confirm your collection ID
```

## Configure the script

Edit `cas_agent/scripts/sync_shared.sh` and fill in the collection IDs and paths —
the values shipped are placeholders. Note that **Globus paths are relative to the
collection root**, not POSIX paths; this catches people out on HPC collections
where the root is something like `/lus/eagle/projects`.

Then:

```
cd cas_agent/scripts
./sync_shared.sh          # publish the shared dir to the mirror
./sync_shared.sh -n       # do not wait for the push; leave it running on Globus
```

It is a standalone script. Run it by hand or from cron; the agent neither calls
it nor depends on it.

Interrupting the script does not stop a transfer — use `globus task cancel <id>`,
and `globus task list --limit 5` to see recent ones.

A pull step is included but commented out, since what to copy back is
workflow-specific. Only pull paths no local agent writes: `--sync-level mtime`
also overwrites on a size mismatch, so a newer local file is not protected.

## What to sync

The push is recursive over the whole shared directory, so anything a run writes
under it — including `runs/<run_id>/` with its metadata and prompt snapshots — is
mirrored automatically. Keep new run artefacts inside the shared directory and
they need no transfer step of their own.
