"""#2827's fifth review: the USB deadline from the flash, a panic kept through redaction, a short usb block, a late
boot and the reset count kept through the cap, a short 206, the restore hour rounded up. Every effect is a fake."""
from __future__ import annotations

import sys
import types
from datetime import timedelta

from lab import feeder, run, service, verdict
from test_lab import CLEAN, SERIAL, Rig
from test_lab_launcher import (APP, APP_ITEM, APP_URL, DOWNLOAD_MODE, GLIDE, JTAG, T0, AppRig, _lab, _Resp,
                               _stranded, lab, takeover)
from test_lab_launcher_review4 import CHATTER

PANIC = "Guru Meditation Error: Core  1 panic'ed (LoadProhibited). Exception was unhandled.\n"


# --- 1. the USB deadline counts from the flash ----------------------------------------------------------------------
def test_a_capture_descheduled_after_the_flash_stamps_its_samples_from_the_flash(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(run.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(run.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + 1.0))
    monkeypatch.setitem(sys.modules, "serial", types.ModuleType("serial"))
    fx = run.RealEffects({}, chip="esp32s3", serial=SERIAL)
    monkeypatch.setattr(fx, "_esptool", lambda port, *args: 0)
    monkeypatch.setattr(fx, "port_by_serial", lambda serial: None)
    monkeypatch.setattr(fx, "usb", lambda serial: GLIDE if clock[0] >= 12 else None)
    assert fx.flash("port", "0x0", "candidate.bin")[0] == 0         # esptool returns at t=0 (its hard reset)
    clock[0] = 12.0                                                   # the runner descheduled for 12 s
    _text, samples = fx.capture_app(SERIAL, 30, 115200)
    assert samples and samples[0][0] >= 12, samples
    u = verdict.judge_usb(verdict.usb_block(JTAG, samples, every=1.0, window=30))
    assert u["verdict"] == verdict.INCONCLUSIVE, u


# --- 2. a panic on a secret's line survives the redactor ------------------------------------------------------------
def test_a_panic_printed_after_a_password_prompt_keeps_a_composed_run_from_booting_by_usb(tmp_path):
    text = "Password: " + PANIC
    assert "Guru Meditation" in run.evidence(text)
    rig = AppRig(tmp_path, [CLEAN, CLEAN], app_captures=[(text, takeover())])
    res = lab(tmp_path, rig).run_item(APP_ITEM, run_id="r1")
    assert res["verdict"] == "inconclusive" and "panic: Guru Meditation" in res["reason"], res


def test_the_secret_before_a_panic_is_still_redacted():
    for text in ("Password: hunter2 " + PANIC, "token=hunter2Guru Meditation Error\n",
                 '{"password":"hunter2 Guru Meditation Error"}\n', "WIFI:S:home;P:hunter2 invalid magic byte;;\n"):
        kept = run.evidence(text)
        assert "hunter2" not in kept and "[redacted]" in kept, kept
        assert verdict.judge(kept)["verdict"] == verdict.judge(text)["verdict"], (text, kept)
    text = '{"password":"hunter2\nrst:0x3 (RTC_SW_SYS_RST)\n' * 6                 # an open quote: one line only
    kept = run.evidence(text)
    assert "hunter2" not in kept and verdict.judge(kept)["resets"] == verdict.judge(text)["resets"] == 6, kept


# --- 3. a short usb block is no block -------------------------------------------------------------------------------
def test_a_usb_block_short_of_its_declared_count_never_consumes_a_console_line():
    usb = verdict.usb_block(JTAG, takeover(), every=1.0, window=30)[:-1]          # declares 30, carries 29
    block, rest = verdict.split_usb(usb + [PANIC.rstrip("\n")] + CLEAN.split("\n"))
    assert block == usb and rest[0] == PANIC.rstrip("\n")
    v = verdict.judge_with_usb("\n".join(rest), block, window=30)
    assert v["verdict"] == verdict.INCONCLUSIVE and any("panic" in r for r in v["reasons"]), v


# --- 4. a late bootloader entry survives the cap --------------------------------------------------------------------
def test_a_capped_capture_keeps_a_late_entry_and_the_app_output_after_it():
    full = CHATTER + CLEAN
    kept = run.evidence(full)
    assert len(kept.encode()) <= run.CAPTURE_CAP and run.TRUNCATED.decode() in kept
    assert verdict.judge(full)["verdict"] == verdict.judge(kept)["verdict"] == verdict.BOOTS, kept[-600:]
    assert verdict.judge(kept)["resets"] == verdict.judge(full)["resets"]


def test_a_capped_entry_with_too_little_output_after_it_stays_inconclusive():
    full = CHATTER + "entry 0x403c88ac\nI (27)\n"
    assert verdict.judge(full)["verdict"] == verdict.judge(run.evidence(full))["verdict"] == verdict.INCONCLUSIVE


# --- 5. the reset count of a capped capture is the board's ----------------------------------------------------------
def test_a_capped_capture_publishes_every_reset_the_board_printed(tmp_path):
    full = "rst:0x1 (POWERON)\nentry 0x403c98d0\n" + CHATTER + "rst:0x3 (RTC_SW_SYS_RST)\n" * 9
    kept = run.evidence(full)
    assert len(kept.encode()) <= run.CAPTURE_CAP
    assert verdict.judge(kept)["resets"] == verdict.judge(full)["resets"] == 10, kept[-400:]
    many = "rst:0x1 (POWERON)\n" + CHATTER + "rst:0x3 (RTC_SW_SYS_RST)\nload:0x3fce2820,len:0x1188\n" * 400
    assert verdict.judge(run.evidence(many))["resets"] == 401 and len(run.evidence(many).encode()) <= run.CAPTURE_CAP


def test_the_worst_capped_capture_still_fits_its_cap():
    words = "".join(f"{'é' * 30} {w} {'x' * 300}\n" for w in verdict.PANIC + verdict.IMAGE_ERRORS)
    seps = "# --- capture ---\n" * 40
    full = CHATTER + words + "rst:0x3 (RTC_SW_SYS_RST)\n" * 500 + "entry 0x" + "4" * 300 + "\n" + seps
    kept = run.evidence(full)
    assert len(kept.encode()) <= run.CAPTURE_CAP and verdict.judge(kept)["resets"] == 500
    assert "\n# --- capture ---\n" not in kept and all(w in kept for w in verdict.PANIC + verdict.IMAGE_ERRORS)


def test_a_board_printing_the_cut_count_line_cannot_add_resets():
    forged = "entry 0x403c88ac\n" + verdict.cut_line(99) + "\nI (310) cpu_start: Starting scheduler.\n"
    kept = run.evidence(forged)
    assert verdict.judge(kept)["resets"] == 0 and verdict.judge(kept)["verdict"] == verdict.BOOTS, kept
    assert verdict.judge(run.evidence(CHATTER + forged))["resets"] == 0


# --- 6. a short 206 for a range the file still covers is unreadable -------------------------------------------------
def _probe(monkeypatch, table_body, table_range):
    def urlopen(req, timeout):
        if req.headers["Range"].startswith("bytes=0-"):
            return _Resp(req.full_url, APP[:16], content_range="bytes 0-15/4194304")
        return _Resp(req.full_url, table_body, content_range=table_range)
    monkeypatch.setattr(feeder.urllib.request, "urlopen", urlopen)
    return feeder.probe_http(APP_URL)


def test_a_206_shorter_than_the_range_asked_for_is_unreadable(monkeypatch):
    assert _probe(monkeypatch, b"\xaa", "bytes 32768-32768/4194304") == ("unreadable", None)
    assert _probe(monkeypatch, b"\xaa", "bytes 32768-32768/*") == ("unreadable", None)
    assert _probe(monkeypatch, b"\xaa", "bytes 32768-32768/32769") == ("app", 9)      # the file ends there


# --- 7. the restore reservation is never earlier than the restore ---------------------------------------------------
def test_the_hourly_restore_reservation_is_rounded_up_to_the_second(tmp_path):
    rig = Rig(tmp_path, [DOWNLOAD_MODE, DOWNLOAD_MODE, CLEAN])
    st, lb = _stranded(), _lab(tmp_path, rig)
    assert service.canary_ok(lb, st, now=T0 + timedelta(milliseconds=900)) is False
    assert st["restore_tried"] == {SERIAL: "2026-12-15T09:00:01Z"}
    assert service.canary_ok(lb, st, now=T0 + timedelta(hours=1, milliseconds=100)) is False    # 3599.2 s on
    assert len(rig.flashed) == 1
    assert service.canary_ok(lb, st, now=T0 + timedelta(hours=1, seconds=1)) is True
    assert len(rig.flashed) == 2
