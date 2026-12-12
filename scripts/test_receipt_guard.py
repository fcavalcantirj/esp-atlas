"""scripts/receipt_guard.py — a tick PR is mergeable on its evidence receipts alone only when every added
recipe's PASS receipt holds again on the live upstream. Throwaway git repos, fake GitHub answers."""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

import receipt_guard as rg

BRANCH = "jr/tick-20261117-1900"
FW = """---
id: {fid}
type: firmware
name: {name}
url: https://github.com/o/{fid}
category: multi
socs:
- esp32-s3
sources:
- field: '*'
  url: https://github.com/o/{fid}
  verified: '2026-11-17'
---

Body.
"""
RECIPE = """---
id: {board}__{fid}
type: recipe
board: {board}
firmware: {fid}
status: unverified
chip_family: esp32-s3
notes: "{fid} names this board as {name} in its repository name/description; named in the repository itself, not verified on hardware.{receipt}"
sources:
- field: '*'
  url: https://github.com/o/{fid}
  verified: '2026-11-17'
---

# {board} x {fid}
"""
CATALOG = {"m5cardputer-adv": {"id": "m5cardputer-adv", "name": "Cardputer-Adv", "aka": [], "soc": "esp32-s3", "brand": "m5stack"},
           "m5cardputer": {"id": "m5cardputer", "name": "Cardputer", "aka": ["m5stack_cardputer"], "soc": "esp32-s3", "brand": "m5stack"},
           "m5nanoc6": {"id": "m5nanoc6", "name": "NanoC6", "aka": [], "soc": "esp32-c6", "brand": "m5stack"}}


def _git(repo, *args):
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout


def _commit(repo, subject):
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", subject)


def _write(repo, rel, text):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _write(r, "data/firmware/seed/firmware.md", FW.format(fid="seed", name="Seed"))
    _write(r, "jr/proposed_ledger.json", "{}")
    _commit(r, "base")
    _git(r, "checkout", "-q", "-b", BRANCH)
    return r


def add_edge(repo, fid="uhf-expansion", board="m5cardputer-adv", name="Cardputer-Adv", receipt=" Evidence check v3 PASS — named: the source names m5cardputer-adv."):
    _write(repo, f"data/firmware/{fid}/firmware.md", FW.format(fid=fid, name=name))
    _write(repo, f"data/recipes/{board}__{fid}/recipe.md", RECIPE.format(board=board, fid=fid, name=name, receipt=receipt))
    _write(repo, "jr/proposed_ledger.json", json.dumps({"by_id": {fid: {"status": "proposed"}}}))
    _commit(repo, f"feat(jr): tick — {fid}")


def _host_skips_platformio(environ, have_platformio: bool) -> bool:
    """Only a host with no `CI` variable at all and no PlatformIO skips (lane BLOCK on #2731 round 12: `CI=` is CI)."""
    return not have_platformio and "CI" not in environ


@pytest.fixture(autouse=True)
def _platformio_or_skip(monkeypatch):
    """E3 runs the pinned PlatformIO (jr/requirements-claims.txt). CI installs it and runs every case (a missing
    install fails there: `CI` is set); a host without it (the runner's keyless review run, a laptop) skips the cases
    that reach PlatformIO, with the reason, instead of failing them."""
    if _host_skips_platformio(os.environ, importlib.util.find_spec("platformio") is not None):
        def skip(*_a, **_k):
            pytest.skip("PlatformIO 6.2.0 (jr/requirements-claims.txt) is not installed on this host; CI installs it")
        monkeypatch.setattr(rg, "_resolved", skip)


SHA = "a" * 40          # what the fake upstream resolves every branch ref to (a widening is read at one commit)


def _tree(paths):
    return {"truncated": False, "tree": [{"path": p, "type": "blob", "mode": "100644", "sha": "b" * 40} for p in paths]}


def fake_upstream(description="", readme="", pio="", assets=()):
    def api(path):
        if "/commits/" in path:
            return {"sha": SHA}
        if "/git/trees/" in path:
            return _tree(["platformio.ini", "README.md"])
        if path.endswith("/readme"):
            return {"content": base64.b64encode(readme.encode()).decode()}
        if "/releases" in path:
            return [{"assets": [{"name": a} for a in assets]}]
        return {"description": description, "default_branch": "main", "id": 7, "full_name": "o/seed"}
    def raw(url):
        return pio if url.endswith("platformio.ini") else None
    return api, raw


def _bytes(raw):
    """The guard's byte reader over a test's text reader."""
    return lambda url: (lambda text: None if text is None else text.encode("utf-8"))(raw(url))


def run(repo, **upstream):
    api, raw = fake_upstream(**upstream)
    return rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=raw, raw_bytes=_bytes(raw), catalog=CATALOG)


def test_a_pass_receipt_that_holds_live_makes_the_pr_eligible(repo):
    add_edge(repo)
    problems, lines = run(repo, description="UHF expansion firmware for the M5Stack Cardputer-Adv")
    assert problems == [], problems
    # an old v3 receipt is re-judged by the CURRENT rules (v4 since 2026-11-19): that is the guard's point
    assert any("receipt v3 PASS; live re-check v4 PASS" in ln for ln in lines)


