"""Tests for jr/memory.py — ledger v2: TTL'd decisions, repo_id lookup, PR reconciliation.

Every test writes a throwaway ledger under tmp_path; the real jr/proposed_ledger.json is only
ever READ (one test loads it to prove v1 records survive v2 untouched).

Run: cd jr && python3 -m pytest test_memory.py -v
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import ledger
import memory

NOW = datetime(2026, 9, 5, 3, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "proposed_ledger.json"


# --- TTL'd rejections -----------------------------------------------------------------------

def test_record_rejected_with_ttl_sets_expires(path):
    memory.record_rejected("make-ap", "big-bratan/make-ap", "below floor: 10 stars / 0 forks",
                           ttl_days=memory.FLOOR_REJECT_DAYS, path=path, now=NOW)
    rec = ledger.load_ledger(path)["by_id"]["make-ap"]
    assert rec["status"] == "rejected"
    assert rec["reason"] == "below floor: 10 stars / 0 forks"
    assert rec["expires"] == (NOW + timedelta(days=30)).isoformat()
    assert rec["timestamp"] == NOW.isoformat()


def test_record_rejected_permanent_has_no_expires(path):
    memory.record_rejected("firmware", "BruceDevices/firmware", "duplicate_of bruce", path=path, now=NOW)
    rec = ledger.load_ledger(path)["by_id"]["firmware"]
    assert "expires" not in rec
    assert rec["repo"] == "brucedevices/firmware"          # lower-cased like ledger.py
    led = memory.load(path)
    assert memory.is_blocked(led, firmware_id="firmware", now=NOW + timedelta(days=3650))


def test_ttl_rejection_blocks_until_it_expires_even_before_expire_runs(path):
    memory.record_rejected("x", "o/x", "unresolved", ttl_days=memory.UNRESOLVED_REJECT_DAYS,
                           path=path, now=NOW)
    led = memory.load(path)
    assert memory.is_blocked(led, repo="o/x", now=NOW + timedelta(days=6, hours=23))
    assert not memory.is_blocked(led, repo="o/x", now=NOW + timedelta(days=7))
    # ledger.py's own view has no clock and still says blocked — memory's is the one gates use
    assert ledger.is_blocked(led, repo="o/x")


def test_expire_flips_overdue_records_and_keeps_history(path):
    memory.record_rejected("old", "o/old", "below floor", ttl_days=30, path=path, now=NOW)
    memory.record_seen("note", "o/note", "scored 12 stars", ttl_days=30, path=path, now=NOW)
    memory.record_rejected("human", "o/human", "PR closed unmerged", path=path, now=NOW)   # permanent
    memory.record_rejected("fresh", "o/fresh", "archived", ttl_days=90, path=path, now=NOW)

    flipped = memory.expire(path=path, now=NOW + timedelta(days=31))

    assert sorted(flipped) == ["note", "old"]
    led = memory.load(path)
    assert led["by_id"]["old"]["status"] == "expired"
    assert led["by_id"]["old"]["reason"] == "below floor"           # history kept
    assert led["by_id"]["old"]["timestamp"] == NOW.isoformat()      # decision time kept
    assert led["by_id"]["old"]["expired_at"] == (NOW + timedelta(days=31)).isoformat()
    assert led["by_id"]["note"]["status"] == "expired"
    assert led["by_id"]["human"]["status"] == "rejected"            # permanent, untouched
    assert led["by_id"]["fresh"]["status"] == "rejected"            # 90 d, not yet
    # expired reads as absent to every gate, in both memory's and ledger's view
    assert not memory.is_blocked(led, firmware_id="old")
    assert not memory.is_seen(led, firmware_id="note")
    assert not ledger.is_blocked(led, firmware_id="old")
    assert not ledger.is_seen(led, firmware_id="note")


def test_expire_writes_nothing_when_nothing_is_due(path):
    memory.record_rejected("a", "o/a", "archived", ttl_days=90, path=path, now=NOW)
    before = path.read_text()
    assert memory.expire(path=path, now=NOW + timedelta(days=1)) == []
    assert path.read_text() == before


def test_seen_default_ttl_is_thirty_days(path):
    memory.record_seen("s", "o/s", path=path, now=NOW)
    rec = ledger.load_ledger(path)["by_id"]["s"]
    assert rec["status"] == "seen"
    assert rec["expires"] == (NOW + timedelta(days=memory.SEEN_TTL_DAYS)).isoformat()
    led = memory.load(path)
    assert memory.is_seen(led, repo="o/s", now=NOW + timedelta(days=29))
    assert not memory.is_seen(led, repo="o/s", now=NOW + timedelta(days=30))


# --- repo_id + evidence_url ------------------------------------------------------------------

def test_by_repo_id_prefers_a_live_record_over_an_expired_one_whatever_the_order(path):
    """Two unprotected records share an id after a rename (ji1ore/remotekeyer_wifi -> Wifi_Rig_CW):
    the expired one must never shadow the live decision, whether the file (sorted by id) lists the
    live record after the expired one or before it."""
    memory.record_rejected("a-old", "ji/a-old", "below_floor: 1 stars / 0 forks", ttl_days=30,
                           repo_id=4242, path=path, now=NOW - timedelta(days=60))        # expired, sorts first
    memory.record_rejected("b-new", "ji/b-new", "below_floor: 1 stars / 0 forks", ttl_days=30,
                           repo_id=4242, path=path, now=NOW)                             # live, sorts last
    led = memory.load(path)
    assert led["by_repo_id"] == {4242: "b-new"} and memory.is_blocked(led, repo_id=4242, now=NOW)
    path.unlink()
    memory.record_rejected("z-old", "ji/z-old", "below_floor: 1 stars / 0 forks", ttl_days=30,
                           repo_id=4242, path=path, now=NOW - timedelta(days=60))        # expired, sorts last
    memory.record_rejected("m-new", "ji/m-new", "below_floor: 1 stars / 0 forks", ttl_days=30,
                           repo_id=4242, path=path, now=NOW)                             # live, sorts first
    led = memory.load(path)
    assert led["by_repo_id"] == {4242: "m-new"} and memory.is_blocked(led, repo_id=4242, now=NOW)


def test_by_repo_id_is_derived_and_survives_renames(path):
    memory.record_rejected("firmware", "brucedevices/firmware", "duplicate_of bruce",
                           repo_id=795166961, path=path, now=NOW)
    led = memory.load(path)
    assert led["by_repo_id"] == {795166961: "firmware"}
    # the persisted file carries repo_id on the record but NO by_repo_id index
    raw = json.loads(path.read_text())
    assert "by_repo_id" not in raw
    assert raw["by_id"]["firmware"]["repo_id"] == 795166961
    # a renamed repo is still found by id when the name no longer matches
    assert memory.lookup(led, repo="pr3y/Bruce", repo_id=795166961)["id"] == "firmware"
    assert memory.is_blocked(led, repo="pr3y/Bruce", repo_id=795166961, now=NOW)


def test_evidence_url_is_kept_verbatim(path):
    url = "https://github.com/ruvnet/ruview/releases/tag/v0.8.8-esp32"
    memory.record_proposed("ruview", "ruvnet/ruview", pr_ref="https://github.com/x/y/pull/9",
                           repo_id=1, evidence_url=url, path=path, now=NOW)
    rec = ledger.load_ledger(path)["by_id"]["ruview"]
    assert rec["evidence_url"] == url
    assert rec["status"] == "proposed" and "expires" not in rec
    assert memory.is_blocked(memory.load(path), firmware_id="ruview", now=NOW + timedelta(days=999))


# --- reconciliation ---------------------------------------------------------------------------

def test_reconcile_removed_turns_a_vanished_merged_id_into_a_permanent_rejection(path):
    memory.record_proposed("gone", "o/gone", path=path, now=NOW)
    ledger.update_status("gone", "merged", path=path)
    memory.record_proposed("still", "o/still", path=path, now=NOW)
    ledger.update_status("still", "merged", path=path)

    flipped = memory.reconcile_removed({"still", "unrelated"}, path=path, now=NOW)

    assert flipped == ["gone"]
    led = memory.load(path)
    assert led["by_id"]["gone"]["status"] == "rejected"
    assert led["by_id"]["gone"]["reason"] == "removed from catalog"
    assert "expires" not in led["by_id"]["gone"]
    assert led["by_id"]["still"]["status"] == "merged"
    assert memory.is_blocked(led, firmware_id="gone", now=NOW + timedelta(days=3650))


def test_reconcile_prs_settles_closed_and_merged_leaves_open(path):
    memory.record_proposed("a", "o/a", pr_ref="https://github.com/x/y/pull/1", path=path, now=NOW)
    memory.record_proposed("b", "o/b", pr_ref="https://github.com/x/y/pull/2", path=path, now=NOW)
    memory.record_proposed("c", "o/c", pr_ref="https://github.com/x/y/pull/3", path=path, now=NOW)
    memory.record_proposed("d", "o/d", pr_ref=None, path=path, now=NOW)
    states = {"https://github.com/x/y/pull/1": "closed", "https://github.com/x/y/pull/2": "merged",
              "https://github.com/x/y/pull/3": "open"}

    out = memory.reconcile_prs(lambda ref: states[ref], path=path, now=NOW)

    assert out == {"merged": ["b"], "rejected": ["a"]}
    led = memory.load(path)
    assert led["by_id"]["a"]["status"] == "rejected"
    assert led["by_id"]["a"]["reason"] == "PR closed unmerged: https://github.com/x/y/pull/1"
    assert "expires" not in led["by_id"]["a"]                        # human veto is permanent
    assert led["by_id"]["b"]["status"] == "merged"
    assert led["by_id"]["c"]["status"] == "proposed"
    assert led["by_id"]["d"]["status"] == "proposed"                 # no pr_ref: never asked


def test_gh_pr_state_maps_gh_output_and_never_raises():
    class P:
        def __init__(self, rc, out):
            self.returncode, self.stdout = rc, out
    assert memory.gh_pr_state("u", gh=lambda *a: P(0, '{"state":"MERGED","mergedAt":"2026-09-05T02:38:00Z"}')) == "merged"
    assert memory.gh_pr_state("u", gh=lambda *a: P(0, '{"state":"CLOSED","mergedAt":null}')) == "closed"
    assert memory.gh_pr_state("u", gh=lambda *a: P(0, '{"state":"OPEN","mergedAt":null}')) == "open"
    assert memory.gh_pr_state("u", gh=lambda *a: P(1, "")) == "unknown"
    assert memory.gh_pr_state("u", gh=lambda *a: P(0, "not json")) == "unknown"


# --- compatibility with v1 records and the real ledger ----------------------------------------

def test_v1_records_without_v2_fields_keep_their_semantics(path):
    ledger.record_proposed("p", "o/p", pr_ref="https://github.com/x/y/pull/5", path=path)
    ledger.mark_rejected("r", path=path)          # no-op: never proposed
    ledger.record_proposed("r", "o/r", path=path)
    ledger.mark_rejected("r", path=path, reason="seeded")
    ledger.record_seen("s", "o/s", path=path)     # v1 seen: no expires → never expires

    led = memory.load(path)
    far = NOW + timedelta(days=3650)
    assert memory.is_blocked(led, firmware_id="p", now=far)
    assert memory.is_blocked(led, firmware_id="r", now=far)
    assert memory.is_seen(led, firmware_id="s", now=far)
    assert led["by_repo_id"] == {}
    assert memory.expire(path=path, now=far) == []


def test_real_ledger_loads_and_is_untouched_by_a_load():
    """Read-only on the real file: 130 records with statuses seen/merged/rejected must load,
    derive an (empty or partial) by_repo_id, and every record must remain blocking/seen exactly
    as ledger.py sees it — the drain's prefilter and the tick must agree."""
    before = ledger.DEFAULT_LEDGER_PATH.read_text()
    led = memory.load()
    assert led["by_id"], "the committed ledger must not be empty"
    for fid, rec in led["by_id"].items():
        assert rec["status"] in ledger.STATUSES, fid
        if "expires" not in rec:
            assert memory.is_blocked(led, firmware_id=fid, now=NOW) == ledger.is_blocked(led, firmware_id=fid)
            assert memory.is_seen(led, firmware_id=fid, now=NOW) == ledger.is_seen(led, firmware_id=fid)
    assert ledger.DEFAULT_LEDGER_PATH.read_text() == before


