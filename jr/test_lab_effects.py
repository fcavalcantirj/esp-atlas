"""jr/lab/run.py's RealEffects against fakes of pyserial and esptool, from the first live run on the Cardputer-ADV
(2026-11-30, the author's probe): the lab said "the parking image did not boot" while the board printed its marker
11 times in 15 s.
- pyserial asserts DTR and RTS on open; on the ESP32-S3's USB-serial-JTAG that holds the chip in reset, so the capture
  read nothing. The port must open with DTR and RTS de-asserted, set BEFORE open;
- an esptool call that fails (rc != 0) is not a reset: the ladder moves on;
- the chip is the board's, never empty;
- a lab problem names the step that failed (fetch, flash, reset, capture, marker)."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from lab import run
from test_lab import CLEAN, ITEM, LOOP, Rig, board_entry, lab


class FakeSerial:
    opened = []

    def __init__(self, port=None, baudrate=9600, timeout=None, **kw):
        self._port, self.baudrate, self.timeout = port, baudrate, timeout
        self.dtr = self.rts = True                     # pyserial's defaults
        self._open = False
        self.chunks = [b"Press the button to enter the Launcher!\n"] * 3
        if port is not None:
            self.open()

    @property
    def port(self):
        return self._port

    @port.setter
    def port(self, value):
        self._port = value

    def open(self):
        type(self).opened.append({"port": self._port, "dtr": self.dtr, "rts": self.rts, "baud": self.baudrate})
        self._open = True

    def read(self, n):
        return self.chunks.pop(0) if self.chunks else b""

    def close(self):
        self._open = False

    def __enter__(self):
        if not self._open:
            self.open()
        return self

    def __exit__(self, *a):
        self.close()


@pytest.fixture
def fake_serial(monkeypatch):
    FakeSerial.opened = []
    mod = types.ModuleType("serial")
    mod.Serial = FakeSerial
    monkeypatch.setitem(sys.modules, "serial", mod)
    return FakeSerial


def test_the_capture_opens_with_dtr_and_rts_released(fake_serial, tmp_path, monkeypatch):
    fx = run.RealEffects({"JR_LAB_SERIAL_DIR": str(tmp_path)}, chip="esp32s3")
    monkeypatch.setattr(run, "CAPTURE_POLL", 0.0)
    text = fx.capture("port-x", 0.2, 115200)
    assert fake_serial.opened and all(o["dtr"] is False and o["rts"] is False for o in fake_serial.opened)
    assert "Press the button" in text


def test_the_chip_is_required_and_is_the_boards():
    with pytest.raises(ValueError):
        run.RealEffects({}, chip="")
    assert run.RealEffects({}, chip="esp32s3").chip == "esp32s3"


def test_a_failed_esptool_reset_is_not_a_reset(tmp_path, monkeypatch):
    (tmp_path / "port-x").write_text("")                                   # the port exists
    fx = run.RealEffects({"JR_LAB_SERIAL_DIR": str(tmp_path)}, chip="esp32s3")
    monkeypatch.setattr(fx, "_esptool", lambda port, *a: 2)
    assert fx.reset("port-x", "esptool_hard_reset") is False
    monkeypatch.setattr(fx, "_esptool", lambda port, *a: 0)
    assert fx.reset("port-x", "esptool_hard_reset") is True


@pytest.mark.parametrize("captures,port_back,why", [
    ([""], True, "capture: 0 chars"),
    ([CLEAN.replace("Press the button to enter the Launcher!", "hello")], True, "marker"),
    ([LOOP], True, "broken"),
    ([CLEAN], False, "reset"),
])
def test_a_failing_canary_names_the_step(tmp_path, captures, port_back, why):
    rig = Rig(tmp_path, captures, port_back=port_back)
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r")
    assert res["verdict"] == "needs_operator" and why in res["reason"], res["reason"]


def test_a_failed_flash_names_the_step(tmp_path):
    rig = Rig(tmp_path, [CLEAN, CLEAN, CLEAN])
    rig.flash = lambda port, offset, path: (2, "A fatal error occurred: Failed to connect")
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r")
    assert res["verdict"] == "needs_operator" and "flash" in res["reason"] and "exit 2" in res["reason"]