def test_a_receipt_that_no_longer_holds_on_the_live_upstream_is_not_eligible(repo):
    add_edge(repo)
    problems, _ = run(repo, description="A generic tool", readme="Runs on any ESP32-S3 board.")
    assert len(problems) == 1 and problems[0].startswith("E2") and "live re-check is FAIL" in problems[0]


def test_an_uncertain_or_missing_receipt_is_a_persons_or_the_agents(repo):
    add_edge(repo, receipt=" Evidence check v3 UNCERTAIN — sibling: named only generically.")
    assert any(p.startswith("E1") and "UNCERTAIN, not PASS" in p for p in run(repo, description="Cardputer-Adv tool")[0])
    add_edge(repo, fid="plain", board="m5cardputer", name="Cardputer", receipt="")
    assert any(p.startswith("E1") and "no evidence receipt" in p for p in run(repo, description="Cardputer tool")[0])


def test_an_edited_existing_record_or_a_deletion_is_not_eligible(repo):
    add_edge(repo)
    _write(repo, "data/firmware/seed/firmware.md", FW.format(fid="seed", name="Seed v2"))
    _commit(repo, "feat(jr): touch the seed")
    problems = run(repo, description="Cardputer-Adv tool")[0]
    assert any(p.startswith("E3") and "edited" in p for p in problems)


def test_a_tick_pr_that_adds_no_recipe_has_nothing_to_vouch_for(repo):
    _write(repo, "jr/proposed_ledger.json", '{"by_id": {"x": {"status": "rejected"}}}')
    _commit(repo, "feat(jr): tick — memory only")
    problems = run(repo)[0]
    assert problems == ["E4 no recipe added: nothing receipted to vouch for"]


def test_an_unreadable_upstream_is_no_verdict(repo):
    add_edge(repo)
    def api(path):
        raise rg.Unreadable("GitHub API repos/o/uhf-expansion: HTTP 503")
    with pytest.raises(rg.Unreadable):
        rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda u: None, catalog=CATALOG)


def test_only_tick_branches_and_exit_codes(repo, capsys):
    with pytest.raises(rg.Unreadable):
        rg.check(repo, base="main", head="HEAD", branch="feat/x", catalog=CATALOG)
    assert rg.main(["--repo", str(repo), "--base", "main", "--branch", "feat/x"]) == 2


def test_receipt_of_reads_the_notes():
    assert rg.receipt_of({"notes": "x. Evidence check v3 PASS — named: y."}) == ("3", "PASS")
    assert rg.receipt_of({"notes": ["a", "Evidence check v2 UNCERTAIN — sibling"]}) == ("2", "UNCERTAIN")
    assert rg.receipt_of({"notes": "no receipt here"}) is None and rg.receipt_of({}) is None


def test_a_renamed_and_edited_existing_record_is_not_eligible(repo):
    # 4th review of #1809 (2026-11-19): without --no-renames a rename+edit showed as R096, neither M nor D
    add_edge(repo)
    _git(repo, "mv", "data/firmware/seed/firmware.md", "data/firmware/seed/firmware-renamed.md")
    _write(repo, "data/firmware/seed/firmware-renamed.md", FW.format(fid="seed", name="Seed v2"))
    _commit(repo, "feat(jr): rename and edit the seed")
    problems = run(repo, description="Cardputer-Adv tool")[0]
    assert any(p.startswith("E3") for p in problems), problems



def test_an_old_pass_receipt_the_current_rules_no_longer_grant_is_not_eligible(repo):
    # tick PR #1828 (2026-11-19): recipe m5cardputer__m5-crystal carried "Evidence check v3 PASS"; upstream says
    # "Cardputer-ADV (Cardputer v1.1)" and builds only [env:cardputer-adv]. Rules v4 answer UNCERTAIN.
    add_edge(repo, fid="m5-crystal", board="m5cardputer", name="Cardputer",
             receipt=" Evidence check v3 PASS — named: the source names m5cardputer.")
    problems = run(repo, description="Firmware for M5Stack devices",
                   readme="- Devices: M5StickCPlus2, M5StickS3, Cardputer-ADV (Cardputer v1.1)")[0]
    assert any(p.startswith("E2") and "UNCERTAIN" in p for p in problems), problems



def test_report_only_prints_the_verdict_and_exits_zero_when_not_eligible(repo, monkeypatch, capsys):
    add_edge(repo, receipt="")                                               # no receipt: E1
    api, raw = fake_upstream(description="UHF expansion firmware for the M5Stack Cardputer-Adv")
    real = rg.check
    monkeypatch.setattr(rg, "check", lambda r, **kw: real(r, **{**kw, "api": api, "raw": raw, "catalog": CATALOG}))
    args = ["--repo", str(repo), "--base", "main", "--branch", BRANCH]
    assert rg.main(args) == 1
    assert rg.main(args + ["--report-only"]) == 0
    assert "NOT ELIGIBLE" in capsys.readouterr().out


# --- E3's one exception (2026-12-11): an append-only chip widening the guard verifies live ----------------------

PIO = "[env:cardputer]\nboard = m5stack-cardputer\n\n[env:nanoc6]\nboard = m5stack-nanoc6  ; the C6 build\n"
ROW = "- field: {field}\n  url: {url}\n  verified: '2026-12-11'\n"
LINE5 = "https://github.com/o/seed/blob/main/platformio.ini#L5"


