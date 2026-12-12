"""scripts/receipt_guard.py — a tick PR is mergeable on its evidence receipts alone only when every added
recipe's PASS receipt holds again on the live upstream. Throwaway git repos, fake GitHub answers."""
from __future__ import annotations

import base64
import json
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


SHA = "a" * 40          # what the fake upstream resolves every branch ref to (a widening is read at one commit)


def fake_upstream(description="", readme="", pio="", assets=()):
    def api(path):
        if "/commits/" in path:
            return {"sha": SHA}
        if path.endswith("/readme"):
            return {"content": base64.b64encode(readme.encode()).decode()}
        if "/releases" in path:
            return [{"assets": [{"name": a} for a in assets]}]
        return {"description": description, "default_branch": "main"}
    def raw(url):
        return pio if url.endswith("platformio.ini") else None
    return api, raw


def run(repo, **upstream):
    api, raw = fake_upstream(**upstream)
    return rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=raw, catalog=CATALOG)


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
        rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=raw, catalog=CATALOG)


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
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda url: PIO, catalog=CATALOG)
    _e3_only(problems, "README.md is neither the root platformio.ini nor a file its extra_configs includes")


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
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda url: PIO, catalog=CATALOG)
    _e3_only(problems, "docs/example.ini is neither the root platformio.ini nor a file its extra_configs includes")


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


# --- a file the root platformio.ini includes through extra_configs is build configuration (2026-12-12) ----------
# Tick PR #2730 widened bruceevolution (esp32, esp32-c5, esp32-c6) citing boards/CYD-2432S028/CYD-2432S028.ini#L13
# and two more per-board files; the upstream's root platformio.ini has `extra_configs = boards/*.ini boards/*/*.ini`,
# PlatformIO merges those files into the project, and jr/derive.py read them that way. The guard refused all three
# ("not the repository's root platformio.ini"), so the PR could only wait for its 72 h timeout and come back.

ROOT_URL = f"https://raw.githubusercontent.com/o/seed/{SHA}/platformio.ini"
SUB = "https://github.com/o/seed/blob/main/boards/nanoc6/nanoc6.ini#L2"
SUB_RAW = f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/nanoc6/nanoc6.ini"
SUB_INI = "[env:nanoc6]\nboard = m5stack-nanoc6\n"


def _upstream(root: str, files: dict | None = None):
    texts = {ROOT_URL: root, **(files or {})}
    return lambda url: texts.get(url)


def test_a_board_line_in_a_file_the_root_extra_configs_includes_is_build_evidence(repo):
    widen(repo, rows=(("socs", SUB),))
    api, _ = fake_upstream()
    root = "[platformio]\nextra_configs =\n\tboards/*.ini\n\tboards/*/*.ini\n\n[env]\nframework = arduino\n"
    problems, lines = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                               raw=_upstream(root, {SUB_RAW: SUB_INI}), catalog=CATALOG)
    assert problems == [], problems
    assert any("esp32-c6 verified live" in ln and "boards/nanoc6/nanoc6.ini#L2" in ln for ln in lines), lines


@pytest.mark.parametrize("root", [
    "[env:cardputer]\nboard = m5stack-cardputer\n",                                  # no extra_configs at all
    "[platformio]\nextra_configs = variants/*.ini\n",                               # a glob that does not match
    "[platformio]\nextra_configs = boards/*.ini\n",                                 # `*` never crosses `/`
    None,                                                                             # no root platformio.ini (404)
], ids=["no-extra-configs", "other-glob", "star-does-not-cross-slash", "no-root-file"])
def test_an_ini_the_root_does_not_include_is_still_not_build_evidence(repo, root):
    widen(repo, rows=(("socs", SUB),))
    api, _ = fake_upstream()
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream(root, {SUB_RAW: SUB_INI}), catalog=CATALOG)
    _e3_only(problems, "boards/nanoc6/nanoc6.ini is neither the root platformio.ini nor a file its extra_configs includes")


def test_documentation_is_never_build_evidence_even_under_a_catch_all_glob(repo):
    readme = "https://github.com/o/seed/blob/main/README.md#L2"
    widen(repo, rows=(("socs", readme),))
    api, _ = fake_upstream()
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream("[platformio]\nextra_configs = *\n",
                                         {f"https://raw.githubusercontent.com/o/seed/{SHA}/README.md": SUB_INI}),
                           catalog=CATALOG)
    _e3_only(problems, "README.md is neither the root platformio.ini nor a file its extra_configs includes")


# --- lane BLOCK on #2731: one commit for every read, and the repository path, not its URL spelling -------------