def test_staged_paths_points_at_the_ledger_inside_the_repo():
    assert memory.staged_paths() == ["jr/proposed_ledger.json"]


# --- review-driven guards (adversarial review of #113) ------------------------------------------

def test_a_permanent_rejection_is_never_overwritten_by_a_ttl_note_or_a_proposal(path):
    memory.record_rejected("firmware", "brucedevices/firmware", "duplicate_of bruce", path=path, now=NOW)
    memory.record_seen("firmware", "someone-else/firmware", "scored 3 stars", path=path, now=NOW)
    memory.record_rejected("firmware", "someone-else/firmware", "below floor", ttl_days=30, path=path, now=NOW)
    memory.record_proposed("firmware", "someone-else/firmware", pr_ref="https://github.com/x/y/pull/1", path=path, now=NOW)
    rec = ledger.load_ledger(path)["by_id"]["firmware"]
    assert rec["status"] == "rejected" and rec["reason"] == "duplicate_of bruce" and "expires" not in rec
    assert rec["repo"] == "brucedevices/firmware"
    # another PERMANENT rejection may update the reason
    memory.record_rejected("firmware", "brucedevices/firmware", "duplicate_of bruce (repo_id 795166961)", path=path, now=NOW)
    assert ledger.load_ledger(path)["by_id"]["firmware"]["reason"].endswith("795166961)")


