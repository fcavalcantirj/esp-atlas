"""scripts/check_lab.py — the trusted re-check of a jr/lab-* PR's recipe (docs/handovers/2026-11-30-jr-hardware-lab, S2).

From main's (the tag's) code, for each recipe the PR changes: only the lab's fields changed; the board and its serial
are listed in main's jr/lab_boards.json; the asset re-fetched hashes to `tested.sha256` and is a merged image for the
board; the log re-fetched names that sha and that recipe, and its capture re-judged gives `tested.status`. A fetch
that fails is INCONCLUSIVE (never a FAIL, never a veto)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import check_lab

FIX = Path(__file__).resolve().parent / "fixtures" / "lab"
JRFIX = Path(__file__).resolve().parents[1] / "jr" / "fixtures"
BASE = (FIX / "base_recipe.md").read_text()
HEAD_T = (FIX / "head_recipe.md").read_text()
IMAGE = (JRFIX / "esp_image" / "merged_s3_md5.bin").read_bytes()
SHA = hashlib.sha256(IMAGE).hexdigest()
HEAD = HEAD_T.replace("3" * 64, SHA)
ASSET = "https://github.com/lshaf/unigeek/releases/download/1.9.0/unigeek-m5_cardputer_adv.bin"
LOGURL = ("https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/" + "a" * 40
          + "/docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/20261201T000000Z.log")
CLEAN = (JRFIX / "lab" / "cardputer-adv-launcher-2.8.0-clean.log").read_text()
LOOP = (JRFIX / "lab" / "cardputer-adv-corrupted-bootloop.log").read_text()
BOARDS = {"boards": [{"serial": "70:AF:09:DF:B4:FC", "board": "m5cardputer-adv", "soc": "esp32-s3", "flash_mb": 8}]}


def log_text(status="boots", sha=SHA, recipe="m5cardputer-adv__unigeek", capture=CLEAN):
    return (f"# esp-atlas lab capture\n# recipe {recipe} board m5cardputer-adv serial 70:AF:09:DF:B4:FC\n# asset {ASSET}\n"
            f"# sha256 {sha}\n# run 20261201T000000Z status {status} resets 1 capture 30s\n" + capture)


def fetch_from(table):
    def fetch(url):
        v = table.get(url)
        if v is None:
            raise check_lab.FetchFailed(f"no answer for {url}")
        return v if isinstance(v, bytes) else v.encode()
    return fetch


def check(base=BASE, head=HEAD, table=None, boards=BOARDS):
    return check_lab.check_recipe(base, head, boards=boards,
                                  fetch=fetch_from(table if table is not None else {ASSET: IMAGE, LOGURL: log_text()}))


def test_a_true_boots_record_passes():
    r = check()
    assert r["result"] == check_lab.PASS, r


RAIL = f"  bin_url: {ASSET}\n  offset: '0x0'\n"
RAIL_ROW = f"- field: flash.bin_url\n  url: {ASSET}\n  verified: '2026-12-01'\n"
BROKEN_NO_RAIL = HEAD.replace("status: boots", "status: broken").replace(RAIL, "").replace(RAIL_ROW, "") \
    .replace("  resets: 1\n", "  resets: 705\n")                  # the loop log's first capture: 705 `rst:` lines


def broken_log(second=LOOP):
    """The runner's log of a broken result: the first capture, then the second flash's (jr/lab/run.py `_write`)."""
    return log_text("broken", capture=LOOP + check_lab.CAPTURE_SEPARATOR + second)


def test_a_broken_record_passes_when_the_log_shows_the_loop():
    assert "bin_url" not in BROKEN_NO_RAIL.split("tested:")[0] and "flash.bin_url" not in BROKEN_NO_RAIL
    r = check(head=BROKEN_NO_RAIL, table={ASSET: IMAGE, LOGURL: broken_log()})
    assert r["result"] == check_lab.PASS, r


@pytest.mark.parametrize("log,why", [
    (lambda: broken_log(second=CLEAN), "second capture"),          # the second flash booted: the runner says inconclusive
    (lambda: log_text("broken", capture=LOOP), "second capture"),  # no second flash at all
    (lambda: broken_log(second=LOOP + check_lab.CAPTURE_SEPARATOR + LOOP), "second capture"),  # not the runner's shape
])
def test_a_broken_record_needs_the_second_capture_to_reproduce_the_loop(log, why):
    """SPEC-coverage-verification.md: `broken` needs a second flash that reproduces the failure (#2827's review)."""
    r = check(head=BROKEN_NO_RAIL, table={ASSET: IMAGE, LOGURL: log()})
    assert r["result"] == check_lab.FAIL and why in " ".join(r["problems"]), r


def test_a_broken_record_that_carries_a_flash_path_fails_whoever_put_it_there():
    """2026-12-10: #2389 and #2392 added `flash.bin_url` beside `tested.status: broken`. The site blocks installs on the
    recipe's `status` only, so that is an install button for an image the lab watched boot-loop. The writer no longer
    adds the rail; this check refuses the head itself, a rail the lab added or one that was already there alike."""
    head = HEAD.replace("status: boots", "status: broken")                        # the lab's rail, matching the asset
    r = check(head=head, table={ASSET: IMAGE, LOGURL: broken_log()})
    assert r["result"] == check_lab.FAIL and "broken result never carries a flash path" in r["problems"][0]
    already = BASE.replace("  method: release-bin\n", "  method: release-bin\n" + RAIL)   # a rail already on main
    head = BROKEN_NO_RAIL.replace("  method: release-bin\n", "  method: release-bin\n" + RAIL)
    r = check(base=already, head=head, table={ASSET: IMAGE, LOGURL: broken_log()})
    assert r["result"] == check_lab.FAIL and "broken result never carries a flash path" in r["problems"][0]


def test_a_status_the_log_does_not_show_fails():
    r = check(table={ASSET: IMAGE, LOGURL: log_text(capture=LOOP)})
    assert r["result"] == check_lab.FAIL and "log" in " ".join(r["problems"])


@pytest.mark.parametrize("table,why", [({LOGURL: log_text()}, "asset"), ({ASSET: IMAGE}, "log")])
def test_a_fetch_failure_is_inconclusive_never_a_fail(table, why):
    r = check(table=table)
    assert r["result"] == check_lab.INCONCLUSIVE and why in " ".join(r["problems"])


def test_bytes_that_do_not_hash_to_the_record_fail():
    r = check(table={ASSET: IMAGE + b"x", LOGURL: log_text()})
    assert r["result"] == check_lab.FAIL and "sha256" in " ".join(r["problems"])


def test_a_log_for_another_asset_or_recipe_fails():
    assert check(table={ASSET: IMAGE, LOGURL: log_text(sha="f" * 64)})["result"] == check_lab.FAIL
    assert check(table={ASSET: IMAGE, LOGURL: log_text(recipe="m5cardputer-adv__other")})["result"] == check_lab.FAIL


def test_an_unlisted_board_serial_fails():
    r = check(boards={"boards": [{**BOARDS["boards"][0], "serial": "00:00:00:00:00:00"}]})
    assert r["result"] == check_lab.FAIL and "listed" in " ".join(r["problems"])


@pytest.mark.parametrize("edit,why", [
    (lambda t: t.replace("status: unverified", "status: known-good"), "status"),
    (lambda t: t.replace("chip_family: esp32-s3\n", "chip_family: esp32-s3\nfirmware_version: '9'\n"), "firmware_version"),
    (lambda t: t.replace("unigeek on the M5Stack", "Totally tested on the M5Stack"), "body"),
    (lambda t: t.replace("  url: https://github.com/lshaf/unigeek\n", "  url: https://github.com/lshaf/other\n", 1), "sources"),
    (lambda t: t.replace("  method: release-bin\n  bin_url", "  method: esp-web-tools\n  bin_url"), "flash"),
])
def test_anything_but_the_labs_own_fields_fails(edit, why):
    r = check(head=edit(HEAD))
    assert r["result"] == check_lab.FAIL and why in " ".join(r["problems"]), r


def test_a_bin_url_that_is_not_the_tested_asset_fails():
    head = HEAD.replace(f"  bin_url: {ASSET}", "  bin_url: https://github.com/x/y/releases/download/1/other.bin")
    assert check(head=head)["result"] == check_lab.FAIL


def test_check_lab_is_human_only():
    import code_canary
    assert code_canary.is_human_only("scripts/check_lab.py")


def test_the_host_allowlist_is_flash_s_own():
    from esp_atlas_core.flash import ALLOWED_BIN_HOSTS
    assert check_lab.BIN_HOSTS == ALLOWED_BIN_HOSTS


@pytest.mark.parametrize("drop", ["tested.asset_url", "tested.log_url"])
def test_a_tested_fact_without_its_source_row_fails(drop):
    head = "\n".join(l for l in HEAD.splitlines())
    lines = HEAD.split("\n")
    i = lines.index(f"- field: {drop}")
    head = "\n".join(lines[:i] + lines[i + 3:])
    r = check(head=head)
    assert r["result"] == check_lab.FAIL and drop in " ".join(r["problems"])


def _job_step():
    import yaml
    wf = yaml.safe_load((Path(__file__).resolve().parents[1] / ".github" / "workflows" / "validate.yml").read_text())
    return next(st["run"] for st in wf["jobs"]["check-lab"]["steps"] if "check_lab.py" in str(st.get("run", "")))


def test_before_the_tag_holds_check_lab_the_job_warns_and_passes(tmp_path):
    import subprocess
    r = subprocess.run(["bash", "-c", _job_step()], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0 and "::warning::check_lab is not at jr-trusted yet" in r.stdout


@pytest.mark.parametrize("code,rc", [("raise SystemExit(1)", 1), ("raise SystemExit(0)", 0)])
def test_once_the_tag_holds_check_lab_its_answer_is_the_jobs(tmp_path, code, rc):
    import subprocess
    (tmp_path / "trusted" / "scripts").mkdir(parents=True)
    (tmp_path / "trusted" / "scripts" / "check_lab.py").write_text(code + "\n")
    r = subprocess.run(["bash", "-c", _job_step()], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == rc and "::warning::" not in r.stdout


# --- #2298 review: a missing image parser is INCONCLUSIVE, never an exception that skips the PR forever ---------------

def test_a_missing_image_parser_is_inconclusive_with_its_reason(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "esptool", None)          # `import esptool` raises ImportError
    r = check()
    assert r["result"] == check_lab.INCONCLUSIVE, r
    assert "jr/requirements-image.txt" in r["problems"][0], r


def test_data_merge_s_lab_check_counts_a_missing_parser_as_inconclusive(monkeypatch, tmp_path):
    """The reviewer's path: data_merge._lab_check on a lab PR whose board is listed and whose sha matches, with no
    esptool importable. Before the fix the ImportError escaped gather() and main() skipped the PR as 'state unreadable'
    on every run (never merged, never timed out); now it is one INCONCLUSIVE recipe, which waits then times out."""
    import sys
    import data_merge as dm
    (tmp_path / "jr").mkdir()
    (tmp_path / "jr" / "lab_boards.json").write_text(json.dumps(BOARDS))
    monkeypatch.setattr(dm, "STATE", tmp_path)
    monkeypatch.setattr(check_lab, "default_fetch", fetch_from({ASSET: IMAGE, LOGURL: log_text()}))
    monkeypatch.setitem(sys.modules, "esptool", None)
    path = "data/recipes/m5cardputer-adv__unigeek/recipe.md"
    res = dm._lab_check([{"path": path, "status": "modified"}],
                        lambda ref, p: BASE if ref == "origin/main" else HEAD, 7)
    assert res["recipes"] == 1 and res["pass"] == 0 and res["inconclusive"] == 1, res
    assert "jr/requirements-image.txt" in res["problems"][0], res


# --- Launcher apps (SPEC-coverage-verification.md, amendment 2026-12-14): a composed `tested` -------------------------
PARK = (JRFIX / "esp_image" / "merged_bootloader_0x0.bin").read_bytes()
PARK_SHA = hashlib.sha256(PARK).hexdigest()
PARK_URL = "https://github.com/bmorcelli/Launcher/releases/download/2.8.0/Launcher-m5stack-cardputer.bin"
APP = (JRFIX / "esp_image" / "app_esp32s3_no_sha256.bin").read_bytes()
APP_SHA = hashlib.sha256(APP).hexdigest()
APP_URL = "https://github.com/o/glide/releases/download/v4.0/GLIDE.bin"
COMPOSED_SHA = hashlib.sha256(PARK[:0x10000] + APP).hexdigest()
C_LOG = ("https://raw.githubusercontent.com/fcavalcantirj/esp-atlas/" + "b" * 40
         + "/docs/lab/m5cardputer-adv/m5cardputer-adv__unigeek/20261215T050000Z.log")
C_BOARDS = {"boards": [{**BOARDS["boards"][0], "compose_apps": True, "parking": {"url": PARK_URL, "sha256": PARK_SHA}}]}
TAKEOVER = (["# usb before 303a:1001 devnum 2", "# usb samples 30 every 1.0s for 30s", "# usb t=1.0 absent"]
            + [f"# usb t={t}.0 303a:474c devnum 3" for t in range(2, 31)])


def composed_head(*, iw_url=PARK_URL, iw_sha=PARK_SHA, offset="0x10000", rail="", iw_row=True, resets=1):
    tested = ("tested:\n  status: boots\n  via: lab\n  as_of: '2026-12-15'\n  version: 'v4.0'\n"
              f"  asset_url: {APP_URL}\n  sha256: '{APP_SHA}'\n  offset: '{offset}'\n"
              f"  installed_with:\n    url: {iw_url}\n    sha256: '{iw_sha}'\n"
              f"  board_serial: '70:AF:09:DF:B4:FC'\n  log_url: {C_LOG}\n  capture_seconds: 30\n  resets: {resets}\n")
    rows = (f"- field: tested.asset_url\n  url: {APP_URL}\n  verified: '2026-12-15'\n"
            f"- field: tested.log_url\n  url: {C_LOG}\n  verified: '2026-12-15'\n"
            + (f"- field: tested.installed_with.url\n  url: {iw_url}\n  verified: '2026-12-15'\n" if iw_row else ""))
    head = BASE.replace("  method: release-bin\n", "  method: release-bin\n" + rail).replace("sources:\n", tested + "sources:\n")
    return head.replace("  verified: '2026-11-20'\n---\n", "  verified: '2026-11-20'\n" + rows + "---\n")


def composed_log(*, composed_sha=COMPOSED_SHA, usb=None, capture="", sha=APP_SHA):
    return (f"# esp-atlas lab capture\n# recipe m5cardputer-adv__unigeek board m5cardputer-adv serial 70:AF:09:DF:B4:FC\n"
            f"# asset {APP_URL}\n# sha256 {sha}\n# run 20261215T050000Z status boots resets 1 capture 30s\n"
            f"# composed parking {PARK_URL} sha256 {PARK_SHA} slot 0x10000 size 0x100000 composed_sha256 {composed_sha}\n"
            + "\n".join(TAKEOVER if usb is None else usb) + "\n" + capture)


def c_check(head=None, table=None, boards=C_BOARDS, base=BASE):
    t = {APP_URL: APP, PARK_URL: PARK, C_LOG: composed_log()} if table is None else table
    return check_lab.check_recipe(base, composed_head() if head is None else head, boards=boards, fetch=fetch_from(t))


def test_a_composed_boots_judged_by_the_apps_usb_device_passes():
    r = c_check()
    assert r["result"] == check_lab.PASS, r


def test_a_composed_tested_that_carries_a_rail_fails():
    r = c_check(head=composed_head(rail=f"  bin_url: {APP_URL}\n  offset: '0x10000'\n"))
    assert r["result"] == check_lab.FAIL and "composed result never carries a flash path" in r["problems"][0], r
    already = BASE.replace("  method: release-bin\n", f"  method: release-bin\n  bin_url: {APP_URL}\n")
    r = c_check(base=already, head=composed_head(rail=f"  bin_url: {APP_URL}\n"))
    assert r["result"] == check_lab.FAIL and "composed result never carries a flash path" in r["problems"][0], r


def test_a_re_composition_that_does_not_match_the_logs_fails():
    r = c_check(table={APP_URL: APP, PARK_URL: PARK, C_LOG: composed_log(composed_sha="e" * 64)})
    assert r["result"] == check_lab.FAIL and "compos" in " ".join(r["problems"]), r
    no_line = composed_log().replace("# composed parking", "# not composed")
    r = c_check(table={APP_URL: APP, PARK_URL: PARK, C_LOG: no_line})
    assert r["result"] == check_lab.FAIL and "compos" in " ".join(r["problems"]), r


def test_parking_bytes_that_do_not_hash_to_installed_with_fail():
    r = c_check(table={APP_URL: APP, PARK_URL: PARK + b"x", C_LOG: composed_log()})
    assert r["result"] == check_lab.FAIL and "installed_with" in " ".join(r["problems"]), r


@pytest.mark.parametrize("head,boards,why", [
    (lambda: composed_head(iw_url=PARK_URL.replace("2.8.0", "2.9.0")), C_BOARDS, "parking image"),
    (lambda: composed_head(iw_sha="0" * 64), C_BOARDS, "parking image"),
    (lambda: composed_head(), {"boards": [{**C_BOARDS["boards"][0], "compose_apps": False}]}, "compose_apps"),
    (lambda: composed_head(offset="0x20000"), C_BOARDS, "slot"),
    (lambda: composed_head(iw_row=False), C_BOARDS, "tested.installed_with.url"),
])
def test_a_composed_tested_the_board_list_or_its_sources_do_not_back_fails(head, boards, why):
    r = c_check(head=head(), boards=boards)
    assert r["result"] == check_lab.FAIL and why in " ".join(r["problems"]), r


def test_a_parking_fetch_failure_is_inconclusive():
    r = c_check(table={APP_URL: APP, C_LOG: composed_log()})
    assert r["result"] == check_lab.INCONCLUSIVE and "parking" in " ".join(r["problems"]), r


def test_usb_lines_that_do_not_show_the_boot_fail_a_composed_boots():
    gone = TAKEOVER[:2] + [f"# usb t={t}.0 absent" for t in range(1, 31)]
    r = c_check(table={APP_URL: APP, PARK_URL: PARK, C_LOG: composed_log(usb=gone)})
    assert r["result"] == check_lab.FAIL and "log" in " ".join(r["problems"]), r


USB_LOOP = (["# usb before 303a:1001 devnum 2", "# usb samples 30 every 1.0s for 30s"]
            + [f"# usb t={t}.0 " + ("absent" if t % 2 else f"303a:474c devnum {3 + t}") for t in range(1, 31)])


@pytest.mark.parametrize("second,result", [
    (USB_LOOP, check_lab.PASS),                 # the second flash re-enumerated as often: reproduced
    (TAKEOVER, check_lab.FAIL),                 # #2827's review: the second flash booted stably
])
def test_a_composed_broken_needs_the_second_captures_usb_lines_to_reproduce_the_loop(second, result):
    head = composed_head(resets=15).replace("  status: boots\n", "  status: broken\n")
    log = composed_log(usb=USB_LOOP).replace("status boots", "status broken") + check_lab.CAPTURE_SEPARATOR \
        + "\n".join(second) + "\n"
    r = c_check(head=head, table={APP_URL: APP, PARK_URL: PARK, C_LOG: log})
    assert r["result"] == result, r
    if result == check_lab.FAIL:
        assert "second capture" in " ".join(r["problems"]), r


def test_the_usb_rule_is_never_read_for_a_merged_tested():
    """A firmware that prints a USB block cannot earn a merged `boots`: only a composed tested has the lab's block."""
    forged = log_text(capture="\n".join(TAKEOVER) + "\n")
    r = check(table={ASSET: IMAGE, LOGURL: forged})
    assert r["result"] == check_lab.FAIL and "log" in " ".join(r["problems"]), r


# --- #2827's third review: the re-check reads the capture exactly as the runner judged it ----------------------------
@pytest.mark.parametrize("head,result", [
    (lambda: HEAD.replace("  resets: 1\n", "  resets: 3\n"), check_lab.FAIL),          # merged: the log shows 1
    (lambda: composed_head(resets=1).replace("  status: boots\n", "  status: broken\n"), check_lab.FAIL),
    (lambda: composed_head(resets=15).replace("  status: boots\n", "  status: broken\n"), check_lab.PASS),
])
def test_the_published_reset_count_is_the_one_the_log_re_judges(head, result):
    loop = composed_log(usb=USB_LOOP).replace("status boots", "status broken") + check_lab.CAPTURE_SEPARATOR \
        + "\n".join(USB_LOOP) + "\n"
    h = head()
    if "installed_with" in h:
        r = c_check(head=h, table={APP_URL: APP, PARK_URL: PARK, C_LOG: loop})
    else:
        r = check(head=h)
    assert r["result"] == result, r
    if result == check_lab.FAIL:
        assert "resets" in " ".join(r["problems"]), r


@pytest.mark.parametrize("usb", [
    TAKEOVER[:1] + ["# usb samples 5 every 1.0s for 5s"] + [f"# usb t={t}.0 303a:474c devnum 3" for t in range(1, 6)],
    TAKEOVER[:1] + ["# usb samples 6 every 5.0s for 30s"] + [f"# usb t={t}.0 303a:474c devnum 3" for t in range(5, 31, 5)],
])
def test_a_usb_block_that_does_not_cover_the_claimed_capture_at_the_labs_cadence_fails(usb):
    r = c_check(table={APP_URL: APP, PARK_URL: PARK, C_LOG: composed_log(usb=usb)})
    assert r["result"] == check_lab.FAIL and "log" in " ".join(r["problems"]), r


def test_a_panic_the_firmware_prints_after_a_hash_is_never_dropped_from_the_re_judgment():
    panic = "# Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.\n"
    r = c_check(table={APP_URL: APP, PARK_URL: PARK, C_LOG: composed_log(capture=panic)})
    assert r["result"] == check_lab.FAIL and "panic" in " ".join(r["problems"]), r
    r = check(table={ASSET: IMAGE, LOGURL: log_text(capture=CLEAN + panic)})
    assert r["result"] == check_lab.FAIL and "panic" in " ".join(r["problems"]), r


def test_a_usb_block_short_of_its_declared_count_never_swallows_the_panic_after_it():
    """#2827's fifth review: 30 samples declared, 29 written; the next line is the panic, the rest a clean boot."""
    panic = "Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.\n"
    log = composed_log(usb=TAKEOVER[:-1], capture=panic + CLEAN)
    r = c_check(table={APP_URL: APP, PARK_URL: PARK, C_LOG: log})
    assert r["result"] == check_lab.FAIL and "panic" in " ".join(r["problems"]), r


def test_a_log_whose_first_five_lines_are_not_the_labs_header_never_loses_a_console_line():
    """#2827's sixth review: the `# run` line missing, the panic as the fifth line, a clean boot after it."""
    panic = "Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.\n"
    no_run = "".join(ln + "\n" for ln in log_text().split("\n")[:4]) + panic + CLEAN
    r = check(table={ASSET: IMAGE, LOGURL: no_run})
    assert r["result"] == check_lab.FAIL and "header" in " ".join(r["problems"]), r
