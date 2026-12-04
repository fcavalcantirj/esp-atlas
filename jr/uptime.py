"""EspAtlas Jr — the production probe that rolls a broken deploy back (SPEC-jr-self-heal.md §1g).

    python3 -I jr/uptime.py        # one probe; the runner's `uptime` job runs it every 5 minutes

Every 5 minutes: GET the three API routes. Healthy -> record the deployment that serves the site as the last good one.
The second consecutive failure of an incident -> `vercel rollback <last good>` when every condition below holds, else
an alert that names the condition that stopped it. One post per state change (incident, recovery, promote), never one
per probe. After a rollback Vercel pins production (later git builds are not promoted until `vercel promote`), so
while paused each healthy probe looks for a newer Ready production build, probes it, and promotes it, or tells a person.

The Vercel CLI flags, quoted from `--help` of CLI 66.2.0 (2026-12-04):
- rollback: "-y, --yes  Accept default value for all prompts"; "--timeout <TIME>  Time to wait for rollback
  completion (default: 3m)"
- promote: "-y, --yes  Skip the confirmation prompt when linking a Project"; "--timeout <TIME>  Time to wait for
  promotion completion (default: 3m)"
- inspect, ls: "--json  Output as JSON"; ls: "-e, --environment <ENVIRONMENT>  Filter deployments by environment"
- global: "-S, --scope <TEAM>  Team to run the command in (slug or ID)". The runner has no linked directory and no
  cached team, so every call names the team (JR_VERCEL_SCOPE). The token reaches the CLI only as VERCEL_TOKEN in the
  child's environment ("The token in VERCEL_TOKEN is not valid" proves the CLI reads it)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

SITE = "https://esp-atlas.com"
ROUTES = ("/api/health", "/api/status", "/api/parts?limit=1")
CONTROL = "https://api.vercel.com/"          # any HTTP answer = the runner is online
FAILS_TO_ACT = 2
COOLDOWN = timedelta(minutes=60)
CLI_TIMEOUT = "3m"
BYPASS_HEADER = "x-vercel-protection-bypass"


def _load(path: Path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(path: Path, state: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def _probe(fetch, base: str, headers: dict | None = None) -> list[tuple[str, int]]:
    return [(r, int(fetch(base + r, headers or {}) or 0)) for r in ROUTES]


def _cli_missing(env: dict) -> str | None:
    if not env.get("VERCEL_TOKEN"):
        return "no VERCEL_TOKEN on the runner"
    if not env.get("JR_VERCEL_SCOPE"):
        return "no JR_VERCEL_SCOPE (the Vercel team) on the runner"
    return None


def _cli(vercel, env: dict, args: list[str]) -> tuple[int, str]:
    return vercel([*args, "--scope", env["JR_VERCEL_SCOPE"]], env)


def _serving(vercel, env: dict, host: str) -> str | None:
    rc, out = _cli(vercel, env, ["inspect", host, "--json"])
    if rc != 0:
        return None
    try:
        return json.loads(out).get("id") or None
    except ValueError:
        return None


def _newer_build(vercel, env: dict, since: datetime, serving: str | None) -> dict | None:
    """The newest Ready production deployment created after `since` that is not the one serving."""
    project = env.get("JR_VERCEL_PROJECT") or "esp-atlas"
    rc, out = _cli(vercel, env, ["ls", project, "--environment", "production", "--json"])
    if rc != 0:
        return None
    try:
        deps = json.loads(out).get("deployments") or []
    except ValueError:
        return None
    cutoff = since.timestamp() * 1000
    ok = [d for d in deps if (d.get("state") or d.get("readyState")) == "READY" and d.get("id") != serving
          and (d.get("target") in (None, "production")) and float(d.get("createdAt") or 0) > cutoff]
    return max(ok, key=lambda d: float(d.get("createdAt") or 0)) if ok else None


def _routes_text(results) -> str:
    return ", ".join(f"{r} {s}" for r, s in results)


def run(now: datetime, state_path, env: dict, fetch, vercel, post) -> str:
    """One probe. Returns the one line the job prints."""
    st = _load(state_path)
    site = (env.get("JR_SITE_URL") or SITE).rstrip("/")
    host = urlparse(site).netloc
    off = env.get("JR_ROLLBACK") == "0"
    missing = _cli_missing(env)
    results = _probe(fetch, site)

    if not all(s == 200 for _r, s in results):
        if not fetch(CONTROL, {}):
            return f"uptime: {_routes_text(results)} · control unreachable: runner offline, nothing counted"
        st["fails"] = int(st.get("fails") or 0) + 1
        st.setdefault("first_fail_at", now.isoformat())
        line = f"uptime: FAIL {st['fails']}/{FAILS_TO_ACT} · {_routes_text(results)}"
        if st["fails"] >= FAILS_TO_ACT and not st.get("posted"):
            serving = None if missing else _serving(vercel, env, host)
            good = st.get("last_good")
            last_rb = st.get("last_rollback_at")
            if off:
                why = "rollback off (JR_ROLLBACK=0)"
            elif missing:
                why = missing
            elif last_rb and now - datetime.fromisoformat(last_rb) < COOLDOWN:
                why = f"a rollback was attempted less than 60 minutes ago ({last_rb})"
            elif not good:
                why = "no last good deployment recorded"
            elif not serving:
                why = "the serving deployment could not be read"
            elif serving == good:
                why = f"the last good deployment {good} is still serving: not a deploy problem"
            else:
                why = None
            head = f"🚨 esp-atlas API down ({_routes_text(results)}) · serving {serving or '?'} · last good {good or '?'}"
            if why:
                text = f"{head} · alert only: {why}"
            else:
                rc, _out = _cli(vercel, env, ["rollback", good, "--yes", "--timeout", CLI_TIMEOUT])
                st["last_rollback_at"] = now.isoformat()
                if rc == 0:
                    st["paused"], st["told"] = good, []
                    text = (f"{head} · rolled back {serving} -> {good}. Production is pinned: later builds go live "
                            f"only after `vercel promote <id>` (Jr promotes a newer build that passes its probe)")
                else:
                    text = f"{head} · rollback failed (exit {rc}); no other rollback for 60 minutes"
            post(text)
            st["posted"] = True
            line += " · " + text
        _save(state_path, st)
        return line

    serving = None if missing else _serving(vercel, env, host)
    if serving:
        st["last_good"] = serving
    line = f"uptime: ok · serving {serving or '?'}"
    if st.get("posted") and st.get("first_fail_at"):
        mins = int((now - datetime.fromisoformat(st["first_fail_at"])).total_seconds() // 60)
        text = f"✅ esp-atlas API recovered after {mins} min · serving {serving or '?'}"
        post(text)
        line += " · " + text
    st.update(fails=0, posted=False)
    st.pop("first_fail_at", None)

    if st.get("paused") and not missing and st.get("last_rollback_at"):
        build = _newer_build(vercel, env, datetime.fromisoformat(st["last_rollback_at"]), serving)
        told = list(st.get("told") or [])
        if build and build["id"] not in told:
            bypass = env.get("VERCEL_AUTOMATION_BYPASS_SECRET")
            url = "https://" + str(build.get("url") or "").removeprefix("https://")
            passed = bool(bypass) and not off and all(
                s == 200 for _r, s in _probe(fetch, url, {BYPASS_HEADER: bypass}))
            text = None
            if passed:
                rc, _out = _cli(vercel, env, ["promote", build["id"], "--yes", "--timeout", CLI_TIMEOUT])
                if rc == 0:
                    st.pop("paused", None)
                    st["told"] = []
                    text = f"✅ promoted {build['id']} (passed its probe); production follows git builds again"
                else:
                    text = f"⚠️ promote of {build['id']} failed (exit {rc}): a person runs `vercel promote {build['id']}`"
            else:
                reason = ("JR_ROLLBACK=0" if off else "no VERCEL_AUTOMATION_BYPASS_SECRET to probe it" if not bypass
                          else "it failed its probe")
                text = f"⏸ {build['id']} is Ready and unserved ({reason}): a person runs `vercel promote {build['id']}`"
            if st.get("paused"):
                st["told"] = told + [build["id"]]
            post(text)
            line += " · " + text
    _save(state_path, st)
    return line


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):      # a 302 to a login page is not a healthy answer
        return None


def _fetch(url: str, headers: dict) -> int:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": "esp-atlas-jr-uptime", **headers})
    try:
        with opener.open(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:  # noqa: BLE001 — any transport error is status 0
        return 0


def _vercel(args: list[str], env: dict) -> tuple[int, str]:
    cli = env.get("JR_VERCEL") or "vercel"
    try:
        p = subprocess.run([cli, *args], env=env, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"uptime: vercel {args[0]} failed to run ({type(e).__name__})", file=sys.stderr)
        return 127, ""
    return p.returncode, p.stdout


def _post(text: str) -> None:
    import notify
    import runner_gates
    notify.send_telegram(text)
    room = os.environ.get("JR_LEDGER_ROOM")
    if room:
        runner_gates.post_room(text, env={**os.environ, "JR_ROOM": room})


def main() -> int:
    env = dict(os.environ)
    state = Path(env.get("JR_STATE_DIR") or Path.home() / ".local" / "state" / "espatlas-jr") / "uptime.json"
    print(run(datetime.now(timezone.utc), state, env, _fetch, _vercel, _post))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