def test_v1_mark_rejected_drops_a_leftover_ttl_so_a_human_veto_is_permanent(path):
    memory.record_seen("veto", "o/veto", path=path, now=NOW)                    # 30 d TTL note
    ledger.mark_rejected("veto", path=path, reason="human: closed PR unmerged")   # v1 API
    rec = ledger.load_ledger(path)["by_id"]["veto"]
    assert rec["status"] == "rejected" and "expires" not in rec
    assert memory.is_blocked(memory.load(path), firmware_id="veto", now=NOW + timedelta(days=3650))
    assert memory.expire(path=path, now=NOW + timedelta(days=3650)) == []


def test_expire_never_flips_a_proposed_record_even_if_it_carries_expires(path):
    memory.record_rejected("unres", "o/unres", "unresolved", ttl_days=7, path=path, now=NOW)
    ledger.update_status("unres", "proposed", pr_ref="https://github.com/x/y/pull/42", path=path)
    assert memory.expire(path=path, now=NOW + timedelta(days=8)) == []
    assert memory.load(path)["by_id"]["unres"]["status"] == "proposed"


def test_naive_now_and_z_suffixed_expires_are_handled(path):
    memory.record_rejected("n", "o/n", "below floor", ttl_days=1, path=path, now=datetime(2026, 9, 5, 3, 0))  # naive
    led = memory.load(path)
    assert led["by_id"]["n"]["expires"].endswith("+00:00")
    assert memory.is_blocked(led, firmware_id="n", now=datetime(2026, 9, 5, 12, 0))       # naive now, ok
    assert not memory.is_blocked(led, firmware_id="n", now=datetime(2026, 9, 7))
    assert memory.is_expired({"expires": "2026-08-31T00:00:00Z"}, now=NOW)                 # 'Z' parses on 3.10 too
    assert not memory.is_expired({"expires": "not a date"}, now=NOW)