def test_a_widening_is_read_at_one_resolved_commit_never_through_the_moving_branch(repo):
    """The root's include list and the cited file are read at the commit the ref resolves to once: if the branch moved
    between two reads, an include from one revision and a board line from another could verify a chip neither has."""
    widen(repo, rows=(("socs", SUB),))
    api, _ = fake_upstream()
    good_root = "[platformio]\nextra_configs = boards/*/*.ini\n"
    texts = {ROOT_URL: "[env]\nframework = arduino\n", SUB_RAW: SUB_INI,                       # the commit: no include
             "https://raw.githubusercontent.com/o/seed/main/platformio.ini": good_root,           # the branch, a read later
             "https://raw.githubusercontent.com/o/seed/main/boards/nanoc6/nanoc6.ini": SUB_INI}
    seen = []
    def raw(url):
        seen.append(url)
        return texts.get(url)
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=raw, catalog=CATALOG)
    _e3_only(problems, "boards/nanoc6/nanoc6.ini is neither the root platformio.ini nor a file its extra_configs includes")
    widening = [u for u in seen if "/o/seed/" in u]
    assert widening and all(f"/o/seed/{SHA}/" in u for u in widening), seen


def test_a_ref_that_resolves_to_no_commit_is_a_refusal(repo):
    widen(repo, rows=(("socs", SUB),))
    api, _ = fake_upstream()
    gone = lambda path: None if "/commits/" in path else api(path)      # noqa: E731
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=gone,
                           raw=_upstream("[platformio]\nextra_configs = boards/*/*.ini\n", {SUB_RAW: SUB_INI}), catalog=CATALOG)
    _e3_only(problems, "o/seed@main resolves to no commit")


def test_an_included_file_cited_by_its_url_spelling_is_matched_by_its_repository_path(repo):
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/boards/nano%2Busb.ini#L2"),))
    api, _ = fake_upstream()
    problems, lines = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                               raw=_upstream("[platformio]\nextra_configs = boards/nano+usb.ini\n",
                                             {f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/nano%2Busb.ini": SUB_INI}),
                               catalog=CATALOG)
    assert problems == [], problems
    assert any("esp32-c6 verified live" in ln and "boards/nano+usb.ini#L2" in ln for ln in lines), lines


# --- lane BLOCK on #2731 round 2: canonical paths, one repository identity, strict decoding ----------------------

@pytest.mark.parametrize("cited", ["boards/../x.ini", "boards/%2E%2E/x.ini", "boards/./x.ini", "boards//x.ini",
                                   "boards/dev%00.ini"],
                         ids=["dotdot", "encoded-dotdot", "dot", "empty-component", "nul"])
def test_a_noncanonical_cited_path_is_refused_before_any_glob_or_fetch(repo, cited):
    widen(repo, rows=(("socs", f"https://github.com/o/seed/blob/main/{cited}#L2"),))
    api, _ = fake_upstream()
    seen = []
    def raw(url):
        seen.append(url)
        return "[platformio]\nextra_configs = boards/*/*.ini boards/*.ini\n" if url == ROOT_URL else SUB_INI
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=raw, catalog=CATALOG)
    e3 = [p for p in problems if p.startswith("E3")]
    why = "holds a control character" if "%00" in cited else "is not a canonical repository path"   # NUL: round 10
    assert len(e3) == 1 and why in e3[0], problems
    assert not [u for u in seen if "/o/seed/" in u], seen                 # refused before any read of the widening


def test_one_repository_spelled_two_ways_is_one_identity_and_one_commit(repo):
    """Rows citing o/seed and O/Seed name one repository: one commit lookup, every read at that commit."""
    widen(repo, socs=("esp32-c6", "esp32-s3", "esp32"),
          rows=(("socs", SUB), ("socs", "https://github.com/O/Seed/blob/main/boards/devkit/devkit.ini#L2")))
    api0, _ = fake_upstream()
    lookups = []
    def api(path):
        if "/commits/" in path:
            lookups.append(path)
        return api0(path)
    root = "[platformio]\nextra_configs = boards/*/*.ini\n"
    files = {SUB_RAW: SUB_INI,
             f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/devkit/devkit.ini": "[env:devkit]\nboard = esp32\n"}
    problems, lines = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=_upstream(root, files), catalog=CATALOG)
    assert problems == [], problems
    assert len(lookups) == 1, lookups
    assert any("esp32 verified live" in ln for ln in lines) and any("esp32-c6 verified live" in ln for ln in lines), lines