def widen(repo, socs=("esp32-c6", "esp32-s3"), rows=(("socs", LINE5),), name="Seed", body="Body.\n", base_row=None):
    """Tick-style widening of the seed firmware: socs grow, `field: socs` rows appended (stage_boardmap/merge_socs)."""
    text = FW.format(fid="seed", name=name).replace("socs:\n- esp32-s3\n", "socs:\n" + "".join(f"- {s}\n" for s in socs))
    text = text.replace("---\n\nBody.\n", "".join(ROW.format(field=f, url=u) for f, u in rows) + "---\n\n" + body)
    if base_row:
        text = text.replace("verified: '2026-11-17'", base_row, 1)
    _write(repo, "data/firmware/seed/firmware.md", text)
    _commit(repo, "feat(jr): boardmap — seed socs")


def test_an_append_only_chip_widening_proven_by_a_live_build_file_line_is_eligible(repo):
    widen(repo)
    problems, lines = run(repo, pio=PIO)
    assert problems == [], problems                       # no recipe, yet a verified widening is something to vouch for
    assert any("data/firmware/seed/firmware.md: esp32-c6 verified live" in ln and "m5stack-nanoc6" in ln for ln in lines), lines


def test_a_widening_rides_with_a_receipted_recipe_like_the_fan_out_of_2710(repo):
    add_edge(repo)
    widen(repo)
    problems, _ = run(repo, pio=PIO, description="UHF expansion firmware for the M5Stack Cardputer-Adv")
    assert problems == [], problems


@pytest.mark.parametrize("kw, pio, why", [
    ({}, PIO.replace("m5stack-nanoc6", "m5stack-cardputer"), "names m5stack-cardputer (esp32-s3)"),   # upstream moved on
    ({"rows": (("socs", LINE5.replace("#L5", "#L4")),)}, PIO, "line 4 is not a `board =` line"),
    ({}, "", "line 5 is not a `board =` line"),                                                     # the file is gone
    ({"rows": (("socs", "https://github.com/x/other/blob/main/platformio.ini#L5"),)}, PIO, "own repository"),
    ({"socs": ("esp32-c6", "esp32-h2", "esp32-s3")}, PIO, "esp32-h2 not proven"),
    ({"socs": ("esp32-c6",)}, PIO, "a chip removed"),
    ({"name": "Seed v2"}, PIO, "fields changed: name"),
    ({"body": "Body, edited.\n"}, PIO, "body changed"),
    ({"base_row": "verified: '2026-12-11'"}, PIO, "an existing source row changed"),
    ({"rows": (("'*'", LINE5),)}, PIO, "not a socs row"),
], ids=["line-moved", "not-a-board-line", "file-gone", "other-repo", "unproven-chip", "narrowed", "other-field",
        "body", "row-rewritten", "row-not-socs"])
def test_anything_but_a_live_proven_append_only_widening_stays_e3(repo, kw, pio, why):
    widen(repo, **kw)
    problems, _ = run(repo, pio=pio)
    e3 = [p for p in problems if p.startswith("E3")]
    assert len(e3) == 1 and "data/firmware/seed/firmware.md" in e3[0] and why in e3[0], problems
    assert "E4 no recipe added: nothing receipted to vouch for" in problems


def test_an_unreadable_cited_build_file_is_no_verdict(repo):
    widen(repo)
    api, _ = fake_upstream()
    def raw(url):
        raise rg.Unreadable(f"{url}: HTTP 503")
    with pytest.raises(rg.Unreadable):
        rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=raw, raw_bytes=raw, catalog=CATALOG)


def _rewrite_seed(repo, old, new):
    p = repo / "data/firmware/seed/firmware.md"
    text = p.read_text()
    assert old in text, old
    _write(repo, "data/firmware/seed/firmware.md", text.replace(old, new, 1))
    _commit(repo, "feat(jr): boardmap — seed, edited")


def _e3_only(problems, why):
    e3 = [p for p in problems if p.startswith("E3")]
    assert len(e3) == 1 and "data/firmware/seed/firmware.md" in e3[0] and why in e3[0], problems
    assert "E4 no recipe added: nothing receipted to vouch for" in problems


def test_a_board_line_in_documentation_is_not_build_evidence(repo):
    """Lane BLOCK on #2713: a README's fenced `board = …` example is not a build configuration."""
    readme = "https://github.com/o/seed/blob/main/README.md#L5"
    widen(repo, rows=(("socs", readme),))
    api, _ = fake_upstream()
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda url: PIO,
                           raw_bytes=lambda url: PIO.encode(), catalog=CATALOG)
    _e3_only(problems, "README.md is not a file PlatformIO loads")


@pytest.mark.parametrize("old, new, why", [
    ("category: multi\n", "category: multi\nnotes: null\n", "fields changed: notes"),      # absent vs explicit null
    ("socs:\n- esp32-c6\n- esp32-s3\n", "socs: 42\n", "socs is not a list of chips"),
    ("socs:\n- esp32-c6\n- esp32-s3\n", "socs:\n- esp32-c6\n- 7\n", "socs is not a list of chips"),
], ids=["null-field-added", "socs-not-a-list", "socs-not-strings"])
def test_a_malformed_or_added_field_is_an_e3_refusal_never_a_crash(repo, old, new, why):
    widen(repo)
    _rewrite_seed(repo, old, new)
    _e3_only(run(repo, pio=PIO)[0], why)