def test_reconcile_removed_refuses_an_empty_catalog(path):
    memory.record_proposed("m", "o/m", path=path, now=NOW)
    ledger.update_status("m", "merged", path=path)
    before = path.read_text()
    assert memory.reconcile_removed(set(), path=path, now=NOW) == []
    assert path.read_text() == before


def test_reconcile_merged_only_flips_proposed_records(path):
    memory.record_seen("flipper-zero-esp32-adv", "0xhalloween/flipper-zero-esp32-adv", "fork", path=path, now=NOW)
    memory.record_proposed("newfw", "o/newfw", pr_ref="https://github.com/x/y/pull/2", path=path, now=NOW)
    assert memory.reconcile_merged({"flipper-zero-esp32-adv", "newfw"}, path=path, now=NOW) == ["newfw"]
    led = memory.load(path)
    assert led["by_id"]["flipper-zero-esp32-adv"]["status"] == "seen"
    assert led["by_id"]["newfw"]["status"] == "merged"


def test_record_proposed_over_a_merged_record_is_a_noop(path):
    """#181: hydrate_open_pr_ledger re-`proposed`s every firmware id in an OPEN backfill PR,
    including ids already merged. A merged record must never be downgraded to `proposed` — the
    write-time mirror of scripts/ledger_guard.py's "a merged record changes only to a permanent
    rejection". Its original pr_ref/timestamp survive untouched."""
    memory.record_proposed("m5stack-avatar-mic", "mongonta0716/m5stack-avatar-mic",
                           pr_ref="https://github.com/o/r/pull/70", path=path, now=NOW)
    ledger.update_status("m5stack-avatar-mic", "merged", path=path, now=NOW.isoformat())
    before = ledger.load_ledger(path)["by_id"]["m5stack-avatar-mic"]
    memory.record_proposed("m5stack-avatar-mic", "mongonta0716/m5stack-avatar-mic",
                           pr_ref="#181", path=path, now=NOW + timedelta(days=1))
    after = ledger.load_ledger(path)["by_id"]["m5stack-avatar-mic"]
    assert after["status"] == "merged"                                   # NOT downgraded to proposed
    assert after["pr_ref"] == before["pr_ref"] == "https://github.com/o/r/pull/70"
    assert after["timestamp"] == before["timestamp"] == NOW.isoformat()  # merge history preserved


