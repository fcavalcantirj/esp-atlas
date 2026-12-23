"""#2827's fourth review: five ways the lab could call a run better than it was, or touch a board sooner than it may.

- a capture over CAPTURE_CAP keeps every line the verdict reads (a panic, an image error, resets up to LOOP_RESETS),
  so a panic past the cap never lets the USB rule decide `boots`;
- the one-strand limit is the board and the image's digest, whatever recipe names those bytes;
- a 206 shorter than the range it declares is unreadable, never a read;
- a USB sample is stamped once its read is done and written rounded up to the millisecond, never earlier than it was;
- the hourly restore is stamped when it is tried, not when the service pass began.

Every effect is a fake: no port, no board, no network.
"""
from __future__ import annotations

import json
import sys
import types
from datetime import timedelta

from lab import feeder, run, service, verdict
from test_lab import CLEAN, SERIAL, Rig
from test_lab_launcher import (APP, APP_ITEM, APP_URL, DOWNLOAD_MODE, GLIDE, JTAG, T0, AppRig, _lab, _log, _Resp,
                               _stranded, composing_entry, lab, takeover)

CHATTER = "".join(f"I (1{i:05d}) app: ordinary line {i:05d} of the app's own output\n" for i in range(600))


# --- 1. the capture cap keeps what the verdict reads -----------------------------------------------------------------
def test_a_panic_past_the_capture_cap_keeps_a_composed_run_from_booting_by_usb(tmp_path):
    assert len(CHATTER.encode()) > run.CAPTURE_CAP
    text = CHATTER + "Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.\n"
    rig = AppRig(tmp_path, [CLEAN, CLEAN], app_captures=[(text, takeover())])
    res = lab(tmp_path, rig).run_item(APP_ITEM, run_id="r1")
    assert res["verdict"] == "inconclusive" and "panic: Guru Meditation" in res["reason"], res
    log = _log(tmp_path, "r1")
    assert "Guru Meditation Error" in log and run.TRUNCATED.decode() in log and len(log.encode()) <= run.LOG_CAP


def test_the_capped_capture_keeps_the_resets_and_errors_the_cut_would_drop():
    full = "rst:0x1 (POWERON)\nentry 0x403c98d0\n" + CHATTER + "rst:0x3 (RTC_SW_SYS_RST)\n" * 9
    kept = run.evidence(full)
    assert len(kept.encode()) <= run.CAPTURE_CAP and run.TRUNCATED.decode() in kept
    assert verdict.judge(full)["verdict"] == verdict.judge(kept)["verdict"] == verdict.BROKEN_SIGNAL
    assert verdict.judge(kept)["resets"] == verdict.LOOP_RESETS                    # enough to decide, never more
    bad = run.evidence(full.replace("rst:0x3 (RTC_SW_SYS_RST)\n" * 9, "E (40) boot: invalid magic byte\n"))
    assert verdict.judge(bad)["verdict"] == verdict.BROKEN_SIGNAL and "invalid magic byte" in bad


def test_a_capture_under_the_cap_is_kept_verbatim():
    assert run.evidence(CLEAN) == CLEAN


# --- 2. one strand per image on the board ---------------------------------------------------------------------------
def test_the_same_bytes_under_another_recipe_never_strand_the_board_twice():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    service.record(st, APP_ITEM, {"verdict": "inconclusive", "operator": "canary after: restore"}, serial=SERIAL,
                   now="t1")
    st["stranded"] = {}                                                       # the person recovered the board
    twin = {**APP_ITEM, "recipe": "m5cardputer-adv__twin"}                     # another recipe, the same app bytes
    assert service.next_item([twin], {"boards": [composing_entry()]}, present={SERIAL}, in_flight=set(),
                             state=st) is None
    other = composing_entry(serial="11:22:33:44:55:66", board="m5cardputer")  # another board, its own parking image
    item = {**twin, "board": "m5cardputer"}
    assert service.next_item([item], {"boards": [other]}, present={other["serial"]}, in_flight=set(),
                             state=st) == (item, other)


# --- 3. a short range read is unreadable ----------------------------------------------------------------------------
def test_a_206_that_ends_before_the_range_it_declares_is_unreadable(monkeypatch):
    def urlopen(req, timeout):
        if req.headers["Range"].startswith("bytes=0-"):
            return _Resp(req.full_url, APP[:16], content_range="bytes 0-15/4194304")
        return _Resp(req.full_url, b"\xaa", content_range="bytes 32768-32769/4194304")     # declares 2, sends 1
    monkeypatch.setattr(feeder.urllib.request, "urlopen", urlopen)
    assert feeder.probe_http(APP_URL) == ("unreadable", None)


