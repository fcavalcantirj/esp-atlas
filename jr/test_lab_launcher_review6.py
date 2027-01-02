"""#2827's sixth review: the lab's own lines are no app output, a wrapped quoted secret, a read past the window, the
restore hour counted from the parking flash, a cached refusal outliving the opt-in. Every effect is a fake."""
from __future__ import annotations

import sys
import types
from datetime import timedelta

from lab import run, service, verdict
from test_lab import CLEAN, SERIAL, Rig
from test_lab_launcher import ADV, DOWNLOAD_MODE, GLIDE, REL, REPOS, T0, _lab, _stranded, feed

LATE_BOOT = "rst:0x1 (POWERON)\nentry 0x403c88ac\nI (310) cpu_start: Starting scheduler on PRO CPU.\n"


# --- 1. the lab's truncation lines are not the app's output -------------------------------------------------------
def test_a_capped_entry_followed_only_by_blanks_is_not_booted_by_the_labs_own_lines():
    full = "rst:0x1 (POWERON)\nentry 0x403c88ac\n" + " " * (30 * 1024)
    kept = run.evidence(full)
    assert run.TRUNCATED.decode() in kept and verdict.cut_line(0) in kept, kept[-200:]
    assert verdict.judge(full)["verdict"] == verdict.judge(kept)["verdict"] == verdict.INCONCLUSIVE, kept[-200:]


# --- 2. a quoted secret wrapped onto a second line is redacted through its closing quote --------------------------
def test_a_quoted_secret_wrapped_onto_a_second_line_never_reaches_the_log():
    text = '{"api_key":"sk-abc123\ndef456ghi"}\n' + CLEAN
    kept = run.evidence(text)
    assert "sk-abc123" not in kept and "def456ghi" not in kept and "[redacted]" in kept, kept[:200]
    assert verdict.judge(kept)["verdict"] == verdict.judge(text)["verdict"]


def test_an_open_quote_keeps_every_reset_and_entry_line_it_swallows():
    text = ("entry 0x403c88ac\nI (100) app: twenty chars of app output\n"
            '{"password":"hunter2\nrst:0x3 (RTC_SW_SYS_RST)\nentry 0x403c88ac\n')   # the last boot printed nothing
    kept = run.evidence(text)
    assert "hunter2" not in kept, kept
    assert verdict.judge(kept)["resets"] == verdict.judge(text)["resets"] == 1, kept
    assert verdict.judge(kept)["verdict"] == verdict.judge(text)["verdict"] == verdict.INCONCLUSIVE, kept


# --- 3. no serial read lasts past the capture window --------------------------------------------------------------
class _Port:
    """A serial port whose read waits its whole timeout and hands back what arrived inside it."""
    def __init__(self, clock, arrivals):
        self.clock, self.arrivals, self.timeout, self.reads = clock, arrivals, None, 0

    def open(self):
        pass

    def close(self):
        pass

    def read(self, n):
        self.reads += 1
        if self.reads == 1:
            self.clock[0] = 29.8                                       # the runner busy until 29.8 s
            return b""
        t0 = self.clock[0]
        self.clock[0] += self.timeout
        return b"".join(data for at, data in self.arrivals if t0 <= at < self.clock[0])