def test_a_cited_path_that_is_not_utf_8_is_refused_never_decoded_lossily(repo):
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/boards/caf%FF.ini#L2"),))
    api, _ = fake_upstream()
    texts = {ROOT_URL: "[platformio]\nextra_configs = boards/*.ini\n",
             f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/caf%EF%BF%BD.ini": SUB_INI}
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=lambda u: texts.get(u), catalog=CATALOG)
    e3 = [p for p in problems if p.startswith("E3")]
    assert len(e3) == 1 and "does not name a UTF-8 repository path" in e3[0], problems


# --- lane BLOCK on #2731 round 3: one commit for the whole widening, and no hidden directory ----------------------

def test_a_widening_citing_two_refs_is_refused_one_commit_must_prove_it_all(repo):
    widen(repo, socs=("esp32-c6", "esp32-s3", "esp32"),
          rows=(("socs", SUB), ("socs", "https://github.com/o/seed/blob/v1.0/boards/devkit/devkit.ini#L2")))
    api, _ = fake_upstream()
    root = "[platformio]\nextra_configs = boards/*/*.ini\n"
    files = {SUB_RAW: SUB_INI, f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/devkit/devkit.ini": "[env:devkit]\nboard = esp32\n"}
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=_upstream(root, files), catalog=CATALOG)
    e3 = [p for p in problems if p.startswith("E3")]
    assert len(e3) == 1 and "does not cite the default branch main" in e3[0], problems


def test_a_file_in_a_hidden_directory_is_not_included_by_a_wildcard(repo):
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/boards/.archive/old.ini#L2"),))
    api, _ = fake_upstream()
    files = {f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/.archive/old.ini": SUB_INI}
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream("[platformio]\nextra_configs = boards/*/*.ini\n", files), catalog=CATALOG)
    _e3_only(problems, "boards/.archive/old.ini is neither the root platformio.ini nor a file its extra_configs includes")


# --- lane BLOCK on #2731 round 4: the include check is glob's, component by component -----------------------------

@pytest.mark.parametrize("include,cited,included", [
    ("boards/*/*.ini", "boards/a/dev.ini", True),             # the supported form: names and single-`*` components
    ("*_env.ini", "esp32_env.ini", True),
    ("custom_*.ini", "custom_.ini", True),
    ("user_setups/esp32/_esp32.ini", "user_setups/esp32/_esp32.ini", True),
    ("boards/*.ini", "boards/sub/dev.ini", False),           # a `*` is one name, never a directory chain
    ("boards/*/*.ini", "boards/.archive/old.ini", False),    # never a hidden name
    # outside the form: the build config cannot be read whole, so no row of the firmware passes (None)
    ("boards/**.ini", "boards/archive/old.ini", None), ("boards/**.ini", "boards/old.ini", None),
    ("boards/[ab].ini", "boards/a.ini", None), ("boards/[ab].ini", "boards/[ab].ini", None),
    ("boards/./*.ini", "boards/dev.ini", None), ("boards/*/**", "boards/a/dev.ini", None),
    ("boards/*.ini/.", "boards/dev.ini", None), ("~boards/*.ini", "~boards/dev.ini", None),
    ("x/../boards/*.ini", "boards/dev.ini", None),
], ids=["two-stars-form", "env-suffix", "empty-star", "literal-path", "star-one-name", "hidden",
        "starstar-in-name-no-cross", "starstar-in-name", "class-member", "class-literal", "dot-component",
        "trailing-starstar", "terminal-dot", "tilde", "climb"])
def test_the_include_check_accepts_only_the_supported_form(repo, include, cited, included):
    widen(repo, rows=(("socs", f"https://github.com/o/seed/blob/main/{cited}#L2"),))
    api, _ = fake_upstream()
    files = {f"https://raw.githubusercontent.com/o/seed/{SHA}/{rg.quote(cited, safe='/')}": SUB_INI}
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream(f"[platformio]\nextra_configs = {include}\n", files), catalog=CATALOG)
    if included:
        assert problems == [], problems
    elif included is None:
        _e3_only(problems, f"extra_configs entry {include!r} is outside the supported form: the build config cannot be read whole")
    else:
        _e3_only(problems, f"{cited} is neither the root platformio.ini nor a file its extra_configs includes")


def test_a_default_branch_with_a_slash_is_read_whole(repo):
    """The producer cites the repository's default branch; the guard reads it as a whole prefix, so `release/v1` is
    one ref, never `release` (lane BLOCK on #2731 round 7)."""
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/release/v1/boards/nanoc6/nanoc6.ini#L2"),))
    api0, _ = fake_upstream()
    asked = []
    def api(path):
        if path == "repos/o/seed":
            return {"description": "", "default_branch": "release/v1"}
        if "/commits/" in path:
            asked.append(path)
        return api0(path)
    problems, lines = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                               raw=_upstream("[platformio]\nextra_configs = boards/*/*.ini\n", {SUB_RAW: SUB_INI}),
                               catalog=CATALOG)
    assert problems == [], problems
    assert asked == ["repos/o/seed/commits/release%2Fv1"], asked
    assert any("esp32-c6 verified live" in ln for ln in lines), lines