def test_record_proposed_over_a_merged_record_still_backfills_missing_repo_id(path):
    """The refused write keeps the repo_id backfill-on-refuse behaviour: a missing repo_id is
    still filled in (the by_repo_id view is derived at load time), everything else untouched."""
    memory.record_proposed("m5stack-avatar-mic", "mongonta0716/m5stack-avatar-mic",
                           pr_ref="https://github.com/o/r/pull/70", path=path, now=NOW)
    ledger.update_status("m5stack-avatar-mic", "merged", path=path, now=NOW.isoformat())
    assert "repo_id" not in ledger.load_ledger(path)["by_id"]["m5stack-avatar-mic"]
    memory.record_proposed("m5stack-avatar-mic", "mongonta0716/m5stack-avatar-mic",
                           pr_ref="#181", repo_id=131321216, path=path, now=NOW + timedelta(days=1))
    rec = ledger.load_ledger(path)["by_id"]["m5stack-avatar-mic"]
    assert rec["status"] == "merged" and rec["pr_ref"] == "https://github.com/o/r/pull/70"  # still refused
    assert rec["repo_id"] == 131321216                                   # but repo_id backfilled
    assert memory.load(path)["by_repo_id"][131321216] == "m5stack-avatar-mic"


def test_permanent_rejection_over_a_merged_record_is_applied(path):
    """The one incoming status a merged record does yield to: a PERMANENT rejection (a human
    removed the record on purpose). It becomes rejected with no `expires`."""
    memory.record_proposed("m5stack-avatar-mic", "mongonta0716/m5stack-avatar-mic",
                           pr_ref="https://github.com/o/r/pull/70", path=path, now=NOW)
    ledger.update_status("m5stack-avatar-mic", "merged", path=path, now=NOW.isoformat())
    memory.record_rejected("m5stack-avatar-mic", "mongonta0716/m5stack-avatar-mic",
                           "removed by a human", ttl_days=None, path=path, now=NOW + timedelta(days=2))
    rec = ledger.load_ledger(path)["by_id"]["m5stack-avatar-mic"]
    assert rec["status"] == "rejected" and rec["reason"] == "removed by a human"
    assert "expires" not in rec


def test_proposed_refresh_and_reauthor_after_seen_or_expired_still_work(path):
    """The legitimate write paths the merged guard must NOT break: (b) a proposed->proposed
    refresh updates pr_ref; (c) a seen or expired record can be re-authored as proposed."""
    # (b) proposed -> proposed refresh overwrites pr_ref
    memory.record_proposed("cardputer-nes", "badgeek/cardputer-nes",
                           pr_ref="https://github.com/o/r/pull/1", path=path, now=NOW)
    memory.record_proposed("cardputer-nes", "badgeek/cardputer-nes",
                           pr_ref="https://github.com/o/r/pull/2", path=path, now=NOW + timedelta(hours=1))
    assert ledger.load_ledger(path)["by_id"]["cardputer-nes"]["pr_ref"] == "https://github.com/o/r/pull/2"
    # (c) seen -> proposed re-author
    memory.record_seen("m5stack-avatar", "mongonta0716/m5stack-avatar", "scored 12 stars", path=path, now=NOW)
    memory.record_proposed("m5stack-avatar", "mongonta0716/m5stack-avatar",
                           pr_ref="https://github.com/o/r/pull/3", path=path, now=NOW + timedelta(days=1))
    assert ledger.load_ledger(path)["by_id"]["m5stack-avatar"]["status"] == "proposed"
    # expired -> proposed re-author
    memory.record_rejected("bruce-esp32", "pr3y/bruce-esp32", "unresolved", ttl_days=7, path=path, now=NOW)
    memory.expire(path=path, now=NOW + timedelta(days=8))
    assert ledger.load_ledger(path)["by_id"]["bruce-esp32"]["status"] == "expired"
    memory.record_proposed("bruce-esp32", "pr3y/bruce-esp32",
                           pr_ref="https://github.com/o/r/pull/4", path=path, now=NOW + timedelta(days=9))
    assert ledger.load_ledger(path)["by_id"]["bruce-esp32"]["status"] == "proposed"


