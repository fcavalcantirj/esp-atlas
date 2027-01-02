"""The lab's PR (jr/lab/publish.py): one jr/lab-<stamp> branch per result, opened as Jr with the `jr-data` label.

Commit 1 holds the capture and result.json under docs/lab/<board>/<recipe>/ (the only log kept for that pair). Commit 2
writes the recipe's `tested` whose log_url is a raw URL AT COMMIT 1 (immutable once pushed; the repository merges with
merge commits, so it stays reachable), plus the release-bin rail when the recipe has none, plus appended sources[] rows
for both. That is exactly what scripts/check_lab.py lets a lab PR change; data_merge re-checks it from main's code.
A composed result (an app tested inside the parking image, SPEC-coverage-verification.md amendment 2026-12-14) writes
`tested.installed_with` and its sources[] row, and never a rail: the site cannot install the composition.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import yaml

RAW = "https://raw.githubusercontent.com/fcavalcantirj/esp-atlas"
DATA_LABEL = "jr-data"


class RailConflict(Exception):
    """The recipe already cites another binary as its rail: the lab never rewrites it."""


def log_url(sha: str, result: dict) -> str:
    return f"{RAW}/{sha}/docs/lab/{result['board']}/{result['recipe']}/{result['log']}"


def _q(v) -> str:
    return v if isinstance(v, int) else "'" + str(v).replace("'", "''") + "'"


def _split(text: str) -> tuple[list[str], str]:
    if not text.startswith("---\n"):
        raise ValueError("no frontmatter")
    end = text.index("\n---\n", 4)
    return text[4:end].split("\n"), text[end + 1:]


def _block(lines: list[str], key: str) -> tuple[int, int] | None:
    """[start, end) of the top-level `key:` block."""
    for i, ln in enumerate(lines):
        if ln == f"{key}:" or ln.startswith(f"{key}: "):
            j = i + 1
            while j < len(lines) and (lines[j].startswith(" ") or lines[j].startswith("- ") or not lines[j]):
                j += 1
            return i, j
    return None


def apply_tested(text: str, result: dict, url: str) -> str:
    if str(result.get("version") or "").strip() in ("", "None"):
        raise ValueError(f"{result.get('recipe')}: the result has no version; a public fact never says 'None' (#2301)")
    lines, rest = _split(text)
    fm = yaml.safe_load("\n".join(lines)) or {}
    asset = result["asset_url"]
    flash = fm.get("flash") or {}
    has_rail = bool(flash.get("bin_url"))
    composed = result.get("installed_with")
    if composed and (has_rail or flash.get("parts")):
        raise RailConflict(f"{fm.get('id')}: a composed result never publishes a flash path, and this recipe carries one; "
                           "a person decides")
    if has_rail and (flash["bin_url"] != asset or str(flash.get("offset", "0x0")) != result["offset"]):
        raise RailConflict(f"{fm.get('id')}: flash.bin_url is {flash['bin_url']}, not the tested asset")
    # A broken result publishes no flash path (2026-12-10): the site blocks installs on the recipe's `status` only, so a
    # rail beside `tested.status: broken` is an install button for an image the lab watched boot-loop (#2389, #2392).
    # `boots` adds the rail when the recipe has none; `broken` adds nothing, and `broken` on a recipe that already
    # carries this rail is a named refusal: the lab never retracts a rail a person or an earlier boot put there.
    if result["status"] == "broken" and has_rail:
        raise RailConflict(f"{fm.get('id')}: tested broken on an existing rail {flash['bin_url']}; a person decides")
    add_rail = result["status"] == "boots" and not has_rail and not composed
    if add_rail and flash.get("offset") not in (None, result["offset"]):
        raise RailConflict(f"{fm.get('id')}: flash.offset is {flash.get('offset')}, not {result['offset']}")
    old = _block(lines, "tested")
    if old:
        del lines[old[0]:old[1]]
    if add_rail:
        fb = _block(lines, "flash")
        rail = [f"  bin_url: {asset}"] + ([] if flash.get("offset") else [f"  offset: {_q(result['offset'])}"])
        if fb:
            lines[fb[1]:fb[1]] = rail
        else:
            at = (_block(lines, "sources") or (len(lines), len(lines)))[0]
            lines[at:at] = ["flash:", "  method: release-bin", *rail]
    tested = {"status": result["status"], "via": "lab", "as_of": result["as_of"], "version": result["version"],
              "asset_url": asset, "sha256": result["sha256"], "offset": result["offset"],
              **({"installed_with": {"url": composed["url"], "sha256": composed["sha256"]}} if composed else {}),
              "board_serial": result["board_serial"], "log_url": url, "capture_seconds": result["capture_seconds"],
              "resets": result["resets"]}
    at = (_block(lines, "sources") or (len(lines), len(lines)))[0]
    lines[at:at] = ["tested:", *[ln for k, v in tested.items() for ln in (
        [f"  {k}:", *[f"    {kk}: {_q(vv)}" for kk, vv in v.items()]] if isinstance(v, dict) else [f"  {k}: {_q(v)}"])]]
    rows = [("tested.asset_url", asset), ("tested.log_url", url)]
    if composed:
        rows.append(("tested.installed_with.url", composed["url"]))
    if add_rail:
        rows.append(("flash.bin_url", asset))
    sb = _block(lines, "sources")
    new = [s for f, u in rows for s in (f"- field: {f}", f"  url: {u}", f"  verified: {_q(result['as_of'])}")]
    if sb is None:
        lines += ["sources:", *new]
    else:
        end = sb[1]
        while end > sb[0] + 1 and not lines[end - 1].strip():
            end -= 1
        lines[end:end] = new
    return "---\n" + "\n".join(lines) + "\n" + rest


def _git(clone: Path, *args: str, env: dict) -> str:
    ident = [] if subprocess.run(["git", "config", "user.email"], cwd=clone, capture_output=True, text=True).stdout.strip() \
        else ["-c", "user.name=espatlas-jr", "-c", "user.email=espatlas-jr@users.noreply.github.com"]
    p = subprocess.run(["git", *ident, *args], cwd=clone, capture_output=True, text=True, env={**os.environ, **env})
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def publish(clone: Path, out_root: Path, result: dict, *, now: str, gh, env: dict) -> str:
    """Branch, two commits, push, one PR. The clone is left on main."""
    clone = Path(clone)
    stamp = re.sub(r"[-:]", "", now)[:13].replace("T", "-")              # 2026-12-01T12:00:00Z -> 20261201-1200
    branch = f"jr/lab-{stamp}"
    rel = Path("docs") / "lab" / result["board"] / result["recipe"]
    recipe_rel = Path("data") / "recipes" / result["recipe"] / "recipe.md"
    _git(clone, "fetch", "-q", "origin", "main", env=env)
    _git(clone, "checkout", "-q", "-B", branch, "origin/main", env=env)
    try:
        dst = clone / rel
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(Path(out_root) / rel, dst)
        _git(clone, "add", "-A", str(rel), env=env)
        _git(clone, "commit", "-q", "-m", f"lab: {result['recipe']} {result['status']} (capture {result['run']})", env=env)
        log_sha = _git(clone, "rev-parse", "HEAD", env=env)
        rp = clone / recipe_rel
        rp.write_text(apply_tested(rp.read_text(encoding="utf-8"), result, log_url(log_sha, result)), encoding="utf-8")
        _git(clone, "add", str(recipe_rel), env=env)
        _git(clone, "commit", "-q", "-m", f"lab: {result['recipe']} tested {result['status']} at v{result['version']}", env=env)
        _git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}", env=env)
    finally:
        subprocess.run(["git", "checkout", "-q", "main"], cwd=clone, capture_output=True)
    iw = result.get("installed_with")
    inside = (f" inside the parking image `{iw['url']}` (sha256 `{iw['sha256']}`; the composition was flashed whole at "
              "0x0, so no flash rail is published)") if iw else ""
    body = (f"The hardware lab flashed `{result['asset_url']}` (sha256 `{result['sha256']}`) at {result['offset']}"
            f"{inside} on {result['board']} (serial {result['board_serial']}) and captured {result['capture_seconds']} s of its boot: "
            f"**{result['status']}** ({result['resets']} reset(s)). The capture: {log_url(log_sha, result)}\n\n"
            "scripts/check_lab.py re-fetches the asset and the log and re-judges the capture before any merge "
            "(jr-data-merge, switch `lab_automerge`, kill `JR_LAB`). No model was involved.")
    return gh("pr", "create", "--base", "main", "--head", branch, "--label", DATA_LABEL,
              "--title", f"lab: {result['recipe']} {result['status']} at v{result['version']}", "--body", body)