# --- lane BLOCK on #2731 round 8: a query string is never part of the cited path ---------------------------------

def test_a_citation_with_a_query_string_is_refused_never_read_as_a_path(repo):
    """`/blob/main/boards/dev?old.ini#L2` links `boards/dev` with query `old.ini`; reading the whole string as a path
    would verify a file the link does not cite. The producer never writes a query, so a citation with one is refused;
    a `?` in a file name is cited as `%3F`."""
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/boards/dev?old.ini#L2"),))
    api, _ = fake_upstream()
    files = {f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/dev%3Fold.ini": SUB_INI}
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream("[platformio]\nextra_configs = boards/*.ini\n", files), catalog=CATALOG)
    _e3_only(problems, "https://github.com/o/seed/blob/main/boards/dev?old.ini#L2 is not a line of the firmware's own repository")


def test_a_question_mark_in_a_file_name_is_cited_encoded_and_read_by_its_path(repo):
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/boards/dev%3Fold.ini#L2"),))
    api, _ = fake_upstream()
    files = {f"https://raw.githubusercontent.com/o/seed/{SHA}/boards/dev%3Fold.ini": SUB_INI}
    problems, lines = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                               raw=_upstream("[platformio]\nextra_configs = boards/*.ini\n", files), catalog=CATALOG)
    assert problems == [], problems
    assert any("esp32-c6 verified live" in ln and "boards/dev?old.ini#L2" in ln for ln in lines), lines


# --- lane BLOCK on #2731 round 10: an unreadable include list proves nothing; a control character is no path ------

def test_a_root_line_is_refused_when_an_include_is_outside_the_supported_form(repo):
    """`boards/**/*.ini` may include a file that sets `[env:demo] board` again; PlatformIO builds the override, so the
    root's own board line is no proof while the include list cannot be read whole."""
    widen(repo, rows=(("socs", "https://github.com/o/seed/blob/main/platformio.ini#L5"),))
    api, _ = fake_upstream()
    root = "[platformio]\nextra_configs = boards/**/*.ini\n\n[env:demo]\nboard = m5stack-nanoc6\n"
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api, raw=_upstream(root), catalog=CATALOG)
    _e3_only(problems, "extra_configs entry 'boards/**/*.ini' is outside the supported form: the build config cannot be read whole")


def test_one_entry_outside_the_form_refuses_a_file_another_entry_includes(repo):
    widen(repo, rows=(("socs", SUB),))
    api, _ = fake_upstream()
    root = "[platformio]\nextra_configs =\n  boards/*/*.ini\n  overrides/**/*.ini\n"
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream(root, {SUB_RAW: SUB_INI}), catalog=CATALOG)
    _e3_only(problems, "extra_configs entry 'overrides/**/*.ini' is outside the supported form: the build config cannot be read whole")


@pytest.mark.parametrize("spelled, stored", [
    ("nano\\tc6.ini", "nano\tc6.ini"), ("nano\\nc6.ini", "nano\nc6.ini"), ("nano\\rc6.ini", "nano\rc6.ini"),
    ("nano%09c6.ini", "nano\tc6.ini"), ("nano%0Ac6.ini", "nano\nc6.ini"), ("nano%7Fc6.ini", "nano\x7fc6.ini"),
], ids=["tab", "line-feed", "carriage-return", "encoded-tab", "encoded-line-feed", "encoded-delete"])
def test_a_control_character_in_a_citation_is_refused(repo, spelled, stored):
    """A browser drops a literal tab or line break from a link (`boards/nano<TAB>c6.ini` opens `boards/nanoc6.ini`),
    so the file the guard reads would not be the one the link opens. No repository path the producer cites holds a
    control character, literal or encoded: either is a refusal, before any decode or fetch."""
    url = f"https://github.com/o/seed/blob/main/boards/{spelled}#L2"
    widen(repo, rows=(("socs", f'"{url}"'),))
    api, _ = fake_upstream()
    files = {f"https://raw.githubusercontent.com/o/seed/{SHA}/{rg.quote('boards/' + stored, safe='/')}": SUB_INI}
    problems, _ = rg.check(repo, base="main", head="HEAD", branch=BRANCH, api=api,
                           raw=_upstream("[platformio]\nextra_configs = boards/*.ini\n", files), catalog=CATALOG)
    e3 = [p for p in problems if p.startswith("E3")]
    assert len(e3) == 1 and "control character" in e3[0], problems