def test_monkeypatched_default_path_reaches_memory_and_saves_never_persist_the_view(monkeypatch, tmp_path):
    alt = tmp_path / "alt_ledger.json"
    monkeypatch.setattr(ledger, "DEFAULT_LEDGER_PATH", alt)
    memory.record_rejected("firmware", "brucedevices/firmware", "dup", repo_id=795166961)   # no path given
    assert alt.exists() and not (tmp_path / "proposed_ledger.json").exists()
    led = memory.load()
    assert led["by_repo_id"] == {795166961: "firmware"}
    ledger._save(led, alt)                                       # saving a loaded dict is safe
    assert "by_repo_id" not in json.loads(alt.read_text())
    assert alt.read_text().endswith("}\n")                       # trailing newline like the committed file
    assert memory.staged_paths() == ["jr/proposed_ledger.json"]  # constant, unaffected by the patch


def test_a_ttl_rejection_never_downgrades_a_merged_or_proposed_record(tmp_path):
    """#153: the launcher scan met four merged firmware and one open proposal again, scored them
    already_catalogued, and the ledger lost their merged status and PR links."""
    path = tmp_path / "ledger.json"
    memory.record_proposed("esp-claw", "espressif/esp-claw", pr_ref="https://github.com/o/r/pull/82", path=path, now=NOW)
    memory.reconcile_merged(["esp-claw"], path=path, now=NOW) if hasattr(memory, "reconcile_merged") else None
    before = memory.load(path)["by_id"]["esp-claw"]
    memory.record_rejected("esp-claw", "espressif/esp-claw", "already_catalogued: espressif/esp-claw is already in the atlas",
                           ttl_days=30, repo_id=1213212865, path=path, now=NOW)
    after = memory.load(path)["by_id"]["esp-claw"]
    assert after["status"] == before["status"] and after.get("pr_ref") == before.get("pr_ref")
    assert after["repo_id"] == 1213212865 and memory.load(path)["by_repo_id"][1213212865] == "esp-claw"   # backfilled only
    memory.record_seen("esp-claw", "espressif/esp-claw", "seen again", path=path, now=NOW)
    assert memory.load(path)["by_id"]["esp-claw"]["status"] == before["status"]
    # the human veto (permanent) still wins
    memory.record_rejected("esp-claw", "espressif/esp-claw", "closed by a human", ttl_days=None, path=path, now=NOW)
    assert memory.load(path)["by_id"]["esp-claw"]["status"] == "rejected"


# --- unparseable/empty repo never persists an empty-id record --------------------------------

def test_an_empty_id_and_empty_repo_is_corruption_and_is_never_persisted(path):
    """A firmware from an unparseable/empty repo has neither an id nor a repo to key the ledger
    by. jr/proposed_ledger.json shipped exactly this shape once (key ''), and scripts/ledger_guard.py
    then refused every tick PR with "bad key" — the write must never happen in the first place."""
    memory.record_rejected("", "", "repo_unresolved: unparseable repo ''",
                           ttl_days=memory.UNRESOLVED_REJECT_DAYS, path=path, now=NOW)
    assert not path.exists()
    memory.record_seen("", "", path=path, now=NOW)
    assert not path.exists()
    memory.record_proposed("", "", path=path, now=NOW)
    assert not path.exists()


# --- a machine close is a timeout, never a permanent rejection (Jr full-autonomy slice 2 PR A, 2026-11-29) --------
# reconcile_prs used to make EVERY closed-unmerged PR a permanent rejection, so a jr-timeout close (slice 1) was
# still permanent in the ledger: #1985, closed by Jr's own 72 h expiry, left sectrustkey rejected forever. Only a
# person's close vetoes. An expiry holds EXPIRED_HOLD_DAYS from the close; a plain coordinator timeout re-queues.

import pending_prs                                                     # noqa: E402