def test_a_sources_value_that_is_not_a_list_is_an_e3_refusal(repo):
    widen(repo)
    p = repo / "data/firmware/seed/firmware.md"
    text = p.read_text()
    head, rest = text.split("sources:\n", 1)
    _rewrite_seed(repo, "sources:\n" + rest.split("---\n", 1)[0], "sources: 42\n")
    _e3_only(run(repo, pio=PIO)[0], "sources is not a list")


def test_a_board_line_in_any_file_but_the_root_build_config_is_not_build_evidence(repo):
    """Lane BLOCK on #2713 round 2: a stray docs/example.ini is not proven to take part in the build."""
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/docs/example.ini#L5"),))
    api, _ = fake_upstream()
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda url: PIO,
                           raw_bytes=lambda url: PIO.encode(), catalog=CATALOG)
    _e3_only(problems, "docs/example.ini is not a file PlatformIO loads")


def test_an_explicit_null_chip_list_on_the_base_record_is_a_refusal(repo):
    """Lane BLOCK on #2713 round 2: `socs: null` is not a list, so no widening from it is verified."""
    _git(repo, "checkout", "-q", "main")
    _rewrite_seed(repo, "socs:\n- esp32-s3\n", "socs: null\n")
    _git(repo, "checkout", "-q", BRANCH)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "main", "-m", "sync")
    _rewrite_seed(repo, "socs: null\n", "socs:\n- esp32-c6\n")
    p = repo / "data/firmware/seed/firmware.md"
    _rewrite_seed(repo, "---\n\nBody.\n", ROW.format(field="socs", url=LINE5) + "---\n\nBody.\n")
    _e3_only(run(repo, pio=PIO)[0], "socs is not a list of chips")


def test_a_field_whose_yaml_type_changes_is_changed(repo):
    """Lane BLOCK on #2713 round 2: `revision: 1` to `revision: true` is a change though 1 == True in Python."""
    _git(repo, "checkout", "-q", "main")
    _rewrite_seed(repo, "category: multi\n", "category: multi\nrevision: 1\n")
    _git(repo, "checkout", "-q", BRANCH)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", "main", "-m", "sync")
    widen(repo)                                     # widen() writes the record afresh: put the field back, retyped
    _rewrite_seed(repo, "category: multi\n", "category: multi\nrevision: true\n")
    _e3_only(run(repo, pio=PIO)[0], "fields changed: revision")


# --- a file PlatformIO loads through extra_configs is build configuration; PlatformIO itself decides (2026-12-12) --
# The upstream at one commit: GitHub's API (the repo, the branch's commit, the tree) and the raw files. E3 runs the
# pinned PlatformIO (jr/requirements-claims.txt) on a hermetic copy of the tree, as the receipt-guard job does.

BLOB = "https://github.com/o/seed/blob/main/"
SUB_PATH = "boards/nanoc6/nanoc6.ini"
SUB = BLOB + SUB_PATH + "#L2"
SUB_INI = "[env:nanoc6]\nboard = m5stack-nanoc6\n"
INCLUDES = "[platformio]\nextra_configs =\n\tboards/*.ini\n\tboards/*/*.ini\n\n[env]\nframework = arduino\n"


def world(files: dict, branch="main", sha=SHA, tree=None):
    """(api, raw_bytes, calls) for an upstream whose `branch` names `sha` and whose tree holds `files` (path: text)."""
    calls = []
    def api(path):
        calls.append(("api", path))
        if path == "repos/o/seed":
            return {"default_branch": branch, "id": 7, "full_name": "o/seed"}
        if path == f"repos/o/seed/commits/{rg.quote(branch, safe='')}":
            return {"sha": sha}
        if path == f"repos/o/seed/git/trees/{sha}?recursive=1":
            return tree if tree is not None else _tree(files)
        return None
    def raw_bytes(url):
        calls.append(("raw", url))
        for p, text in files.items():
            if url == f"https://raw.githubusercontent.com/o/seed/{sha}/{rg.quote(p, safe='/')}":
                return text.encode("utf-8")
        return None
    return api, raw_bytes, calls


def e3(repo, rows, files, **kw):
    widen(repo, rows=tuple(("socs", u) for u in rows))
    api, raw_bytes, calls = world(files, **kw)
    problems, lines = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda url: None,
                               raw_bytes=raw_bytes, catalog=CATALOG)
    return problems, lines, calls


