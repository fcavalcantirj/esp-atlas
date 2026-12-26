"""The lab tests Launcher-style app images without stranding the bench (SPEC-coverage-verification.md, amendment
2026-12-14 "Launcher apps"; the spike: GLIDE 4.0 on the Cardputer-ADV, LEDGER 095).

- an `app_only` release on a board that opts in (`compose_apps: true`) is queued as `parking[0:slot] + app`, after every
  merged item; not opted in, it is refused as before;
- the lab composes, validates the composition as a merged image, flashes it at 0x0, and judges an app that took the USB
  port over by its own USB device (the board's serial under a new descriptor), from lines the log carries;
- `touch_1200` is aimed at the board's USB serial; parking goes back after a takeover; an item after which parking could
  not be restored is parked after one run, named in the strand reason;
- a composed result never publishes a flash rail, cites `installed_with`, and main's check_lab passes it.

Every effect is a fake: no port, no board, no network.
"""
from __future__ import annotations

import errno
import hashlib
import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

import check_lab
import esp_image
from lab import boards, feeder, publish, run, service, verdict
from test_lab import CLEAN, LOOP, PARK, PARK_SHA, PARK_URL, REAL_LAUNCHER, REAL_LOOP, SERIAL, Rig, board_entry

JR = Path(__file__).resolve().parent
FX = JR / "fixtures"
APP = (FX / "esp_image" / "app_esp32s3_no_sha256.bin").read_bytes()          # an intact esp32s3 app image, no table
APP_SHA = hashlib.sha256(APP).hexdigest()
APP_URL = "https://github.com/o/glide/releases/download/v4.0/GLIDE.bin"
COMPOSED = PARK[:0x10000] + APP
COMPOSED_SHA = hashlib.sha256(COMPOSED).hexdigest()
ESP32_APP = (FX / "esp_image" / "merged_bootloader_0x1000.bin").read_bytes()[0x10000:]
BASE = (JR.parent / "scripts" / "fixtures" / "lab" / "base_recipe.md").read_text()
JTAG = ("303a", "1001", 2)
GLIDE = ("303a", "474c", 3)

APP_ITEM = {"recipe": "m5cardputer-adv__fw", "board": "m5cardputer-adv", "version": "v4.0", "asset_url": APP_URL,
            "sha256": APP_SHA, "offset": "0x10000", "compose": "parking"}


def composing_entry(**kw):
    return board_entry(compose_apps=True, **kw)


def takeover(dev=GLIDE, *, window=30, first_absent=1):
    """The spike's USB story: the JTAG gone at the flash, the app's own device from t=2 s for the whole window."""
    return [(float(t), None if t <= first_absent else dev) for t in range(1, window + 1)]


# --- the composition (jr/esp_image.py) -------------------------------------------------------------------------------
def test_the_slot_is_the_parking_images_single_app_partition():
    assert esp_image.app_slot(PARK[0x8000:0x8000 + 0xC00]) == {"offset": 0x10000, "size": 0x100000, "name": "factory"}
    two = (FX / "esp_image" / "merged_esp32_two_apps.bin").read_bytes()[0x8000:0x8C00]
    assert "reason" in esp_image.app_slot(two) and "2 app partitions" in esp_image.app_slot(two)["reason"]
    assert "reason" in esp_image.app_slot(b"\xff" * 0xC00)


def test_compose_writes_the_app_into_the_slot_and_validates_the_whole_as_a_merged_image():
    c = esp_image.compose(PARK, APP, chip="esp32s3", flash_bytes=8 << 20)
    assert c["status"] == esp_image.MERGED_TARGET, c["reasons"]
    assert c["data"] == COMPOSED and c["sha256"] == COMPOSED_SHA and (c["slot"], c["size"]) == (0x10000, 0x100000)


@pytest.mark.parametrize("app,why", [
    (APP + b"\xff" * 0x100000, "does not fit"),                       # longer than the 1 MiB slot
    (ESP32_APP, "esp32s3"),                                           # an app for another chip
    (APP[:100], "not an intact"),                                     # truncated
])
def test_compose_refuses_what_it_cannot_prove(app, why):
    c = esp_image.compose(PARK, app, chip="esp32s3", flash_bytes=8 << 20)
    assert c["status"] == esp_image.NEEDS_REVIEW and why in "; ".join(c["reasons"]), c["reasons"]


# --- the queue (jr/lab/feeder.py) -------------------------------------------------------------------------------------
REL = json.loads((FX / "lab" / "releases.json").read_text())
ADV = {"serial": "S", "board": "m5cardputer-adv", "soc": "esp32-s3", "asset_words": ["cardputeradv", "cpadv"],
       "parking": {"url": PARK_URL}}
RECIPES = [{"id": "m5cardputer-adv__unigeek", "board": "m5cardputer-adv", "firmware": "unigeek", "tested": None},
           {"id": "m5cardputer-adv__cardbuddy", "board": "m5cardputer-adv", "firmware": "cardbuddy", "tested": None},
           {"id": "m5cardputer-adv__marauder", "board": "m5cardputer-adv", "firmware": "marauder", "tested": None}]
REPOS = {"unigeek": "lshaf/unigeek", "cardbuddy": "o/cardbuddy", "marauder": "o/marauder"}
STARS = {"unigeek": 95, "cardbuddy": 400, "marauder": 9000}
SLOT = {"offset": 0x10000, "size": 0x150000, "name": "app0"}
NOW = datetime(2026, 12, 15, 5, tzinfo=timezone.utc)


def probe(url):
    k = REL["probe"].get(url)
    return (k[0], k[1]) if k else ("unreadable", None)