CLOSED = "2026-11-25T06:02:40Z"
CLOSED_DT = datetime(2026, 11, 25, 6, 2, 40, tzinfo=timezone.utc)
LATER = datetime(2026, 11, 29, 3, 0, 0, tzinfo=timezone.utc)
LEGACY_EXPIRY = ("Jr closes this tick PR after 72 h: the evidence check cannot vouch for everything it adds, so nothing "
                 "here may merge without a person, and Jr does not wait for one.\n\n- E1 no receipt\n\nNothing is lost "
                 "for good: a tick PR closed unmerged is not proposed again for 30 days, and it comes back by itself.")


def _gh_view(state="CLOSED", labels=(), comments=(), closed=CLOSED):
    class P:
        returncode = 0
        stdout = json.dumps({"state": state, "mergedAt": None, "closedAt": closed,
                             "labels": [{"name": n} for n in labels],
                             "comments": [{"author": {"login": a}, "body": b} for a, b in comments]})
    return lambda *a: P()


def _info(**kw):
    return memory.gh_pr_close_info("#1985", gh=_gh_view(**kw))


EXPIRED_CLOSE = dict(labels=["jr-review", "jr-timeout"],
                     comments=[("espatlas-jr", f"{pending_prs.TIMEOUT_MARKER}\n{pending_prs.EXPIRED_REASON}\nJr closes this tick PR after 72 h")])
TIMEOUT_CLOSE = dict(labels=["jr-data", "jr-timeout"],
                     comments=[("github-actions", f"{pending_prs.TIMEOUT_MARKER}\nClosed by jr-data-merge: stale.")])


def test_close_info_tells_an_expiry_a_timeout_a_legacy_expiry_and_a_persons_close_apart():
    assert _info(**EXPIRED_CLOSE)["state"] == "expired"
    assert _info(**TIMEOUT_CLOSE)["state"] == "timeout"
    legacy = _info(labels=["jr-review"], comments=[("espatlas-jr", LEGACY_EXPIRY)])
    assert legacy["state"] == "closed" and legacy["legacy_expiry"] is True
    person = _info(labels=["jr-review"], comments=[("fcavalcantirj", "Closing: wrong values, superseded on main.")])
    assert person["state"] == "closed" and person["legacy_expiry"] is False
    pasted = _info(labels=["jr-review"], comments=[("fcavalcantirj", LEGACY_EXPIRY)])          # a person pasted it
    assert pasted["legacy_expiry"] is False
    assert _info(**EXPIRED_CLOSE)["closed_at"] == CLOSED_DT
    assert memory.gh_pr_close_info("#1", gh=lambda *a: type("P", (), {"returncode": 1, "stdout": ""})())["state"] == "unknown"


def _proposed(path, fid="sectrustkey", ref="#1985"):
    memory.record_proposed(fid, f"o/{fid}", pr_ref=ref, path=path, now=CLOSED_DT - timedelta(hours=80))


def test_the_1985_shape_an_expired_close_is_a_seven_day_hold_from_the_close_not_permanent(path):
    _proposed(path)
    out = memory.reconcile_prs(lambda ref: _info(**EXPIRED_CLOSE), path=path, now=CLOSED_DT + timedelta(hours=1))
    rec = memory.load(path)["by_id"]["sectrustkey"]
    assert out["rejected"] == ["sectrustkey"]
    assert rec["status"] == "rejected" and rec["reason"] == "PR timed out (expired): #1985" and rec["pr_ref"] == "#1985"
    assert rec["expires"] == (CLOSED_DT + timedelta(days=pending_prs.EXPIRED_HOLD_DAYS)).isoformat()
    assert rec["closed_at"] == CLOSED_DT.isoformat()
    led = memory.load(path)
    assert memory.is_blocked(led, firmware_id="sectrustkey", now=CLOSED_DT + timedelta(days=6))
    assert not memory.is_blocked(led, firmware_id="sectrustkey", now=CLOSED_DT + timedelta(days=8))


def test_a_plain_coordinator_timeout_re_queues_at_once(path):
    _proposed(path, "newtool", "#2166")
    memory.reconcile_prs(lambda ref: _info(**TIMEOUT_CLOSE), path=path, now=CLOSED_DT + timedelta(hours=1))
    rec = memory.load(path)["by_id"]["newtool"]
    assert rec["status"] == "rejected" and rec["reason"] == "PR timed out: #2166" and rec["expires"] == CLOSED_DT.isoformat()
    assert not memory.is_blocked(memory.load(path), firmware_id="newtool", now=CLOSED_DT + timedelta(hours=1))