def test_a_board_line_in_a_file_the_root_extra_configs_includes_is_build_evidence(repo):
    problems, lines, _ = e3(repo, [SUB], {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    assert problems == [], problems
    assert any("esp32-c6 verified live" in ln and "boards/nanoc6/nanoc6.ini#L2" in ln and "PlatformIO env nanoc6" in ln
               for ln in lines), lines


@pytest.mark.parametrize("root, extra", [
    ("[env]\nframework = arduino\n", {}),                                     # no extra_configs: nothing included
    ("[platformio]\nextra_configs = boards/*.ini\n", {}),                     # a `*` is one name, not a directory chain
    ("[platformio]\nextra_configs = boards/*/*.ini boards/*.ini\n", {}),      # one line, no ", ": ONE pattern
    ("[platformio]\nextra_configs = boards/*/*.ini\n", {"boards/.hidden/x.ini": SUB_INI}),   # glob's hidden rule
], ids=["no-include", "star-is-one-name", "space-is-not-a-separator", "control"])
def test_a_file_platformio_does_not_load_is_not_build_evidence(repo, root, extra):
    files = {"platformio.ini": root, SUB_PATH: SUB_INI, **extra}
    problems, _, _ = e3(repo, [SUB], files)
    if extra:                                                                  # the control: the include does load it
        assert problems == [], problems
    else:
        _e3_only(problems, "boards/nanoc6/nanoc6.ini is not a file PlatformIO loads")


def test_a_file_in_a_hidden_directory_is_not_loaded_by_a_wildcard(repo):
    cited = BLOB + "boards/.archive/old.ini#L2"
    problems, _, _ = e3(repo, [cited], {"platformio.ini": "[platformio]\nextra_configs = boards/*/*.ini\n",
                                         "boards/.archive/old.ini": SUB_INI})
    _e3_only(problems, "boards/.archive/old.ini is not a file PlatformIO loads")


def test_a_recursive_include_is_followed_the_way_platformio_follows_it(repo):
    cited = BLOB + "boards/m5/nanoc6/nanoc6.ini#L2"
    problems, _, _ = e3(repo, [cited], {"platformio.ini": "[platformio]\nextra_configs = boards/**/*.ini\n",
                                         "boards/m5/nanoc6/nanoc6.ini": SUB_INI})
    assert problems == [], problems


def test_documentation_is_never_build_evidence_even_under_a_catch_all_glob(repo):
    """`extra_configs = *` makes PlatformIO read README.md as a config; its real content was never copied, so the
    whole build config is refused, never judged on a placeholder."""
    cited = BLOB + "README.md#L2"
    problems, _, _ = e3(repo, [cited], {"platformio.ini": "[platformio]\nextra_configs = *\n", "README.md": SUB_INI})
    _e3_only(problems, "PlatformIO loads README.md, which is not a config file")


def test_a_non_ini_file_an_include_reaches_refuses_the_whole_config(repo):
    """`boards/*` reaches boards/override.cfg, which may set the env's board again: PlatformIO loads it, the copy holds
    only its placeholder, so no line of that config is proof."""
    files = {"platformio.ini": "[platformio]\nextra_configs = boards/*\n", "boards/nanoc6.ini": SUB_INI,
             "boards/override.cfg": "[env:nanoc6]\nboard = m5stack-cardputer\n"}
    problems, _, _ = e3(repo, [BLOB + "boards/nanoc6.ini#L2"], files)
    _e3_only(problems, "PlatformIO loads boards/override.cfg, which is not a config file")


# --- lane BLOCK on #2731: one commit for every read, and the repository path, not its URL spelling -------------

def test_a_widening_is_read_at_one_resolved_commit_never_through_the_moving_branch(repo):
    problems, _, calls = e3(repo, [SUB], {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    assert problems == [], problems
    raws = [u for k, u in calls if k == "raw"]
    assert raws and all(f"/o/seed/{SHA}/" in u for u in raws), raws
    assert [u for k, u in calls if k == "api" and "/commits/" in u] == ["repos/o/seed/commits/main"]


def test_a_ref_that_resolves_to_no_commit_is_a_refusal(repo):
    widen(repo, rows=(("socs", SUB),))
    api0, raw_bytes, _ = world({"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    api = lambda path: None if "/commits/" in path else api0(path)
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda u: None,
                           raw_bytes=raw_bytes, catalog=CATALOG)
    _e3_only(problems, "o/seed@main resolves to no commit")


def test_an_included_file_cited_by_its_url_spelling_is_matched_by_its_repository_path(repo):
    problems, lines, calls = e3(repo, [BLOB + "boards/nano%2Busb.ini#L2"],
                                {"platformio.ini": "[platformio]\nextra_configs = boards/nano+usb.ini\n",
                                 "boards/nano+usb.ini": SUB_INI})
    assert problems == [], problems
    assert any("esp32-c6 verified live" in ln and "boards/nano+usb.ini#L2" in ln for ln in lines), lines


# --- lane BLOCK on #2731 rounds 2 and 11: every check of the link itself before ANY fetch -------------------------

@pytest.mark.parametrize("cited", ["boards/../x.ini", "boards/%2E%2E/x.ini", "boards/./x.ini", "boards//x.ini",
                                   "boards/dev%00.ini"],
                         ids=["dotdot", "encoded-dotdot", "dot", "empty-component", "nul"])
def test_a_noncanonical_cited_path_is_refused_before_any_fetch(repo, cited):
    problems, _, calls = e3(repo, [BLOB + cited + "#L2"], {"platformio.ini": INCLUDES})
    why = "holds a control character" if "%00" in cited else "is not a canonical repository path"
    _e3_only(problems, why)
    assert calls == [], calls                                           # neither the API nor a raw file was asked


def test_one_repository_spelled_two_ways_is_one_identity_and_one_commit(repo):
    problems, _, calls = e3(repo, [SUB, "https://github.com/O/Seed/blob/main/platformio.ini#L10"],
                            {"platformio.ini": INCLUDES.replace("framework = arduino\n", "framework = arduino\n\n[env:c]\nboard = m5stack-nanoc6\n"),
                             SUB_PATH: SUB_INI})
    assert problems == [], problems
    assert len([u for k, u in calls if k == "api" and "/commits/" in u]) == 1


def test_a_cited_path_that_is_not_utf_8_is_refused_never_decoded_lossily(repo):
    problems, _, calls = e3(repo, [BLOB + "boards/%FF.ini#L2"], {"platformio.ini": INCLUDES})
    _e3_only(problems, "does not name a UTF-8 repository path")
    assert calls == []


def test_a_widening_citing_two_refs_is_refused_one_commit_must_prove_it_all(repo):
    problems, _, _ = e3(repo, [SUB, "https://github.com/o/seed/blob/dev/boards/nanoc6/nanoc6.ini#L2"],
                        {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    _e3_only(problems, "does not cite the default branch main")


def test_a_default_branch_with_a_slash_is_read_whole(repo):
    cited = "https://github.com/o/seed/blob/release/v1/boards/nanoc6/nanoc6.ini#L2"
    problems, _, calls = e3(repo, [cited], {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI}, branch="release/v1")
    assert problems == [], problems
    assert ("api", "repos/o/seed/commits/release%2Fv1") in calls


def test_a_citation_with_a_query_string_is_refused_never_read_as_a_path(repo):
    url = BLOB + "boards/dev?old.ini#L2"
    problems, _, _ = e3(repo, [url], {"platformio.ini": "[platformio]\nextra_configs = boards/*.ini\n",
                                      "boards/dev?old.ini": SUB_INI})
    _e3_only(problems, f"{url} is not a line of the firmware's own repository")


def test_a_question_mark_in_a_file_name_is_cited_encoded_and_read_by_its_path(repo):
    problems, lines, calls = e3(repo, [BLOB + "boards/dev%3Fold.ini#L2"],
                                {"platformio.ini": "[platformio]\nextra_configs = boards/*.ini\n",
                                 "boards/dev?old.ini": SUB_INI})
    assert problems == [], problems
    assert ("raw", f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/dev%3Fold.ini") in calls


@pytest.mark.parametrize("anchor", ["L\u0662", "L\uff12", "L0", "L02", "L2x", "l2"],
                         ids=["arabic-indic-digit", "fullwidth-digit", "zero", "leading-zero", "trailing-text", "lowercase"])
def test_a_line_anchor_github_does_not_select_is_refused_before_any_fetch(repo, anchor):
    """GitHub selects a line by `#L<n>`, `n` ASCII digits with no leading zero; Python's `\\d` also takes `\u0662`
    and `int` reads it as 2, so the receipt would name a line the link does not select (lane BLOCK on #2731 round 13)."""
    problems, _, calls = e3(repo, [BLOB + SUB_PATH + "#" + anchor], {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    _e3_only(problems, "is not a line of the firmware's own repository")
    assert calls == [], calls


def test_a_citation_naming_no_file_after_its_ref_is_refused_before_any_fetch(repo):
    """`blob/main#L2` cannot be split into a ref and a file, so no fetch can prove it (lane BLOCK on #2731 round 13)."""
    problems, _, calls = e3(repo, ["https://github.com/o/seed/blob/main#L2"], {"platformio.ini": INCLUDES})
    _e3_only(problems, "names no file after its ref")
    assert calls == [], calls


@pytest.mark.parametrize("cited", ["main%2Fboards/nanoc6/nanoc6.ini", "main/boards%2fnanoc6/nanoc6.ini", "main%2Fplatformio.ini"],
                         ids=["ref-separator", "lowercase-in-path", "no-literal-separator"])
def test_a_path_separator_spelled_percent_2f_is_refused_before_any_fetch(repo, cited):
    """A git path component never holds `/`, so `%2F` is only a second spelling of a separator, and which ref and file
    GitHub opens for it is GitHub's guess, not the guard's (lane BLOCK on #2731 round 13, same class)."""
    problems, _, calls = e3(repo, ["https://github.com/o/seed/blob/" + cited + "#L2"],
                            {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    _e3_only(problems, "spells a path separator as %2F")
    assert calls == [], calls


@pytest.mark.parametrize("spelled", ["nano\\tc6.ini", "nano\\nc6.ini", "nano\\rc6.ini", "nano%09c6.ini",
                                     "nano%0Ac6.ini", "nano%7Fc6.ini"],
                         ids=["tab", "line-feed", "carriage-return", "encoded-tab", "encoded-line-feed", "encoded-delete"])
def test_a_control_character_in_a_citation_is_refused_before_any_fetch(repo, spelled):
    """A browser drops a literal tab or line break from a link (`boards/nano<TAB>c6.ini` opens `boards/nanoc6.ini`),
    so the file the guard reads would not be the one the link opens (lane BLOCK on #2731 round 10)."""
    problems, _, calls = e3(repo, [f'"{BLOB}boards/{spelled}#L2"'], {"platformio.ini": INCLUDES})
    _e3_only(problems, "holds a control character")
    assert calls == []


# --- lane BLOCKs on #2731 rounds 10 and 11: the cited line must be the board PlatformIO resolves -----------------

def test_a_board_line_another_loaded_file_supersedes_is_refused(repo):
    """Round 11: base.ini then final.ini both set [env:demo] board; PlatformIO builds final.ini's. Neither line is
    proof: the superseded one names a board the env does not build, and a board set by two files is the host's."""
    files = {"platformio.ini": "[platformio]\nextra_configs =\n  boards/base.ini\n  boards/final.ini\n",
             "boards/base.ini": "[env:demo]\nboard = m5stack-nanoc6\n",
             "boards/final.ini": "[env:demo]\nboard = m5stack-cardputer\n"}
    problems, _, _ = e3(repo, [BLOB + "boards/base.ini#L2"], files)
    _e3_only(problems, "boards/base.ini line 2 `board = m5stack-nanoc6` is not the board PlatformIO resolves for any env")


def test_a_root_board_line_an_included_file_overrides_is_refused(repo):
    """Round 10: the root's [env:demo] board is overridden by boards/demo/override.ini (reached by `**`)."""
    files = {"platformio.ini": "[platformio]\nextra_configs = boards/**/*.ini\n\n[env:demo]\nboard = m5stack-nanoc6\n",
             "boards/demo/override.ini": "[env:demo]\nboard = m5stack-cardputer\n"}
    problems, _, _ = e3(repo, [BLOB + "platformio.ini#L5"], files)
    _e3_only(problems, "platformio.ini line 5 `board = m5stack-nanoc6` is not the board PlatformIO resolves for any env")


def test_an_env_board_overrides_its_base_section(repo):
    """[env:demo] sets its own board; [base]'s line, which [env:demo] extends, is superseded."""
    files = {"platformio.ini": "[base]\nboard = m5stack-nanoc6\n\n[env:demo]\nextends = base\nboard = m5stack-cardputer\n"}
    problems, _, _ = e3(repo, [BLOB + "platformio.ini#L2"], files)
    _e3_only(problems, "is not the board PlatformIO resolves for any env")


def test_a_base_section_board_every_env_inherits_is_proof(repo):
    """Bruce's layout: [CYD_base] board = esp32, the envs extend it (measured on BruceEvolution 4ec6085f)."""
    files = {"platformio.ini": INCLUDES,
             "boards/nanoc6/nanoc6.ini": "[nanoc6_base]\nboard = m5stack-nanoc6\n\n[env:nanoc6]\nextends = nanoc6_base\n"}
    problems, lines, _ = e3(repo, [SUB], files)
    assert problems == [], problems


def test_a_continuation_line_that_reads_like_a_board_is_not_one(repo):
    files = {"platformio.ini": "[env:demo]\nboard = m5stack-cardputer\nbuild_flags =\n  board = m5stack-nanoc6\n"}
    problems, _, _ = e3(repo, [BLOB + "platformio.ini#L4"], files)
    _e3_only(problems, "is not the board PlatformIO resolves for any env")


@pytest.mark.parametrize("root, why", [
    ("[paths]\ndir = boards\n\n[platformio]\nextra_configs = ${paths.dir}/*/*.ini\n", "refused whole: [platformio] extra_configs"),
    ("[platformio]\nextra_configs = ../shared/*.ini\n", "refused whole: [platformio] extra_configs = ../shared/*.ini"),
    ("[platformio]\nextra_configs = ~/boards/*.ini\n", "refused whole: [platformio] extra_configs resolves to"),
], ids=["interpolated", "climbing", "home"])
def test_an_include_list_that_is_not_a_fact_of_the_commit_refuses_the_whole_config(repo, root, why):
    """Round 11: `${paths.dir}` is PlatformIO's interpolation, `..` and `~` leave the tree: claims_pio refuses each."""
    problems, _, _ = e3(repo, [SUB], {"platformio.ini": root, SUB_PATH: SUB_INI})
    _e3_only(problems, why)


def test_a_lone_carriage_return_refuses_the_whole_config(repo):
    files = {"platformio.ini": INCLUDES, SUB_PATH: "[env:nanoc6]\r[env:other]\nboard = m5stack-nanoc6\n"}
    problems, _, _ = e3(repo, [SUB], files)
    _e3_only(problems, "has a lone carriage return")


def test_a_symlink_in_the_tree_refuses_the_whole_config(repo):
    files = {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI}
    tree = _tree(files)
    tree["tree"].append({"path": "boards/link.ini", "type": "blob", "mode": "120000", "sha": "c" * 40})
    problems, _, _ = e3(repo, [SUB], files, tree=tree)
    _e3_only(problems, "cannot be read whole")


def _with_gitlink(files, path):
    tree = _tree(files)
    tree["tree"].append({"path": path, "type": "commit", "mode": "160000", "sha": "d" * 40})
    return tree


def test_a_submodule_an_extra_configs_pattern_reaches_refuses_the_whole_config(repo):
    """A recursive checkout also loads the submodule's `boards/vendor/nanoc6.ini`, which may set env nanoc6's board
    again; the commit's tree holds only its pin, so the guard never read it (lane BLOCK on #2731 round 14)."""
    files = {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI}
    problems, _, _ = e3(repo, [SUB], files, tree=_with_gitlink(files, "boards/vendor"))
    _e3_only(problems, "can reach the submodule boards/vendor, whose files the commit does not hold")


def test_a_submodule_no_extra_configs_pattern_reaches_is_not_build_config(repo):
    """BruceEvolution's seven submodules are all under lib/, which `boards/*.ini` and `boards/*/*.ini` never reach."""
    files = {"platformio.ini": INCLUDES, SUB_PATH: SUB_INI}
    problems, lines, _ = e3(repo, [SUB], files, tree=_with_gitlink(files, "lib/SensorLib"))
    assert problems == [], problems
    assert any("esp32-c6 verified live" in ln for ln in lines), lines


def test_a_recursive_pattern_reaches_every_submodule(repo):
    files = {"platformio.ini": "[platformio]\nextra_configs = **/*.ini\n", SUB_PATH: SUB_INI}
    problems, _, _ = e3(repo, [SUB], files, tree=_with_gitlink(files, "lib/SensorLib"))
    _e3_only(problems, "can reach the submodule lib/SensorLib")


@pytest.mark.parametrize("pattern,path,reaches", [
    ("boards/*/*.ini", "boards/vendor", True), ("boards/*/*.ini", "lib/SensorLib", False),
    ("boards/*.ini", "boards", True), ("boards/*.ini", "boards/vendor", True), ("**/*.ini", "lib/a/b", True),
    ("./boards/*/*.ini", "boards/vendor", True), ("boards//*/*.ini", "boards/vendor", True),
    ("BOARDS/*/*.ini", "boards/vendor", True), ("boards/[ab]*/*.ini", "boards/vendor", True),
    ("boards/[!A-Z]*/*.ini", "boards/vendor", True), ("boards/[!V]endor/*.ini", "boards/vendor", True),
    ("boards/*/*.ini", "boards/.hidden", True), ("boards/v*/x/*.ini", "boards/vendor", True),
    ("extra.ini", "extra.ini", True), ("extra.ini", "lib", False), ("boards/nanoc6/*.ini", "boards/vendor", False),
    ("[lb]*/x.ini", "lib/SensorLib", True), ("lib?/x.ini", "lib/SensorLib", True)],
    ids=["two-level", "other-tree", "whole-dir-is-a-submodule", "a-glob-in-the-last-component-reaches-below",
         "recursive", "dot-prefix", "doubled-slash", "case-folded-literal", "character-class", "negated-range",
         "negated-literal", "hidden", "deeper-pattern", "the-file-itself", "unrelated", "literal-prefix-differs",
         "glob-in-the-first-component", "question-mark"])
def test_reach_over_approximates_glob(pattern, path, reaches):
    """A refusal on doubt: only a pattern's literal leading components, case folded, can rule a path out; from its
    first glob character on it reaches everything, so no fnmatch rule (classes, negation, hidden names) can be
    modelled wrong (lane BLOCK on #2731 round 15: lowercasing turned `[!A-Z]` into `[!a-z]`)."""
    assert rg._reaches(pattern, path) is reaches


def test_without_platformio_there_is_no_verdict(repo, monkeypatch):
    widen(repo, rows=(("socs", SUB),))
    api, raw_bytes, _ = world({"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    real = rg.importlib.util.find_spec
    monkeypatch.setattr(rg.importlib.util, "find_spec", lambda name, *a: None if name == "platformio" else real(name, *a))
    with pytest.raises(rg.Unreadable, match="PlatformIO is not installed"):
        rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda u: None, raw_bytes=raw_bytes,
                 catalog=CATALOG)


# --- lane BLOCK on #2731 round 12: any option two files set picks the board by glob order; a probe timeout --------

def test_an_env_whose_extends_two_files_set_is_refused(repo):
    """boards/a.ini and boards/b.ini both set [env:demo] extends; the file read last picks the base, so the board. The
    probe holds for the winning base and no `board` has two owners: the order rule over every option refuses it."""
    root = ("[platformio]\nextra_configs =\n  boards/a.ini\n  boards/b.ini\n\n"
            "[base_c6]\nboard = m5stack-nanoc6\n\n[base_s3]\nboard = m5stack-cardputer\n")
    files = {"platformio.ini": root, "boards/a.ini": "[env:demo]\nextends = base_s3\n",
             "boards/b.ini": "[env:demo]\nextends = base_c6\n"}
    problems, _, _ = e3(repo, [BLOB + "platformio.ini#L7"], files)
    _e3_only(problems, "platformio.ini line 7 `board = m5stack-nanoc6` is not the board PlatformIO resolves for any env")


def test_a_platformio_option_two_loaded_files_set_refuses_the_whole_config(repo):
    files = {"platformio.ini": INCLUDES, SUB_PATH: "[platformio]\nextra_configs = more/*.ini\n\n" + SUB_INI}
    problems, _, _ = e3(repo, [BLOB + SUB_PATH + "#L5"], files)
    _e3_only(problems, "refused whole: [platformio] extra_configs in ['boards/nanoc6/nanoc6.ini', 'platformio.ini']")


def test_a_probe_that_times_out_is_no_verdict(repo, monkeypatch):
    widen(repo, rows=(("socs", SUB),))
    api, raw_bytes, _ = world({"platformio.ini": INCLUDES, SUB_PATH: SUB_INI})
    real, seen = rg.claims_pio.resolve_project, []
    def resolve(project, *a, **k):
        seen.append(project)
        if len(seen) > 1:                                    # the first resolution answers, the probe does not
            raise rg.subprocess.TimeoutExpired("platformio", 120)
        return real(project, *a, **k)
    monkeypatch.setattr(rg.claims_pio, "resolve_project", resolve)
    with pytest.raises(rg.Unreadable, match="did not answer"):
        rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda u: None, raw_bytes=raw_bytes,
                 catalog=CATALOG)


@pytest.mark.parametrize("environ, have, skips", [({}, False, True), ({"CI": ""}, False, False),
                                                  ({"CI": "true"}, False, False), ({}, True, False)])
def test_only_a_host_with_no_ci_variable_and_no_platformio_skips(environ, have, skips):
    assert _host_skips_platformio(environ, have) is skips