def feed(board=None, slot=lambda url: SLOT, **kw):
    args = dict(recipes=RECIPES, boards={"boards": [board or {**ADV, "compose_apps": True}]}, repos=REPOS, stars=STARS,
                results=set(), previous=None, releases=lambda r: REL["releases"].get(r), probe=probe, now=NOW,
                order=None, slot=slot)
    args.update(kw)
    return feeder.build_queue(**args)


def test_an_app_only_release_on_an_opted_in_board_is_a_composed_item_after_every_merged_item():
    q = feed()
    assert [i["recipe"] for i in q["items"]] == ["m5cardputer-adv__cardbuddy", "m5cardputer-adv__unigeek",
                                                 "m5cardputer-adv__marauder"]      # 9000 stars, still last
    app = q["items"][-1]
    assert app["compose"] == "parking" and app["offset"] == "0x10000" and app["sha256"] == "8" * 64
    assert app["asset_name"] == "esp32_marauder_v1_21_0_m5cardputer_adv.bin" and q["refused"] == []
    assert all("compose" not in i and i["offset"] == "0x0" for i in q["items"][:2])


def test_not_opted_in_means_refused_app_only_as_today_and_the_slot_is_never_read():
    reads = []
    q = feed(board=ADV, slot=lambda url: reads.append(url) or SLOT)
    assert q["refused"] == [{"recipe": "m5cardputer-adv__marauder", "release": "v1.21.0", "reason": "app_only"}]
    assert reads == [] and all("compose" not in i for i in q["items"])
    q2 = feed(board={**ADV, "compose_apps": False}, slot=lambda url: reads.append(url) or SLOT)
    assert [r["reason"] for r in q2["refused"]] == ["app_only"] and reads == []


def test_an_app_only_refusal_is_probed_again_once_the_board_opts_in():
    before = feed(board=ADV)
    q = feed(previous=before)
    assert "m5cardputer-adv__marauder" in [i["recipe"] for i in q["items"]] and q["refused"] == []


def test_the_slot_is_read_once_per_feed_from_the_boards_parking_image():
    reads = []
    feed(slot=lambda url: reads.append(url) or SLOT)
    assert reads == [PARK_URL]


@pytest.mark.parametrize("answer,reason", [(None, "parking_unreadable"),
                                           ({"reason": "2 app partitions in the parking table"}, "no_parking_slot")])
def test_a_slot_the_feed_cannot_read_refuses_the_release_and_the_next_feed_tries_again(answer, reason):
    q = feed(slot=lambda url: answer)
    assert {"recipe": "m5cardputer-adv__marauder", "release": "v1.21.0", "reason": reason} in q["refused"]
    assert reason in feeder.TRANSIENT
    again = feed(previous=q)
    assert "m5cardputer-adv__marauder" in [i["recipe"] for i in again["items"]]


def test_a_composed_item_is_kept_while_its_slot_holds_and_dropped_when_the_board_opts_out():
    first = feed()
    calls = []
    kept = feed(previous=first, probe=lambda u: calls.append(u) or probe(u))
    assert calls == [] and kept["items"] == first["items"]
    moved = feed(previous=first, slot=lambda url: {**SLOT, "offset": 0x20000})
    assert [i["offset"] for i in moved["items"] if i.get("compose")] == ["0x20000"]
    out = feed(board=ADV, previous=first)
    assert all("compose" not in i for i in out["items"])
    assert {"recipe": "m5cardputer-adv__marauder", "release": "v1.21.0", "reason": "app_only"} in out["refused"]


class _Resp:
    """An HTTP answer to a range request: 206 with the Content-Range the server served, or a 200 with the whole file."""
    def __init__(self, url, body, *, status=206, content_range=None):
        self.url, self.body, self.status = url, body, status
        self.headers = {"Content-Range": content_range} if content_range else {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n):
        return self.body[:n]

    def geturl(self):
        return self.url


def test_the_feed_reads_the_slot_with_one_range_request_on_the_table(monkeypatch):
    seen = []

    def urlopen(req, timeout):
        seen.append(req.headers["Range"])
        return _Resp(req.full_url, PARK[0x8000:0x8C00], content_range=f"bytes 32768-35839/{len(PARK)}")
    monkeypatch.setattr(feeder.urllib.request, "urlopen", urlopen)
    assert feeder.slot_http(PARK_URL) == {"offset": 0x10000, "size": 0x100000, "name": "factory"}
    assert seen == [f"bytes={0x8000}-{0x8000 + 0xC00 - 1}"]

    def down(req, timeout):
        raise OSError("timed out")
    monkeypatch.setattr(feeder.urllib.request, "urlopen", down)
    assert feeder.slot_http(PARK_URL) is None
    assert feeder.slot_http("https://evil.example/p.bin") is None


@pytest.mark.parametrize("resp", [
    lambda url: _Resp(url, PARK, status=200),                                         # #2827's review: Range ignored
    lambda url: _Resp(url, PARK[0:0xC00], content_range=f"bytes 0-3071/{len(PARK)}"),  # another range than asked
    lambda url: _Resp(url, PARK[0x8000:0x8C00]),                                      # a 206 that names no range
])
def test_bytes_that_are_not_the_requested_range_are_unreadable_never_a_table(monkeypatch, resp):
    monkeypatch.setattr(feeder.urllib.request, "urlopen", lambda req, timeout: resp(req.full_url))
    assert feeder.slot_http(PARK_URL) is None                                         # parking_unreadable: the next feed
    assert feeder.probe_http(PARK_URL) == ("unreadable", None)                        # retries, never "no slot" / "app"


def test_a_200_for_a_range_from_byte_0_is_those_bytes(monkeypatch):
    monkeypatch.setattr(feeder.urllib.request, "urlopen", lambda req, timeout: _Resp(req.full_url, PARK, status=200))
    assert feeder._range(PARK_URL, 0, 16) == PARK[:16]