def _fake_serial(monkeypatch, clock, arrivals):
    port = _Port(clock, arrivals)
    mod = types.ModuleType("serial")
    mod.Serial = lambda: port
    monkeypatch.setitem(sys.modules, "serial", mod)
    monkeypatch.setattr(run.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(run.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    return port


def test_the_app_capture_never_reads_output_sent_after_its_window(monkeypatch):
    clock = [0.0]
    _fake_serial(monkeypatch, clock, [(30.1, LATE_BOOT.encode())])
    fx = run.RealEffects({}, chip="esp32s3", serial=SERIAL)
    monkeypatch.setattr(fx, "port_by_serial", lambda serial: "app-port")
    monkeypatch.setattr(fx, "usb", lambda serial: GLIDE)
    text, _samples = fx.capture_app(SERIAL, 30, 115200)
    assert text == "" and clock[0] <= 30.0, (text, clock)


def test_the_app_capture_keeps_output_sent_inside_its_window(monkeypatch):
    clock = [0.0]
    _fake_serial(monkeypatch, clock, [(29.9, LATE_BOOT.encode())])
    fx = run.RealEffects({}, chip="esp32s3", serial=SERIAL)
    monkeypatch.setattr(fx, "port_by_serial", lambda serial: "app-port")
    monkeypatch.setattr(fx, "usb", lambda serial: GLIDE)
    assert fx.capture_app(SERIAL, 30, 115200)[0] == LATE_BOOT


def test_the_serial_capture_never_reads_output_sent_after_its_window(monkeypatch):
    clock = [0.0]
    _fake_serial(monkeypatch, clock, [(30.1, LATE_BOOT.encode())])
    text = run.RealEffects({}, chip="esp32s3").capture("port", 30, 115200)
    assert text == "" and clock[0] <= 30.0, (text, clock)


# --- 4. the restore hour counts from the parking flash itself -----------------------------------------------------
class _SlowRig(Rig):
    """A board whose port recovery takes 30 s before the parking flash, and whose flash takes 20 s."""
    def __init__(self, tmp, captures, clock):
        super().__init__(tmp, captures)
        self.clock = clock

    def port_present(self, port):
        self.clock[0] += timedelta(seconds=30)
        return True

    def flash(self, port, offset, path):
        self.clock[0] += timedelta(seconds=20)
        return super().flash(port, offset, path)


def test_the_hourly_restore_reservation_is_renewed_when_the_parking_flash_ends(tmp_path):
    clock = [T0]
    rig = _SlowRig(tmp_path, [DOWNLOAD_MODE, DOWNLOAD_MODE, CLEAN], clock)
    st, lb, saved = _stranded(), _lab(tmp_path, rig), []
    assert service.canary_ok(lb, st, now=lambda: clock[0], save=lambda: saved.append(dict(st["restore_tried"]))) \
        is False
    assert st["restore_tried"] == {SERIAL: "2026-12-15T09:00:50Z"}                 # the flash ended at 09:00:50
    assert saved[0] == {SERIAL: "2026-12-15T09:00:00Z"} and saved[-1] == st["restore_tried"], saved
    clock[0] = T0 + timedelta(hours=1, seconds=1)                                    # a restart at 10:00:01
    assert service.canary_ok(lb, st, now=lambda: clock[0]) is False and len(rig.flashed) == 1
    clock[0] = T0 + timedelta(hours=1, seconds=50)
    assert service.canary_ok(lb, st, now=lambda: clock[0]) is True and len(rig.flashed) == 2


# --- 5. a cached refusal decided over app images ends with the opt-in ---------------------------------------------
def _undigested(repo):
    """marauder's release with GitHub's digest gone: over its app images, pick() refuses it no_digest."""
    rel = REL["releases"].get(repo)
    if repo != REPOS["marauder"]:
        return rel
    return {**rel, "assets": [{k: v for k, v in a.items() if k != "digest"} for a in rel["assets"]]}


def test_a_refusal_decided_with_the_opt_in_is_decided_again_once_it_is_withdrawn():
    opted = feed(releases=_undigested)
    assert [(x["recipe"], x["reason"]) for x in opted["refused"]] == [("m5cardputer-adv__marauder", "no_digest")]
    q = feed(board=ADV, previous=opted, releases=_undigested)                    # compose_apps withdrawn, same tag
    assert [(x["recipe"], x["reason"]) for x in q["refused"]] == [("m5cardputer-adv__marauder", "app_only")]
    assert [(x["recipe"], x["reason"]) for x in feed(previous=q, releases=_undigested)["refused"]] == \
        [("m5cardputer-adv__marauder", "no_digest")]                              # and back with the opt-in
