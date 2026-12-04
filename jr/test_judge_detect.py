"""GUARD detection (docs/DARK-FACTORY.md "When the judge moves: GUARD"): 7-day sums against the previous 7 days and the
same 7 days four weeks ago, a per-day spike test against the trailing 28-day median, both directions, thresholds read
from a committed file and printed with every verdict. Fixture series only; no network.

The first four cases are the spec's (a flat month, a drop, a spike up, a missing day). The last three are PROPOSED by the
2026-12-04 spike over real GSC/GA4 history (Nov 2 - Dec 1): at 3-30 clicks a day, a dip against the previous week alone
fired 4 ALARMs in a growth month, and a single step up re-fired the spike test for 7 days."""
from __future__ import annotations

from datetime import date, timedelta

import judge_detect as jd

DAY = date(2026, 12, 1)
TH = {"watch": -0.10, "alarm": -0.20, "up": 0.10, "spike_high": 2.5, "spike_low": 0.4, "min_base_7d": 50}


def series(values):
    """`values` are the last len(values) days ending on DAY, oldest first."""
    start = DAY - timedelta(days=len(values) - 1)
    return [(start + timedelta(days=i), v) for i, v in enumerate(values)]


def test_a_flat_month_is_ok_with_no_spikes():
    r = jd.detect({"clicks": series([20] * 63)}, DAY, TH)
    assert r["level"] == "OK" and r["metrics"]["clicks"]["level"] == "OK" and r["spikes"] == []


def test_a_real_drop_is_an_alarm():
    r = jd.detect({"clicks": series([20] * 56 + [12] * 7)}, DAY, TH)          # -40 % vs prev 7 and vs 4 weeks ago
    m = r["metrics"]["clicks"]
    assert m["vs_prev"] == -0.4 and m["vs_4w"] == -0.4 and m["level"] == "ALARM" and r["level"] == "ALARM"


def test_an_upward_spike_is_reported_with_its_day():
    r = jd.detect({"clicks": series([20] * 62 + [60])}, DAY, TH)
    assert r["spikes"] == [{"metric": "clicks", "day": DAY.isoformat(), "direction": "up", "value": 60, "median": 20, "ratio": 3.0}]


def test_a_missing_day_never_alarms_and_is_listed():
    r = jd.detect({"clicks": series([20] * 56 + [12, 12, None, 12, 12, 12, 12])}, DAY, TH)
    assert r["metrics"]["clicks"]["level"] == "INSUFFICIENT"
    assert r["missing"] == {"clicks": [(DAY - timedelta(days=4)).isoformat()]}
    assert r["level"] == "OK"


def test_proposed_a_dip_against_last_week_while_up_against_four_weeks_ago_is_not_an_alarm():
    # Nov 2026 shape: four weeks ago 20/day, last week a 50/day peak, this week 35/day (-30 % vs prev, +75 % vs 4 w).
    r = jd.detect({"clicks": series([20] * 49 + [50] * 7 + [35] * 7)}, DAY, TH)
    m = r["metrics"]["clicks"]
    assert m["vs_prev"] == -0.3 and m["vs_4w"] == 0.75 and m["level"] == "OK"


def test_proposed_a_step_change_is_reported_once_on_its_first_day():
    r = jd.detect({"impressions": series([300] * 56 + [900] * 7)}, DAY, TH)
    assert [s["day"] for s in r["spikes"]] == [(DAY - timedelta(days=6)).isoformat()]


def test_proposed_a_drop_on_a_tiny_base_is_a_watch_not_an_alarm():
    r = jd.detect({"clicks": series([4] * 56 + [2] * 7)}, DAY, TH)            # -50 % of 28 clicks a week
    assert r["metrics"]["clicks"]["level"] == "WATCH"


def test_the_verdict_line_prints_the_thresholds():
    line = jd.verdict_line(jd.detect({"clicks": series([20] * 63)}, DAY, TH))
    assert "WATCH -10%" in line and "ALARM -20%" in line and "spike >2.5x/<0.4x" in line and "min base 50/7d" in line


def test_a_page_losing_half_its_clicks_is_a_page_alarm():
    pages = {"/firmware/bruce": {DAY - timedelta(days=k): (1 if k < 7 else 3) for k in range(35)},
             "/firmware/quiet": {DAY - timedelta(days=k): 0 for k in range(35)}}
    assert [a["page"] for a in jd.page_alarms(pages, DAY, {**TH, "page_alarm_min_clicks_28d": 20, "page_alarm_drop": 0.5})] == ["/firmware/bruce"]


def test_indexed_proxy_and_status_checks():
    th = {**TH, "indexed_alarm": -0.05, "uptime_fails_alarm": 2}
    assert jd.indexed_alarm(90, 100, th)["level"] == "ALARM" and jd.indexed_alarm(99, 100, th)["level"] == "OK"
    checks = [{"url": "/", "status": 200}, {"url": "/a", "status": 500}, {"url": "/b", "status": 404}]
    assert jd.uptime_alarm(checks, th)["level"] == "ALARM" and jd.uptime_alarm(checks[:2], th)["level"] == "OK"


def test_align_detection_lists_only_real_naming_gaps_from_the_2026_12_04_ledger():
    th = {**TH, "align_min_impressions": 50}
    top = {"/parts/esp32-s2": ("esp32 s2", 55), "/firmware/esp32marauder": ("esp32 marauder", 388),
           "/firmware/area512": ("area 512 cardputer", 90),
           "/firmware/flipper-zero-meets-m5stack-cardputer": ("advanceos cardputer", 129),
           "/firmware/picoware": ("picoware", 40)}
    titles = {"/parts/esp32-s2": "ESP32-S2 — Wi-Fi 4 SoC: specs, boards, firmware · esp-atlas",
              "/firmware/esp32marauder": "ESP32 Marauder — flash guide, 10 boards · esp-atlas",
              "/firmware/area512": "Area512 for Cardputer ADV — flash guide, 1 board · esp-atlas",
              "/firmware/flipper-zero-meets-m5stack-cardputer": "Flipper Zero meets M5Stack Cardputer ADV — flash guide"}
    found = jd.align_mismatches(top, titles, th, other_records={"advanceos", "cardputer", "bruce"})
    assert found == [{"page": "/firmware/flipper-zero-meets-m5stack-cardputer", "query": "advanceos cardputer",
                      "impressions": 129, "missing": ["advanceos"], "title": titles["/firmware/flipper-zero-meets-m5stack-cardputer"],
                      "kind": "other_record"}]


def test_diagnose_joins_moved_pages_with_our_changes():
    changes = [{"sha": "a1", "day": "2026-11-30", "subject": "feat(jr): tick", "paths": ["data/firmware/bruce/firmware.md"], "pages": ["/firmware/bruce"]},
               {"sha": "b2", "day": "2026-11-29", "subject": "feat(web): home", "paths": ["apps/web/app/page.tsx"], "pages": []},
               {"sha": "c3", "day": "2026-11-28", "subject": "feat(jr): tick", "paths": ["data/firmware/x/firmware.md"], "pages": ["/firmware/x"]}]
    assert [s["sha"] for s in jd.diagnose(["/firmware/bruce"], changes)] == ["a1", "b2"]