# --- the board list -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kw", [{"compose_apps": "yes"}, {"compose_apps": True, "reset_ladder": ["esptool_hard_reset"]}])
def test_an_opt_in_needs_a_bool_and_the_touch_rung(tmp_path, kw):
    p = tmp_path / "b.json"
    p.write_text(json.dumps({"boards": [board_entry(**kw)]}))
    with pytest.raises(ValueError):
        boards.load(p)
    p.write_text(json.dumps({"boards": [composing_entry()]}))
    assert boards.load(p)["boards"][0]["compose_apps"] is True


# --- the USB rule (jr/lab/verdict.py) -------------------------------------------------------------------------------
def block(before=JTAG, samples=None, window=30):
    return verdict.usb_block(before, takeover() if samples is None else samples, every=1.0, window=window)


def test_the_usb_lines_have_the_specs_format():
    lines = block(samples=[(1.0, None), (2.0, GLIDE)], window=2)
    assert lines == ["# usb before 303a:1001 devnum 2", "# usb samples 2 every 1.0s for 2s",
                     "# usb t=1.0 absent", "# usb t=2.0 303a:474c devnum 3"]
    assert verdict.usb_block(None, [], every=1.0, window=2)[0] == "# usb before absent"


def test_the_spikes_takeover_boots_by_the_apps_own_usb_device():
    u = verdict.judge_usb(block())
    assert u["verdict"] == verdict.BOOTS and u["reenumerations"] == 1, u


@pytest.mark.parametrize("before,samples,why", [
    (JTAG, [(float(t), ("303a", "1001", 3)) for t in range(1, 31)], "new descriptor"),   # the app kept the JTAG
    (JTAG, [(float(t), None if t <= 11 else GLIDE) for t in range(1, 31)], "10 s"),       # too late
    (JTAG, [(float(t), None if t in (1, 20) else GLIDE) for t in range(1, 31)], "disconnect"),
    (JTAG, [(float(t), None if t == 1 else ("303a", "474c", 3 if t < 15 else 4)) for t in range(1, 31)], "disconnect"),
    (JTAG, takeover(window=20), "window"),                                                # stopped sampling at 20 s
    (None, takeover(), "before"),                                                         # no descriptor to compare
])
def test_anything_else_is_inconclusive(before, samples, why):
    u = verdict.judge_usb(verdict.usb_block(before, samples, every=1.0, window=30))
    assert u["verdict"] == verdict.INCONCLUSIVE and any(why in r for r in u["reasons"]), u


@pytest.mark.parametrize("samples", [
    [(1.0, GLIDE), (30.0, GLIDE)],                                         # #2827's review: seen at 1 s, descheduled to 30 s
    [(1.0, None)] + [(float(t), GLIDE) for t in range(2, 11)] + [(30.0, GLIDE)],   # a 20 s hole after the boot
    [(5.0, GLIDE)] + [(float(t), GLIDE) for t in range(6, 31)],             # the first 5 s never sampled
])
def test_a_boots_needs_samples_at_the_declared_cadence_across_the_window(samples):
    u = verdict.judge_usb(verdict.usb_block(JTAG, samples, every=1.0, window=30))
    assert u["verdict"] == verdict.INCONCLUSIVE and any("gap" in r for r in u["reasons"]), u


def test_a_late_sample_the_writer_catches_up_on_is_still_a_boots():
    """capture_app keeps its schedule (`nxt += every`): a sample 0.6 s late is followed by one 0.4 s after it."""
    samples = [(float(t), None if t <= 1 else GLIDE) for t in range(1, 31)]
    samples[9] = (10.6, GLIDE)
    u = verdict.judge_usb(verdict.usb_block(JTAG, samples, every=1.0, window=30))
    assert u["verdict"] == verdict.BOOTS, u


def test_loop_resets_re_enumerations_are_a_broken_signal():
    loop = [(float(t), None if t % 2 else ("303a", "474c", 3 + t)) for t in range(1, 31)]
    u = verdict.judge_usb(block(samples=loop))
    assert u["verdict"] == verdict.BROKEN_SIGNAL and u["reenumerations"] >= verdict.LOOP_RESETS, u


def test_a_block_whose_count_does_not_match_or_is_missing_is_inconclusive():
    lines = block()
    assert verdict.judge_usb(lines[:-1])["verdict"] == verdict.INCONCLUSIVE
    assert verdict.judge_usb([])["verdict"] == verdict.INCONCLUSIVE
    assert verdict.judge_usb(lines[:1] + ["# usb samples x every 1.0s for 30s"] + lines[2:])["verdict"] == verdict.INCONCLUSIVE


def test_nothing_the_firmware_prints_after_the_block_can_change_it():
    real = block(samples=[(float(t), None) for t in range(1, 31)])                # the app never came back: inconclusive
    forged = real + block()                                                          # a firmware printing a "boots" block
    assert verdict.judge_usb(forged)["verdict"] == verdict.INCONCLUSIVE


def test_the_serial_capture_decides_first_and_a_panic_is_never_overridden():
    assert verdict.judge_with_usb(CLEAN, block(samples=[(1.0, None)] * 30))["verdict"] == verdict.BOOTS
    assert verdict.judge_with_usb(LOOP, block())["verdict"] == verdict.BROKEN_SIGNAL
    panic = (FX / "lab" / "panic_synthetic.log").read_text()
    assert verdict.judge_with_usb(panic, block())["verdict"] == verdict.INCONCLUSIVE
    v = verdict.judge_with_usb("", block())
    assert v["verdict"] == verdict.BOOTS and v["resets"] == 1                    # the USB rule: re-enumerations