def test_a_persons_close_is_still_a_permanent_veto(path):
    _proposed(path, "observore", "#2101")
    info = lambda ref: _info(labels=["jr-review"], comments=[("fcavalcantirj", "Closing: wrong values.")])  # noqa: E731
    memory.reconcile_prs(info, path=path, now=LATER)
    rec = memory.load(path)["by_id"]["observore"]
    assert rec["status"] == "rejected" and "expires" not in rec and rec["reason"] == "PR closed unmerged: #2101"


# The legacy repair: the one explicit exception to "a permanent rejection is never overwritten". Machine closes
# before #2214 (chores' 72 h expiry, its old text, posted by Jr's bot) were written permanent by mistake. Measured
# 2026-11-29 on main's ledger: 12 permanent "PR closed unmerged" records; 6 of them (#1828, #1875 x2, #1895, #1969,
# #1985) were closed by espatlas-jr with that text. #165 (Jr's bot, no expiry text) and #2098/#2101 (a person) stay.

def _legacy_ledger(path, refs):
    led = memory.load(path)
    for fid, ref in refs.items():
        led["by_id"][fid] = {"id": fid, "repo": f"o/{fid}", "status": "rejected", "pr_ref": ref,
                             "reason": f"PR closed unmerged: {ref}", "timestamp": "2026-11-25T07:00:00+00:00"}
    ledger._save(led, path)


@pytest.mark.parametrize("ref", ["#1828", "#1875", "#1895", "#1969", "#1985", "#1991", "#2012", "#2050", "#2052"])
def test_a_legacy_machine_expiry_is_repaired_into_a_lapsed_hold(path, ref):
    _legacy_ledger(path, {"fw": ref})
    asked = []
    def info(r):
        asked.append(r)
        return _info(labels=["jr-review"], comments=[("espatlas-jr", LEGACY_EXPIRY)])
    out = memory.reconcile_prs(info, path=path, now=LATER)
    rec = memory.load(path)["by_id"]["fw"]
    assert out.get("repaired") == ["fw"] and asked == [ref]
    assert rec["status"] == "rejected" and rec["reason"] == f"PR timed out (legacy expiry): {ref}"
    assert rec["expires"] == (CLOSED_DT + timedelta(days=pending_prs.EXPIRED_HOLD_DAYS)).isoformat()
    led = memory.load(path)
    assert memory.is_blocked(led, firmware_id="fw", now=CLOSED_DT + timedelta(days=7) - timedelta(seconds=1))
    assert not memory.is_blocked(led, firmware_id="fw", now=CLOSED_DT + timedelta(days=7, seconds=1))   # day 8
    memory.reconcile_prs(info, path=path, now=LATER)
    assert asked == [ref]                                                                  # never asked again


@pytest.mark.parametrize("ref, comments", [
    ("#2098", [("fcavalcantirj", "Closing: wrong values, superseded on main.")]),            # a person's close
    ("#2101", [("fcavalcantirj", LEGACY_EXPIRY)]),                                            # a person, pasted text
    ("#165", [("espatlas-jr", "Superseded by later Jr ticks.")]),                             # Jr's bot, no expiry text
])
def test_anything_else_stays_a_permanent_veto_and_is_asked_once(path, ref, comments):
    _legacy_ledger(path, {"fw": ref})
    asked = []
    def info(r):
        asked.append(r)
        return _info(labels=["jr-review"], comments=comments)
    memory.reconcile_prs(info, path=path, now=LATER)
    memory.reconcile_prs(info, path=path, now=LATER)
    rec = memory.load(path)["by_id"]["fw"]
    assert rec["status"] == "rejected" and "expires" not in rec and rec["reason"] == f"PR closed unmerged: {ref}"
    assert asked == [ref] and rec.get("close_checked")


def test_an_unreadable_pr_repairs_nothing_and_is_asked_again(path):
    _legacy_ledger(path, {"fw": "#1985"})
    memory.reconcile_prs(lambda r: {"state": "unknown"}, path=path, now=LATER)
    rec = memory.load(path)["by_id"]["fw"]
    assert "expires" not in rec and not rec.get("close_checked")


def test_a_plain_string_reader_keeps_todays_behaviour_and_never_repairs(path):
    _legacy_ledger(path, {"fw": "#1985"})
    memory.reconcile_prs(lambda r: "closed", path=path, now=LATER)
    rec = memory.load(path)["by_id"]["fw"]
    assert "expires" not in rec and not rec.get("close_checked")