def test_a_206_that_sends_what_it_declares_is_read(monkeypatch):
    def urlopen(req, timeout):
        if req.headers["Range"].startswith("bytes=0-"):
            return _Resp(req.full_url, APP[:16], content_range="bytes 0-15/4194304")
        return _Resp(req.full_url, b"\xaa\x50", content_range="bytes 32768-32769/4194304")
    monkeypatch.setattr(feeder.urllib.request, "urlopen", urlopen)
    assert feeder.probe_http(APP_URL) == ("merged", 9)


# --- 4. a sample's stamp is never earlier than the sample ------------------------------------------------------------
def test_a_first_sighting_after_the_deadline_is_never_written_inside_it():
    samples = ([(float(t), None) for t in range(1, 10)] + [(10.04, GLIDE)]
               + [(t + 0.04, GLIDE) for t in range(11, 30)] + [(30.0, GLIDE)])
    lines = verdict.usb_block(JTAG, samples, every=1.0, window=30)
    assert "# usb t=10.04 303a:474c devnum 3" in lines and "# usb t=2.0 absent" in lines
    u = verdict.judge_usb(lines)
    assert u["verdict"] == verdict.INCONCLUSIVE and any("later than 10 s" in r for r in u["reasons"]), u


def test_a_stamp_is_rounded_up_to_the_millisecond():
    assert verdict.usb_block(JTAG, [(10.0004, GLIDE)], every=1.0, window=1)[2] == "# usb t=10.001 303a:474c devnum 3"


def test_the_app_capture_stamps_a_sample_once_its_read_is_done(tmp_path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(run.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(run.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + 1.0))
    monkeypatch.setitem(sys.modules, "serial", types.ModuleType("serial"))
    fx = run.RealEffects({}, chip="esp32s3", serial=SERIAL)
    monkeypatch.setattr(fx, "port_by_serial", lambda serial: None)
    monkeypatch.setattr(fx, "usb", lambda serial: clock.__setitem__(0, clock[0] + 0.25) or GLIDE)   # a slow sysfs read
    _text, samples = fx.capture_app(SERIAL, 5, 115200)
    assert samples[0] == (1.25, GLIDE) and max(t for t, _ in samples) <= 5, samples


# --- 5. the restore reservation is the time of the restore ----------------------------------------------------------
def test_the_hourly_restore_is_stamped_when_it_is_tried(tmp_path):
    rig = Rig(tmp_path, [DOWNLOAD_MODE, DOWNLOAD_MODE, CLEAN])
    st, lb = _stranded(), _lab(tmp_path, rig)
    assert service.canary_ok(lb, st, now=lambda: T0 + timedelta(minutes=4)) is False    # a pass begun at 09:00
    assert st["restore_tried"] == {SERIAL: "2026-12-15T09:04:00Z"}
    assert service.canary_ok(lb, st, now=lambda: T0 + timedelta(hours=1)) is False      # 56 min on: no flash
    assert len(rig.flashed) == 1
    assert service.canary_ok(lb, st, now=lambda: T0 + timedelta(hours=1, minutes=4)) is True
    assert len(rig.flashed) == 2


def test_one_pass_reads_its_clock_at_the_restore(tmp_path, monkeypatch):
    rig = Rig(tmp_path, [CLEAN])
    entry = composing_entry()
    monkeypatch.setattr(run, "RealEffects", lambda env, chip, serial=None: rig)
    monkeypatch.setattr(service.lab_boards, "load", lambda p: {"boards": [entry]})
    (tmp_path / "docs" / "lab").mkdir(parents=True)
    (tmp_path / "docs" / "lab" / "queue.json").write_text(json.dumps({"items": []}))
    sd = tmp_path / "serial"
    sd.mkdir()
    (sd / entry["port_by_id"]).write_text("")
    monkeypatch.setattr(service.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(service, "in_flight_recipes", lambda: set())
    monkeypatch.setattr(feeder, "done_on", lambda clone: set())
    (tmp_path / "work").mkdir()
    st = _stranded()
    env = {"JR_LAB_SERIAL_DIR": str(sd), "JR_LAB_WORK": str(tmp_path / "work")}
    assert service.one_pass(tmp_path, st, env, now=T0, clock=lambda: T0 + timedelta(minutes=4)) == "idle"
    assert st["restore_tried"] == {SERIAL: "2026-12-15T09:04:00Z"}