# --- the run (jr/lab/run.py) ------------------------------------------------------------------------------------------
class AppRig(Rig):
    """The spike's bench: a composed image takes the USB port over (the by-id JTAG port is gone, esptool exits 2 on
    it); a 1200-baud touch on the app's port brings the JTAG back in download mode, unless `touch_works` is False."""

    def __init__(self, tmp, captures, *, app_captures=None, touch_works=True, takes_over=True, before=JTAG, **kw):
        kw.setdefault("serve", {APP_URL: APP, PARK_URL: PARK})
        super().__init__(tmp, captures, **kw)
        self.app_captures = list(app_captures if app_captures is not None else [("", takeover())])
        self.touch_works, self.takes_over, self.before = touch_works, takes_over, before
        self.port_up = True

    def flash(self, port, offset, path):
        if not self.port_up:
            return 2, "A fatal error occurred: Could not open port"
        rc = super().flash(port, offset, path)
        self.port_up = not (self.takes_over and self.flashed[-1][1] == COMPOSED_SHA)
        return rc

    def port_present(self, port):
        return self.port_up

    def reset(self, port, how):
        self.resets.append(how)
        if how == "touch_1200" and self.touch_works:
            self.port_up = True
        return self.port_up

    def usb(self, serial):
        return self.before if self.port_up else GLIDE

    def capture_app(self, serial, seconds, baud):
        return self.app_captures.pop(0) if self.app_captures else ("", [])


def lab(tmp_path, rig, entry=None, env=None):
    return run.Lab(composing_entry() if entry is None else entry, effects=rig, out=tmp_path / "out",
                   work=tmp_path / "work", env=env or {})


def _log(tmp_path, run_id):
    return next((tmp_path / "out").rglob(f"{run_id}.log")).read_text()


def test_a_composed_item_is_flashed_whole_at_0x0_and_boots_by_its_usb_device(tmp_path):
    rig = AppRig(tmp_path, [CLEAN, CLEAN])                       # canary before, canary after
    res = lab(tmp_path, rig).run_item(APP_ITEM, run_id="20261215T050000Z")
    assert res["verdict"] == "boots" and res["resets"] == 1, res
    assert rig.flashed == [("0x0", COMPOSED_SHA), ("0x0", PARK_SHA)]
    assert "touch_1200" in rig.resets                           # parking went back through the touch
    r = res["result"]
    assert r["offset"] == "0x10000" and r["sha256"] == APP_SHA and r["asset_url"] == APP_URL
    assert r["installed_with"] == {"url": PARK_URL, "sha256": PARK_SHA} and "operator" not in res
    log = _log(tmp_path, "20261215T050000Z")
    assert f"# composed parking {PARK_URL} sha256 {PARK_SHA} slot 0x10000 size 0x100000 composed_sha256 {COMPOSED_SHA}" in log
    assert "# usb before 303a:1001 devnum 2" in log and "# usb t=2.0 303a:474c devnum 3" in log
    assert not list((tmp_path / "work").rglob("*.bin"))


def test_the_written_log_is_re_judged_the_same_from_the_log_alone(tmp_path):
    rig = AppRig(tmp_path, [CLEAN, CLEAN])
    lab(tmp_path, rig).run_item(APP_ITEM, run_id="r1")
    first = _log(tmp_path, "r1").split(check_lab.CAPTURE_SEPARATOR)[0]
    body = "\n".join(ln for ln in first.splitlines() if not ln.startswith("# "))
    assert verdict.judge_with_usb(body, first.splitlines())["verdict"] == verdict.BOOTS


@pytest.mark.parametrize("item,entry,why", [
    (APP_ITEM, board_entry(), "compose_apps"),                                   # the board does not opt in
    ({**APP_ITEM, "offset": "0x20000"}, None, "slot"),                           # the parking image's slot is 0x10000
    ({**APP_ITEM, "compose": "other"}, None, "compose"),
    ({**APP_ITEM, "compose": None}, None, "0x0"),                                # an app alone is never flashed
])
def test_a_composed_item_the_lab_cannot_prove_is_refused_and_nothing_is_flashed(tmp_path, item, entry, why):
    rig = AppRig(tmp_path, [CLEAN], serve={APP_URL: APP, PARK_URL: PARK})
    res = lab(tmp_path, rig, entry=entry).run_item(item, run_id="r1")
    assert res["verdict"] == "refused" and res["refusal"] == "item" and why in res["reason"], res
    assert rig.flashed == []


def test_an_app_too_big_for_the_slot_is_refused(tmp_path):
    big = APP + b"\xff" * 0x100000
    rig = AppRig(tmp_path, [CLEAN], serve={APP_URL: big, PARK_URL: PARK})
    res = lab(tmp_path, rig).run_item({**APP_ITEM, "sha256": hashlib.sha256(big).hexdigest()}, run_id="r1")
    assert res["verdict"] == "refused" and "fit" in res["reason"] and rig.flashed == []


def test_an_item_after_which_parking_could_not_be_restored_is_named_for_the_operator(tmp_path):
    rig = AppRig(tmp_path, [CLEAN], touch_works=False)
    res = lab(tmp_path, rig).run_item(APP_ITEM, run_id="r1")
    assert rig.flashed == [("0x0", COMPOSED_SHA)] and rig.resets[-2:] == ["esptool_hard_reset", "touch_1200"]
    assert res["verdict"] == "boots" and "restore" in res["operator"], res     # the app booted; the bench did not


def test_a_usb_boot_loop_is_broken_only_when_a_second_flash_reproduces_it(tmp_path):
    loop = [(float(t), None if t % 2 else ("303a", "474c", 3 + t)) for t in range(1, 31)]
    rig = AppRig(tmp_path, [CLEAN, CLEAN, CLEAN], app_captures=[("", loop), ("", loop)])
    res = lab(tmp_path, rig).run_item(APP_ITEM, run_id="r1")
    assert res["verdict"] == "broken" and [s for _, s in rig.flashed] == [COMPOSED_SHA, PARK_SHA, COMPOSED_SHA, PARK_SHA]


