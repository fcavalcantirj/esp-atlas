# Jr's jobs as an unprivileged user

`SPEC-model-providers.md` rule 5: no process that runs PR or branch code may be able to read the OpenAI key. A key
user can hide the key only from an account with no sudo and no docker, so Jr's jobs run as a dedicated user, `jr`. The
operator's account keeps hermes and the rest of the host's operations.

- `jobs.json`: every Jr job. Each entry gives its entry point, UTC schedule, environment names, state and migration step.
- `render.py`: writes `jr-<job>.service`, `jr-<job>.timer` and the env-file examples from `jobs.json` and a
  values file. The values file stays on the runner and is never committed. `--check` runs `systemd-analyze verify`.
- `scripts/test_runner_units.py` checks the following in CI, where it can run `systemd-analyze`:
  - the rendered units verify;
  - every entry point exists;
  - every environment name a job reads is listed;
  - no job is given `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`;
  - every lock two users can share lives in the shared directory;
  - only the delegate jobs get the Claude login.

`<operator>` is the account that runs hermes today, and `<jr home>` is `jr`'s home directory. The values file names
the real paths.

## Step 0: the user, the shared directory, the proofs (once)
```
sudo useradd --create-home --shell /bin/bash --user-group jr
sudo usermod -aG dialout jr                        # the lab's serial ports; nothing else
sudo groupadd jr-ops && sudo usermod -aG jr-ops <operator>
sudo chmod 700 /home/<operator>                    # jr must not read the operator's files
sudo loginctl enable-linger jr
echo 'd /run/jr-shared 2770 jr jr-ops -' | sudo tee /etc/tmpfiles.d/jr-shared.conf && sudo systemd-tmpfiles --create
sudo install -d -o jr -g jr-ops -m 2750 <receipts dir> <jr home>/log
sudo -u jr install -d -m 700 <jr home>/.config/espatlas-jr
sysctl fs.protected_regular                        # record it: 1 or 2 is why the locks below must move
```
As `jr`:
- make HTTPS clones of main (the self-updating one), the executor clone, the review clone, the telemetry clone and the
  lab clone. Every unit brings its clone to `origin/main` before it starts (two `ExecStartPre` lines from `render.py`,
  each under `timeout 90` and `-`-prefixed, so a GitHub outage only costs the update): main's clone is fast-forwarded
  on branch `main` and skipped while a tick holds `jr-tick.lock`; the executor clone is detached at `origin/main` and
  skipped while a delegate holds `jr-delegate.lock`; the telemetry clone is detached at `origin/main`. The tick updates
  its own clone (`scripts/jr-tick.sh`) and the lab keeps its own long-lived clone, so neither gets the lines;
- create the venvs: Jr's interpreter, the composio one for demand and telemetry, the lab's
  (`jr/requirements-image.txt`), and the delegate's;
- copy the delegate's code, without its credentials;
- write the values file;
- run `python3 ops/runner/render.py --values <values> --out <jr home>/.config/systemd/user --check`, which must exit 0.

**The lock move: the operator side, before any job moves.** Set these on every hermes Jr job, and keep them set for as
long as any hermes Jr job runs:
`JR_LOCK=/run/jr-shared/jr-tick.lock`, `JR_TICK_LOCK=/run/jr-shared/jr-tick-run.lock`,
`JR_DEMAND_LOCK=/run/jr-shared/jr-demand.lock`, `JR_DELEGATE_LOCK=/run/jr-shared/jr-delegate.lock`,
`JR_RUNNER_RECEIPTS=<receipts dir>`.
From then on, a hermes run and a `jr` timer take the same lock files. A switch made while a run is in flight cannot
double-run: the second one finds the lock held and exits 75.

Proofs, run as `jr`:
```
sudo -u jr sudo -n true; echo $?                     # expect non-zero (no sudo)
sudo -u jr docker ps; echo $?                        # expect non-zero (no docker)
sudo -u jr ls /home/<operator>; echo $?              # expect non-zero
sudo -u jr id -nG                                    # expect: jr dialout
sudo -u jr env | grep -c OPENAI_API_KEY              # expect 0
```

## Each migration step
For job `<job>` (and its pair, where a step has two):
1. **State:** copy the job's `state` paths (from `jobs.json`) from the operator's home into `jr`'s, then
   `chown -R jr:jr`.
2. **Secrets:**
   - `keys.env`: the variables named in `env/keys.env.example`, mode 0600. This is the first step's work; later steps
     only check that the file is there.
   - `jr-<job>.env`: the job's settings.
   - Files the job reads: `.composio.key` and the Solvr rooms file.
   - The old copies stay where they are until the shred step below.
3. **Switch, in one line:**
   ```
   <pause the hermes job or disable the operator's timer> && sudo -u jr XDG_RUNTIME_DIR=/run/user/$(id -u jr) systemctl --user enable --now jr-<job>.timer
   ```
   The lab is a service, not a timer: `systemctl --user enable --now jr-lab.service`.
4. **Acceptance [REAL]:**
   - Two consecutive natural runs as `jr`, each matched end to end: the receipt line, then the run id, PR, comment or
     commit it produced.
   - No run as the operator in that window.
   - The soak: 24 h for an hourly job, 48 h for a daily one.
5. **Rollback:**
   ```
   sudo -u jr XDG_RUNTIME_DIR=/run/user/$(id -u jr) systemctl --user disable --now jr-<job>.timer
   ```
   Then copy `jr`'s state back to the operator's home and resume the hermes job (or re-enable the operator's timer).
   The old secrets were never removed, so the rollback needs no secret.

| Step | Job(s) | Replaces | Why here |
|---|---|---|---|
| 1 | counts | the operator's counts timer | needs only the bot token: the smallest proof of the user, `keys.env` and the receipts |
| 2 | telemetry | hermes `jr-telemetry` | composio key + Telegram |
| 3 | demand | hermes `jr-demand` | composio key + Telegram + the shared demand lock |
| 4 | build-targets | hermes `jr-build-targets` | the first job to share the tick lock across users |
| 5 | lab | new (after #2338 is on main) | `dialout` only; its own clone |
| 6 | review | the operator's `jr-agent-review.timer` | **first delegate job.** Before it, the owner runs `claude setup-token` as `jr` (a new credential; the operator's stays). Put it in `delegate.env` (0600). |
| 7 | tick + heal | hermes `jr-tick` + the heal trigger | they share `heal-incidents.json` (the tick writes it, heal settles it), so they move together |
| 8 | daily + relay | hermes `jr-daily` + the relay part of the checkup | they share the executor clone; the checkup itself stays with hermes, observing |

**Shred:** after a secret's last consumer has soaked (the "read by" lines in `env/keys.env.example`), run
`shred -u` on the operator's copy. `GH_TOKEN` is the last to go, after step 8.

**Then** the providers' runner steps apply as written, with the runner user = `jr`. The key user, the proxy, and
`JR_OPENAI_BASE_URL` + `JR_LANES_PYTHON` in `jr-review.env`, `jr-heal.env` and `jr-daily.env`.

## Watching it
- Logs: `<jr home>/log/<job>.log`, readable by the operator through `jr-ops`.
- Receipts: `<receipts dir>/<job>.ran` (`<result> <UTC>`, or `running <UTC>` for the lab).
- The tick's daily line counts the jobs that run as `jr`: `jobs as jr: N/10` (`jr/chores.py`).
- **Kill one job:** disable its timer (above).
- **Kill all of them:** `sudo loginctl disable-linger jr`. That stops every user unit of `jr` at its next logout or
  reboot; to stop them at once, run `sudo systemctl stop user@$(id -u jr)`.
