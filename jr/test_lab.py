"""jr/lab — the hardware lab runner (S1 of docs/handovers/2026-11-30-jr-hardware-lab, PLAN-r1 approved).

Every effect is a fake: no port, no network, no esptool. The rules under test:
- only a board listed in jr/lab_boards.json is flashed, only with its backup present, only with a merged image for its
  chip whose table fits its flash, only from an allowlisted host, only when the bytes hash to the queued sha256;
- the verdict comes from the capture: `boots`, a broken signal, or inconclusive; `broken` only when the parking
  canary booted before and after AND a second flash reproduced it;
- the parking image always goes back; no .bin is ever left on disk; the log is capped at 64 KiB;
- the reset ladder (esptool reset, then the 1200-bps touch) ends in `needs_operator`, never in a verdict.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from lab import boards, run, verdict

FX = Path(__file__).resolve().parent / "fixtures"
LOGS = FX / "lab"
MERGED = (FX / "esp_image" / "merged_s3_md5.bin").read_bytes()
PARK = (FX / "esp_image" / "merged_bootloader_0x0.bin").read_bytes()
SHA = hashlib.sha256(MERGED).hexdigest()
PARK_SHA = hashlib.sha256(PARK).hexdigest()
SERIAL = "AA:BB:CC:DD:EE:FF"
URL = "https://github.com/o/r/releases/download/1.0/fw-cardputer-adv.bin"
PARK_URL = "https://github.com/bmorcelli/Launcher/releases/download/2.8.0/Launcher-m5stack-cardputer.bin"
CLEAN = (LOGS / "boot_clean_synthetic.log").read_text()
LOOP = (LOGS / "bootloop_synthetic.log").read_text()


def board_entry(**kw):
    e = {"serial": SERIAL, "board": "m5cardputer-adv", "soc": "esp32-s3", "flash_mb": 8,
         "port_by_id": "usb-Espressif_USB_JTAG_serial_debug_unit_AA:BB:CC:DD:EE:FF-if00", "backup_sha256": "b" * 64,
         "parking": {"url": PARK_URL, "sha256": PARK_SHA, "offset": "0x0",
                     "boot_marker": "Press the button to enter the Launcher!"},
         "reset_ladder": ["esptool_hard_reset", "touch_1200"], "baud": 115200, "capture_seconds": 30}
    e.update(kw)
    return e


ITEM = {"recipe": "m5cardputer-adv__fw", "board": "m5cardputer-adv", "version": "1.0", "asset_url": URL,
        "sha256": SHA, "offset": "0x0"}


# --- the verdict --------------------------------------------------------------------------------------------------
def test_a_clean_boot_with_the_marker_boots():
    v = verdict.judge(CLEAN, boot_marker="Press the button to enter the Launcher!")
    assert v["verdict"] == verdict.BOOTS and v["resets"] == 1


def test_a_clean_boot_with_app_output_after_the_bootloader_boots_without_a_marker():
    assert verdict.judge(CLEAN)["verdict"] == verdict.BOOTS


def test_a_boot_loop_is_a_broken_signal_with_its_count():
    v = verdict.judge(LOOP)
    assert v["verdict"] == verdict.BROKEN_SIGNAL and v["resets"] == 40
    assert any("invalid magic byte" in r or "No bootable app" in r for r in v["reasons"])


def test_a_panic_is_never_boots():
    assert verdict.judge((LOGS / "panic_synthetic.log").read_text())["verdict"] != verdict.BOOTS


@pytest.mark.parametrize("text", ["", (LOGS / "silent_synthetic.log").read_text(), "rst:0x1\nrst:0x1\nrst:0x1\n"])
def test_silence_or_too_little_is_inconclusive(text):
    assert verdict.judge(text)["verdict"] == verdict.INCONCLUSIVE


def test_a_missing_marker_when_one_is_required_is_inconclusive_not_boots():
    assert verdict.judge(CLEAN, boot_marker="Something else", require_marker=True)["verdict"] == verdict.INCONCLUSIVE


# --- the real S0 captures (2026-11-30, the lab's Cardputer-ADV) -----------------------------------------------------
REAL_LAUNCHER = (LOGS / "cardputer-adv-launcher-2.8.0-clean.log").read_text()
REAL_BRUCE = (LOGS / "cardputer-adv-bruce-1.17-clean.log").read_text()
REAL_LOOP = (LOGS / "cardputer-adv-corrupted-bootloop.log").read_text()


def test_the_real_launcher_boot_boots_with_its_marker():
    v = verdict.judge(REAL_LAUNCHER, boot_marker="Press the button to enter the Launcher!", require_marker=True)
    assert v["verdict"] == verdict.BOOTS and v["resets"] == 1


def test_the_real_bruce_boot_boots_although_its_filesystem_complains():
    v = verdict.judge(REAL_BRUCE)                                 # "esp_littlefs: mount failed" is the app, not a crash
    assert v["verdict"] == verdict.BOOTS and v["resets"] == 1


def test_the_real_corrupted_image_is_a_broken_signal_with_705_resets():
    v = verdict.judge(REAL_LOOP)
    assert v["verdict"] == verdict.BROKEN_SIGNAL and v["resets"] == 705


def test_the_real_boot_loop_log_is_truncated_to_the_cap(tmp_path):
    rig = Rig(tmp_path, [REAL_LAUNCHER, REAL_LOOP, REAL_LAUNCHER, REAL_LOOP, REAL_LAUNCHER])
    res = lab(tmp_path, rig).run_item(ITEM, run_id="loop")
    log = next((tmp_path / "out").rglob("loop.log")).read_bytes()
    assert res["verdict"] == "broken" and len(log) <= run.LOG_CAP and run.TRUNCATED in log
    kept = run.evidence(REAL_LOOP)                   # the second capture, capped: it ends the log, with its cut count
    assert log.endswith(kept.encode()) and verdict.judge(kept)["resets"] == 705


def test_secrets_a_firmware_prints_are_redacted_before_the_log_is_written(tmp_path):
    rig = Rig(tmp_path, [REAL_LAUNCHER, REAL_BRUCE, REAL_LAUNCHER])
    lab(tmp_path, rig).run_item(ITEM, run_id="bruce")
    log = next((tmp_path / "out").rglob("bruce.log")).read_text()
    assert '"pwd": "bruce"' not in log and '"pwd": "[redacted]"' in log
    assert "P:brucenet;" not in log and "P:[redacted];" in log
    assert '"ssid": "BruceNet"' in log                            # a name is not a secret; the verdict text stays


@pytest.mark.parametrize("line,out", [('"password":"hunter2"', '"password":"[redacted]"'),
                                      ('"wigleBasicToken": "abc"', '"wigleBasicToken": "[redacted]"'),
                                      ("psk=s3cret", "psk=[redacted]"), ("Free heap: 1234", "Free heap: 1234"),
                                      # #2297 review: the unquoted colon form, the value up to the end of the line
                                      ("wifi password: hunter2", "wifi password: [redacted]"),
                                      ("pass: x", "pass: [redacted]"), ("PSK:  two words", "PSK:  [redacted]"),
                                      ("I (312) app: password: a b\nnext: ok", "I (312) app: password: [redacted]\nnext: ok"),
                                      ("Boot count: 3", "Boot count: 3")])
def test_the_redaction_rule(line, out):
    assert run.redact(line) == out


# --- the board list -------------------------------------------------------------------------------------------------
def test_the_committed_board_list_is_valid_and_names_exactly_the_boards_the_author_listed():
    doc = boards.load()                                   # every entry passes the checks; no serial twice
    assert [(e["serial"], e["board"]) for e in doc["boards"]] == [("70:AF:09:DF:B4:FC", "m5cardputer-adv"),
                                                                  ("28:05:A5:32:95:F0", "esp32-doit-devkit-v1")]


@pytest.mark.parametrize("bad", [{"board": "no-such-board"}, {"soc": "esp32"}, {"flash_mb": 0},
                                 {"parking": {"url": "http://x", "sha256": "0" * 64, "offset": "0x0"}},
                                 {"backup_sha256": "short"}, {"reset_ladder": ["pray"]}])
def test_a_bad_board_entry_is_refused(tmp_path, bad):
    p = tmp_path / "b.json"
    p.write_text(json.dumps({"boards": [board_entry(**bad)]}))
    with pytest.raises(ValueError):
        boards.load(p)


def test_a_good_entry_loads_and_names_its_esptool_chip(tmp_path):
    p = tmp_path / "b.json"
    p.write_text(json.dumps({"boards": [board_entry()]}))
    (b,) = boards.load(p)["boards"]
    assert boards.chip_name(b) == "esp32s3"


# --- the runner -------------------------------------------------------------------------------------------------------
class Rig:
    """The fake world: what each URL serves, what each capture shows, whether the port comes back."""

    def __init__(self, tmp, captures, *, port_back=True, serve=None, hops=None, backup=True):
        self.tmp, self.captures, self.port_back = tmp, list(captures), port_back
        self.serve = serve or {URL: MERGED, PARK_URL: PARK}
        self.hops = hops or {}
        self.backup = backup
        self.flashed, self.resets, self.calls = [], [], []

    def fetch(self, url):
        self.calls.append(("fetch", url))
        data = self.serve.get(url)
        return run.Fetch(data=data, hops=self.hops.get(url, [url]), reason=None if data is not None else "http_404")

    def backup_ok(self, serial, sha):
        return self.backup

    def flash(self, port, offset, path):
        self.flashed.append((offset, hashlib.sha256(Path(path).read_bytes()).hexdigest()))
        self.files_seen = sorted(p.name for p in Path(path).parent.iterdir())
        return 0, "Hash of data verified."

    def port_present(self, port):
        return self.port_back

    def reset(self, port, how):
        self.resets.append(how)
        return self.port_back

    def capture(self, port, seconds, baud):
        return self.captures.pop(0) if self.captures else ""


def lab(tmp_path, rig, entry=None, env=None):
    return run.Lab(board_entry() if entry is None else entry, effects=rig, out=tmp_path / "out",
                   work=tmp_path / "work", env=env or {})


def test_a_clean_boot_writes_boots_and_restores_parking_and_keeps_no_bin(tmp_path):
    rig = Rig(tmp_path, [CLEAN, CLEAN, CLEAN])                    # canary before, candidate, canary after
    res = lab(tmp_path, rig).run_item(ITEM, run_id="20261201T000000Z")
    assert res["verdict"] == "boots" and res["resets"] == 1
    assert [s for _, s in rig.flashed] == [SHA, PARK_SHA]         # the candidate, then parking back
    assert not list((tmp_path / "work").rglob("*.bin"))           # never keep a .bin
    d = tmp_path / "out" / "docs" / "lab" / "m5cardputer-adv" / "m5cardputer-adv__fw"
    result = json.loads((d / "result.json").read_text())
    assert result["status"] == "boots" and result["sha256"] == SHA and result["asset_url"] == URL
    assert result["board_serial"] == SERIAL and result["log"] == "20261201T000000Z.log" and result["capture_seconds"] == 30
    assert (d / "20261201T000000Z.log").read_text().startswith("# esp-atlas lab capture")


def test_broken_needs_both_canaries_and_a_reproduction(tmp_path):
    rig = Rig(tmp_path, [CLEAN, LOOP, CLEAN, LOOP, CLEAN])
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "broken" and [s for _, s in rig.flashed] == [SHA, PARK_SHA, SHA, PARK_SHA]


def test_a_broken_signal_that_does_not_reproduce_is_inconclusive(tmp_path):
    rig = Rig(tmp_path, [CLEAN, LOOP, CLEAN, CLEAN, CLEAN])
    assert lab(tmp_path, rig).run_item(ITEM, run_id="r1")["verdict"] == "inconclusive"


def test_a_failing_canary_before_is_a_lab_problem_and_nothing_is_flashed(tmp_path):
    rig = Rig(tmp_path, [LOOP])
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "needs_operator" and rig.flashed == []


def test_a_board_whose_port_never_comes_back_walks_the_ladder_then_needs_operator(tmp_path):
    rig = Rig(tmp_path, [CLEAN], port_back=False)
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "needs_operator" and rig.resets == ["esptool_hard_reset", "touch_1200"]


@pytest.mark.parametrize("item,why", [
    ({**ITEM, "board": "m5cardputer"}, "not this board"),
    ({**ITEM, "sha256": "0" * 64}, "sha256"),
    ({**ITEM, "asset_url": "https://evil.example/fw.bin"}, "allowlisted"),
    ({**ITEM, "offset": "0x10000"}, "0x0"),
])
def test_refusals_flash_nothing(tmp_path, item, why):
    rig = Rig(tmp_path, [CLEAN, CLEAN, CLEAN], serve={item["asset_url"]: MERGED, PARK_URL: PARK})
    res = lab(tmp_path, rig).run_item(item, run_id="r1")
    assert res["verdict"] == "refused" and why in res["reason"] and rig.flashed == []
    assert not list((tmp_path / "work").rglob("*.bin"))


def test_a_redirect_off_the_allowlist_is_refused(tmp_path):
    rig = Rig(tmp_path, [CLEAN], hops={URL: [URL, "https://evil.example/x"]})
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "refused" and "allowlisted" in res["reason"] and rig.flashed == []


def test_an_image_for_another_chip_or_too_big_for_the_flash_is_refused(tmp_path):
    esp32 = (FX / "esp_image" / "merged_bootloader_0x1000.bin").read_bytes()
    rig = Rig(tmp_path, [CLEAN], serve={URL: esp32, PARK_URL: PARK})
    res = lab(tmp_path, rig).run_item({**ITEM, "sha256": hashlib.sha256(esp32).hexdigest()}, run_id="r1")
    assert res["verdict"] == "refused" and "esp32" in res["reason"] and rig.flashed == []
    rig2 = Rig(tmp_path, [CLEAN])
    res2 = lab(tmp_path, rig2, entry=board_entry(flash_mb=1)).run_item(ITEM, run_id="r2")
    assert res2["verdict"] == "refused" and "flash" in res2["reason"]


def test_no_backup_no_flash(tmp_path):
    rig = Rig(tmp_path, [CLEAN], backup=False)
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "refused" and "backup" in res["reason"] and rig.flashed == []


def test_the_kill_variable_stops_before_anything(tmp_path):
    rig = Rig(tmp_path, [CLEAN])
    res = lab(tmp_path, rig, env={"JR_LAB": "0"}).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "refused" and "JR_LAB=0" in res["reason"] and rig.calls == []


def test_the_log_is_capped_at_64_kib_with_a_marker(tmp_path):
    huge = CLEAN + ("x" * 100 + "\n") * 2000
    rig = Rig(tmp_path, [CLEAN, huge, CLEAN])
    lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    log = next((tmp_path / "out").rglob("r1.log")).read_bytes()
    assert len(log) <= run.LOG_CAP and b"[truncated by the lab" in log


def test_one_latest_log_per_recipe_and_board(tmp_path):
    rig = Rig(tmp_path, [CLEAN] * 6)
    lb = lab(tmp_path, rig)
    lb.run_item(ITEM, run_id="r1")
    lb.run_item(ITEM, run_id="r2")
    d = tmp_path / "out" / "docs" / "lab" / "m5cardputer-adv" / "m5cardputer-adv__fw"
    assert sorted(p.name for p in d.iterdir()) == ["r2.log", "result.json"]


def test_dry_run_prints_the_plan_and_touches_nothing(tmp_path, capsys):
    p = tmp_path / "b.json"
    p.write_text(json.dumps({"boards": [board_entry()]}))
    rc = run.main(["--boards", str(p), "--serial", SERIAL, "--recipe", ITEM["recipe"], "--asset-url", URL,
                   "--sha256", SHA, "--version", "1.0", "--offset", "0x0", "--out", str(tmp_path / "out"), "--dry-run"],
                  env={})
    out = capsys.readouterr().out
    assert rc == 0 and "DRY RUN" in out and "m5cardputer-adv" in out and URL in out and "parking" in out
    assert not (tmp_path / "out").exists()


def test_an_unlisted_serial_is_refused_by_the_cli(tmp_path, capsys):
    p = tmp_path / "b.json"
    p.write_text(json.dumps({"boards": [board_entry()]}))
    rc = run.main(["--boards", str(p), "--serial", "11:22:33:44:55:66", "--recipe", ITEM["recipe"], "--asset-url", URL,
                   "--sha256", SHA, "--version", "1.0", "--offset", "0x0", "--out", str(tmp_path / "out"), "--dry-run"],
                  env={})
    assert rc == 2 and "not listed" in capsys.readouterr().err


def test_lab_files_are_human_only():
    import code_canary
    for path in ("jr/lab/run.py", "jr/lab/verdict.py", "jr/lab_boards.json"):
        assert code_canary.is_human_only(path), path


@pytest.mark.parametrize("rig_kw,item,refusal", [
    ({"backup": False}, ITEM, "board"),                                 # no full-flash backup: every item on it
    ({"serve": {URL: MERGED}}, ITEM, "board"),                          # the parking image is unreadable
    ({"serve": {PARK_URL: PARK}}, ITEM, "fetch"),                       # the candidate did not download
    ({}, {**ITEM, "sha256": "0" * 64}, "item"),                         # the queued bytes fail a fixed check
    ({}, {**ITEM, "offset": "0x10000"}, "item"),
])
def test_a_refusal_names_what_it_blocks(tmp_path, rig_kw, item, refusal):
    """#2338 review: the service parks the item, counts a failed download, or strands the board, by this field."""
    res = lab(tmp_path, Rig(tmp_path, [CLEAN], **rig_kw)).run_item(item, run_id="r1")
    assert res["verdict"] == "refused" and res["refusal"] == refusal