def test_a_merged_item_still_runs_as_before_on_an_opted_in_board(tmp_path):
    from test_lab import ITEM, SHA
    rig = Rig(tmp_path, [CLEAN, CLEAN, CLEAN])
    res = lab(tmp_path, rig).run_item(ITEM, run_id="r1")
    assert res["verdict"] == "boots" and [s for _, s in rig.flashed] == [SHA, PARK_SHA]
    assert "installed_with" not in res["result"] and "# composed" not in _log(tmp_path, "r1")


# --- the runner's effects (RealEffects) ------------------------------------------------------------------------------
def _sysfs(root: Path, devices: dict):
    for name, attrs in devices.items():
        d = root / name
        d.mkdir(parents=True)
        for k, v in attrs.items():
            (d / k).write_text(f"{v}\n")
    return root


def test_the_usb_device_is_found_by_its_serial_hex_digits_under_an_injectable_sysfs_root(tmp_path):
    root = _sysfs(tmp_path / "usb", {
        "1-1": {"serial": "0001", "idVendor": "10c4", "idProduct": "ea60", "devnum": "5"},
        "1-2": {"serial": "70AF09DFB4FC", "idVendor": "303a", "idProduct": "474c", "devnum": "3",
                "product": "GLIDE", "manufacturer": "Atomic Creations"},
        "1-2:1.0": {"bInterfaceClass": "02"}})
    fx = run.RealEffects({"JR_LAB_USB_DIR": str(root)}, chip="esp32s3", serial="70:AF:09:DF:B4:FC")
    assert fx.usb("70:AF:09:DF:B4:FC") == ("303a", "474c", 3)
    (root / "1-2" / "serial").write_text("70:AF:09:DF:B4:FC\n")                  # the JTAG spells it with colons
    assert fx.usb("70:AF:09:DF:B4:FC") == ("303a", "474c", 3)
    assert fx.usb("11:22:33:44:55:66") is None


def test_the_apps_port_is_found_by_serial_under_the_serial_directory(tmp_path):
    sd = tmp_path / "by-id"
    sd.mkdir()
    (sd / "usb-Silicon_Labs_CP2102_USB_to_UART_Bridge_Controller_0001-if00-port0").write_text("")
    fx = run.RealEffects({"JR_LAB_SERIAL_DIR": str(sd)}, chip="esp32s3", serial="70:AF:09:DF:B4:FC")
    assert fx.port_by_serial("70:AF:09:DF:B4:FC") is None
    (sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00").write_text("")
    assert fx.port_by_serial("70:AF:09:DF:B4:FC") == "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00"


class TouchSerial:
    opened = []
    fail = None

    def __init__(self, port=None, baudrate=9600, timeout=None, **kw):
        self._port, self.baudrate, self.timeout, self.dtr, self.rts = port, baudrate, timeout, True, True

    @property
    def port(self):
        return self._port

    @port.setter
    def port(self, v):
        self._port = v

    def open(self):
        type(self).opened.append({"port": self._port, "baud": self.baudrate, "dtr": self.dtr, "rts": self.rts})

    def read(self, n):
        return b""

    def close(self):
        if type(self).fail:
            raise type(self).fail


@pytest.fixture
def touch_serial(monkeypatch):
    TouchSerial.opened, TouchSerial.fail = [], None
    mod = types.ModuleType("serial")
    mod.Serial = TouchSerial
    monkeypatch.setitem(sys.modules, "serial", mod)
    monkeypatch.setattr(run.time, "sleep", lambda s: None)
    return TouchSerial


def test_touch_1200_is_aimed_at_the_port_carrying_the_boards_serial(tmp_path, touch_serial, monkeypatch):
    sd = tmp_path / "by-id"
    sd.mkdir()
    jtag = "usb-Espressif_USB_JTAG_serial_debug_unit_70:AF:09:DF:B4:FC-if00"
    (sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00").write_text("")
    fx = run.RealEffects({"JR_LAB_SERIAL_DIR": str(sd)}, chip="esp32s3", serial="70:AF:09:DF:B4:FC")
    monkeypatch.setattr(fx, "port_present", lambda port: (sd / port).exists())
    touch_serial.fail = OSError(errno.EPROTO, "Protocol error")                    # the board reset mid-ioctl
    assert fx.reset(jtag, "touch_1200") is False                                    # the JTAG did not come back here
    (o,) = touch_serial.opened
    assert o == {"port": str(sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00"), "baud": 1200, "dtr": False,
                 "rts": False}
    (sd / jtag).write_text("")
    assert fx.reset(jtag, "touch_1200") is True


@pytest.mark.parametrize("back_at,came_back", [(3.0, True), (11.5, True), (12.5, False)])
def test_touch_1200_waits_for_the_rom_port_past_its_two_second_settle(tmp_path, touch_serial, monkeypatch, back_at,
                                                                       came_back):
    """#2827's review asked: the ROM port back 3 s after the touch (the spike: within 4 s). The touch settles 2 s, then
    port_present polls up to PORT_WAIT_SECONDS more, so the port counts until 2 + 10 s; later, the rung failed."""
    sd = tmp_path / "by-id"
    sd.mkdir()
    jtag = "usb-Espressif_USB_JTAG_serial_debug_unit_70:AF:09:DF:B4:FC-if00"
    (sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00").write_text("")
    clock = [0.0]

    def sleep(s):
        clock[0] += s
        if clock[0] >= back_at and not (sd / jtag).exists():
            (sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00").unlink()
            (sd / jtag).write_text("")                                     # the app let go, the ROM enumerated
    monkeypatch.setattr(run.time, "sleep", sleep)
    monkeypatch.setattr(run.time, "monotonic", lambda: clock[0])
    fx = run.RealEffects({"JR_LAB_SERIAL_DIR": str(sd)}, chip="esp32s3", serial="70:AF:09:DF:B4:FC")
    assert fx.reset(jtag, "touch_1200") is came_back


def test_the_app_capture_follows_the_serial_and_samples_its_usb_device(tmp_path, monkeypatch):
    from test_lab_effects import FakeSerial
    FakeSerial.opened = []
    mod = types.ModuleType("serial")
    mod.Serial = FakeSerial
    monkeypatch.setitem(sys.modules, "serial", mod)
    sd = tmp_path / "by-id"
    sd.mkdir()
    (sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00").write_text("")
    root = _sysfs(tmp_path / "usb", {"1-2": {"serial": "70AF09DFB4FC", "idVendor": "303a", "idProduct": "474c",
                                             "devnum": "3"}})
    fx = run.RealEffects({"JR_LAB_SERIAL_DIR": str(sd), "JR_LAB_USB_DIR": str(root)}, chip="esp32s3",
                         serial="70:AF:09:DF:B4:FC")
    monkeypatch.setattr(run, "CAPTURE_POLL", 0.0)
    monkeypatch.setattr(run, "USB_SAMPLE_SECONDS", 0.05)
    text, samples = fx.capture_app("70:AF:09:DF:B4:FC", 0.3, 115200)
    assert "Press the button" in text
    assert FakeSerial.opened[0]["port"] == str(sd / "usb-Atomic_Creations_GLIDE_70AF09DFB4FC-if00")
    assert FakeSerial.opened[0]["dtr"] is False and FakeSerial.opened[0]["rts"] is False
    assert len(samples) >= 4 and all(dev == ("303a", "474c", 3) for _, dev in samples)
    assert samples[-1][0] >= 0.3 - 0.05


# --- the service (jr/lab/service.py) ----------------------------------------------------------------------------------
def test_an_item_that_could_not_be_restored_is_parked_after_one_run_and_named_in_the_strand_reason():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    item = {**APP_ITEM, "sha256": APP_SHA}
    res = {"verdict": "inconclusive", "operator": "canary after: restore: the board's port did not come back",
           "result": {"operator": "canary after: restore: the board's port did not come back"}}
    service.record(st, item, res, serial=SERIAL, now="2026-12-15T05:10:00Z")
    assert st["parked"] == {item["recipe"]: APP_SHA}                               # one run, not PARK_AFTER
    assert st["stranded"] == {SERIAL: "2026-12-15T05:10:00Z"}
    assert item["recipe"] in st["stranded_why"][SERIAL] and "restore" in st["stranded_why"][SERIAL]
    assert service.next_item([item], {"boards": [composing_entry()]}, present={SERIAL}, in_flight=set(),
                             state={**st, "stranded": {}}) is None                    # unstranded later: still parked


def test_a_boots_that_left_the_board_unrestored_is_parked_and_strands_the_board_too():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    service.record(st, APP_ITEM, {"verdict": "boots", "result": {"operator": "canary after: x"}}, serial=SERIAL,
                   now="t1")
    assert st["parked"] == {APP_ITEM["recipe"]: APP_SHA} and SERIAL in st["stranded"]


def test_the_service_hands_the_boards_serial_to_the_effects(tmp_path, monkeypatch):
    made = []
    monkeypatch.setattr(run, "RealEffects", lambda env, chip, serial=None: made.append(serial) or object())
    monkeypatch.setattr(run, "Lab", lambda b, effects, **k: types.SimpleNamespace(
        run_item=lambda item, run_id: {"verdict": "inconclusive"}, fx=effects, b=b))
    (tmp_path / "jr").mkdir()
    monkeypatch.setattr(service.lab_boards, "load", lambda p: {"boards": [{"serial": SERIAL, "board": "b1",
                                                                            "port_by_id": "p1", "soc": "esp32-s3"}]})
    (tmp_path / "docs" / "lab").mkdir(parents=True)
    (tmp_path / "docs" / "lab" / "queue.json").write_text(json.dumps({"items": [{**APP_ITEM, "board": "b1"}]}))
    sd = tmp_path / "serial"
    sd.mkdir()
    (sd / "p1").write_text("")
    monkeypatch.setattr(service.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(service, "in_flight_recipes", lambda: set())
    monkeypatch.setattr(feeder, "done_on", lambda clone: set())
    (tmp_path / "work").mkdir()
    env = {"JR_LAB_SERIAL_DIR": str(sd), "JR_LAB_WORK": str(tmp_path / "work")}
    assert service.one_pass(tmp_path, {}, env, now=datetime(2026, 12, 15, 6, tzinfo=timezone.utc)) == "inconclusive"
    assert made == [SERIAL]


# --- the PR (jr/lab/publish.py) and main's re-check -------------------------------------------------------------------
def _composed_result(tmp_path):
    rig = AppRig(tmp_path, [CLEAN, CLEAN])
    res = lab(tmp_path, rig).run_item({**APP_ITEM, "recipe": "m5cardputer-adv__unigeek"}, run_id="20261215T050000Z")
    log = next((tmp_path / "out").rglob("20261215T050000Z.log")).read_text()
    return res["result"], log


def test_a_composed_boots_gets_no_rail_cites_installed_with_and_passes_mains_check_lab(tmp_path):
    result, log = _composed_result(tmp_path)
    url = publish.log_url("a" * 40, result)
    head = publish.apply_tested(BASE, result, url)
    assert "bin_url" not in head and "flash.bin_url" not in head
    assert f"  installed_with:\n    url: '{PARK_URL}'\n    sha256: '{PARK_SHA}'\n" in head
    assert f"- field: tested.installed_with.url\n  url: {PARK_URL}\n" in head
    lab_boards = {"boards": [{"serial": SERIAL, "board": "m5cardputer-adv", "soc": "esp32-s3", "flash_mb": 8,
                              "compose_apps": True, "parking": {"url": PARK_URL, "sha256": PARK_SHA}}]}
    serve = {APP_URL: APP, PARK_URL: PARK, url: log.encode()}
    r = check_lab.check_recipe(BASE, head, boards=lab_boards, fetch=lambda u: serve[u])
    assert r["result"] == check_lab.PASS, r


def test_a_composed_result_on_a_recipe_that_already_carries_a_rail_is_refused(tmp_path):
    result, _ = _composed_result(tmp_path)
    railed = BASE.replace("  method: release-bin\n", f"  method: release-bin\n  bin_url: {APP_URL}\n")
    with pytest.raises(publish.RailConflict, match="composed"):
        publish.apply_tested(railed, result, publish.log_url("a" * 40, result))
    parts = BASE.replace("  method: release-bin\n", f"  method: release-bin\n  parts:\n  - url: {APP_URL}\n    offset: '0x0'\n")
    with pytest.raises(publish.RailConflict, match="composed"):
        publish.apply_tested(parts, result, publish.log_url("a" * 40, result))


# --- round 2: a board an item left without its parking image restores itself after the person's step ---------------
# After G0 plus a replug the board sits in ROM download mode with the candidate still in flash: the stranded canary
# writes the parking image back through _restore (at most once an hour), then judges it. Other strands never flash.
from lab import nudge  # noqa: E402

DOWNLOAD_MODE = "ESP-ROM:esp32s3-20210327\nrst:0x1 (POWERON),boot:0x0 (DOWNLOAD(USB/UART0))\nwaiting for download\n"
UNRESTORED_WHY = ("m5cardputer-adv__fw left the board without its parking image: canary after: restore: the board's "
                  "port did not come back")


def _stranded(why=UNRESTORED_WHY, **extra):
    return {"stranded": {SERIAL: "2026-12-15T05:10:00Z"}, "stranded_why": {SERIAL: why}, "parked": {}, **extra}


def _lab(tmp_path, rig):
    return run.Lab(composing_entry(), effects=rig, out=tmp_path / "o", work=tmp_path / "w", env={})


T0 = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)


def test_the_strand_reason_record_writes_is_the_one_the_canary_restores():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    service.record(st, APP_ITEM, {"verdict": "boots", "result": {"operator": "canary after: x"}}, serial=SERIAL,
                   now="t1")
    assert service.UNRESTORED in st["stranded_why"][SERIAL]


def test_a_board_left_without_its_parking_image_gets_it_written_back_and_is_unstranded(tmp_path):
    rig = Rig(tmp_path, [CLEAN])                                     # in download mode, the port is there
    st = _stranded()
    assert service.canary_ok(_lab(tmp_path, rig), st, now=T0) is True
    assert rig.flashed == [("0x0", PARK_SHA)] and st["restore_tried"] == {SERIAL: "2026-12-15T09:00:00Z"}
    assert not list((tmp_path / "w").rglob("*.bin"))                 # never keep a .bin


def test_no_second_flash_within_the_hour_and_the_canary_still_resets_and_captures(tmp_path):
    rig = Rig(tmp_path, [DOWNLOAD_MODE, DOWNLOAD_MODE, CLEAN])
    st = _stranded()
    lb = _lab(tmp_path, rig)
    assert service.canary_ok(lb, st, now=T0) is False               # written back, the chip still in download mode
    assert service.canary_ok(lb, st, now=datetime(2026, 12, 15, 9, 40, tzinfo=timezone.utc)) is False
    assert rig.flashed == [("0x0", PARK_SHA)] and rig.resets == ["esptool_hard_reset"]    # 9:40: reset and capture
    assert service.canary_ok(lb, st, now=datetime(2026, 12, 15, 10, 1, tzinfo=timezone.utc)) is True   # an hour on
    assert rig.flashed == [("0x0", PARK_SHA)] * 2 and st["restore_tried"] == {SERIAL: "2026-12-15T10:01:00Z"}


@pytest.mark.parametrize("why", ["canary before: capture: 0 chars in 30 s (is the port held in reset?)",
                                 "no full-flash backup with the listed sha256 for this board", ""])
def test_other_strand_reasons_are_never_flashed_by_the_canary(tmp_path, why):
    rig = Rig(tmp_path, [CLEAN])
    assert service.canary_ok(_lab(tmp_path, rig), _stranded(why=why), now=T0) is True
    assert rig.flashed == [] and rig.resets == ["esptool_hard_reset"]


def test_the_restore_waits_for_the_backup_and_parking_checks(tmp_path):
    rig = Rig(tmp_path, [CLEAN], backup=False)
    assert service.canary_ok(_lab(tmp_path, rig), _stranded(), now=T0) is False and rig.flashed == []
    rig = Rig(tmp_path, [CLEAN], serve={PARK_URL: b"not the parking image"})
    assert service.canary_ok(_lab(tmp_path, rig), _stranded(), now=T0) is False and rig.flashed == []


def test_one_pass_unstrands_the_board_once_its_parking_image_is_back(tmp_path, monkeypatch):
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
    saved = []
    assert service.one_pass(tmp_path, st, env, now=T0, save=lambda: saved.append(len(rig.flashed))) == "idle"
    assert st["stranded"] == {} and rig.flashed == [("0x0", PARK_SHA)] and saved == [0]     # saved before the flash


def test_the_nudge_states_the_persons_step_for_that_strand():
    listed = {"boards": [{"serial": SERIAL, "board": "m5cardputer-adv"}]}
    (line,) = nudge.lines({**_stranded(), "nudged": {}}, listed)
    assert ("hold G0 while plugging the board in; the lab writes its parking image back within the hour; if the board "
            "is not back then, unplug it and plug it in once more") in line
    (other,) = nudge.lines({**_stranded(why="canary before: x"), "nudged": {}}, listed)
    assert "hold G0" not in other and "Replug it or restore what is named" in other
    assert nudge.UNRESTORED == service.UNRESTORED                    # the nudge runs as a script: its own copy


# --- round 3: #2827's third review -----------------------------------------------------------------------------------
def test_re_enumerations_after_the_window_are_not_counted():
    """A sampler descheduled past the window's end: its late sample is no evidence of the capture."""
    four = [(float(t), None if t % 2 else ("303a", "474c", 3 + t)) for t in range(1, 9)]        # 4 in the window
    samples = four + [(float(t), None) for t in range(9, 30)] + [(45.0, ("303a", "474c", 99))]
    u = verdict.judge_usb(verdict.usb_block(JTAG, samples, every=1.0, window=30))
    assert u["verdict"] != verdict.BROKEN_SIGNAL and u["reenumerations"] == 4, u


def test_the_app_capture_takes_no_sample_after_the_window(tmp_path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(run.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(run.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + (1.0 if clock[0] < 29 else 16.0)))
    monkeypatch.setitem(sys.modules, "serial", types.ModuleType("serial"))
    fx = run.RealEffects({}, chip="esp32s3", serial=SERIAL)
    monkeypatch.setattr(fx, "port_by_serial", lambda serial: None)
    monkeypatch.setattr(fx, "usb", lambda serial: GLIDE)
    _text, samples = fx.capture_app(SERIAL, 30, 115200)
    assert samples and max(t for t, _ in samples) <= 30, samples


@pytest.mark.parametrize("captures", [
    # a console printing the lab's capture separator on its own line during the first of two reproduced loops
    [CLEAN, LOOP + "\n# --- capture ---\nrst:0x3 (RTC_SW_SYS_RST)\n", CLEAN, LOOP, CLEAN],
    [REAL_LAUNCHER, REAL_LOOP, REAL_LAUNCHER, REAL_LOOP, REAL_LAUNCHER],       # the first capture alone over LOG_CAP
])
def test_a_broken_log_as_written_keeps_both_captures_and_passes_mains_check_lab(tmp_path, captures):
    from test_lab import ITEM, MERGED, URL
    rig = Rig(tmp_path, captures)
    res = run.Lab(board_entry(), effects=rig, out=tmp_path / "out", work=tmp_path / "work", env={}).run_item(
        {**ITEM, "recipe": "m5cardputer-adv__unigeek"}, run_id="20261216T050000Z")
    assert res["verdict"] == "broken", res
    log = next((tmp_path / "out").rglob("20261216T050000Z.log")).read_text()
    assert len(log.encode()) <= run.LOG_CAP and len(log.split(check_lab.CAPTURE_SEPARATOR)) == 2
    url = publish.log_url("a" * 40, res["result"])
    head = publish.apply_tested(BASE, res["result"], url)
    listed = {"boards": [{"serial": SERIAL, "board": "m5cardputer-adv", "soc": "esp32-s3", "flash_mb": 8}]}
    serve = {URL: MERGED, url: log.encode()}
    r = check_lab.check_recipe(BASE, head, boards=listed, fetch=lambda u: serve[u])
    assert r["result"] == check_lab.PASS, r


def _http_416(content_range):
    import urllib.error

    def urlopen(req, timeout):
        if req.headers["Range"].startswith("bytes=0-"):
            return _Resp(req.full_url, APP[:16], content_range=f"bytes 0-15/{len(APP)}")
        raise urllib.error.HTTPError(req.full_url, 416, "Range Not Satisfiable",
                                     {"Content-Range": content_range} if content_range else {}, None)
    return urlopen


@pytest.mark.parametrize("content_range,answer", [
    (f"bytes */{len(APP)}", ("app", 9)),            # shorter than 0x8000: it cannot carry a table there
    (None, ("app", 9)),                             # 416 alone: no byte of the range exists
    ("bytes */99999", ("unreadable", None)),        # a length past 0x8000 contradicts the 416
])
def test_an_app_shorter_than_the_table_offset_is_an_app_not_unreadable(monkeypatch, content_range, answer):
    assert len(APP) <= 0x8000
    monkeypatch.setattr(feeder.urllib.request, "urlopen", _http_416(content_range))
    assert feeder.probe_http(APP_URL) == answer


def test_every_image_that_stranded_the_board_stays_parked_across_releases():
    st = {"stranded": {}, "parked": {}, "inconclusive": {}}
    a, b = APP_ITEM, {**APP_ITEM, "sha256": "b" * 64}
    for item in (a, b):
        service.record(st, item, {"verdict": "inconclusive", "operator": "canary after: restore"}, serial=SERIAL,
                       now="t1")
    st["stranded"] = {}                                                       # the person recovered the board
    assert service.next_item([a], {"boards": [composing_entry()]}, present={SERIAL}, in_flight=set(),
                             state=st) is None                                 # the upstream rolled back to A


def test_the_restore_reservation_is_saved_before_the_parking_flash(tmp_path):
    rig = Rig(tmp_path, [CLEAN])
    st, saved = _stranded(), []
    flash = rig.flash
    rig.flash = lambda *a: (saved.append("flash"), flash(*a))[1]
    service.canary_ok(_lab(tmp_path, rig), st, now=T0, save=lambda: saved.append(dict(st.get("restore_tried") or {})))
    assert saved == [{SERIAL: "2026-12-15T09:00:00Z"}, "flash"], saved


def test_main_hands_one_pass_a_save_that_writes_the_state_file(tmp_path, monkeypatch):
    path = tmp_path / "lab.json"

    def one_pass(clone, state, env, *, now, save):
        state["restore_tried"] = {SERIAL: "x"}
        save()
        assert json.loads(path.read_text())["restore_tried"] == {SERIAL: "x"}
        return "idle"
    monkeypatch.setattr(service, "one_pass", one_pass)
    assert service.main(["--clone", str(tmp_path), "--state", str(path), "--once"]) == 0
