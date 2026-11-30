"""Tests for scripts/newsletter_digest.py (SPEC-monetization.md §4): the weekly "new firmware for your board" email is
built deterministically from the catalog diff (recipes added in the window, served ones only), with no LLM copy, and
sent as one Resend Broadcast per board topic. Throwaway git repos and a fake Resend, never the real data/ tree."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import newsletter_digest as nd

BOARD = """---
id: {bid}
type: board
brand: acme
name: {name}
sources:
- field: '*'
  url: https://acme.example/{bid}
  verified: '2026-11-01'
---
"""
FIRMWARE = """---
id: {fid}
type: firmware
name: {name}
url: https://github.com/o/{fid}
category: multi
socs:
- esp32
sources:
- field: '*'
  url: https://github.com/o/{fid}
  verified: '2026-11-01'
---
"""
RECIPE = """---
id: {bid}__{fid}
type: recipe
board: {bid}
firmware: {fid}
status: {status}
sources:
- field: '*'
  url: https://github.com/o/{fid}
  verified: '2026-11-01'
---
"""


def _git(repo: Path, *args: str, env=None) -> str:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, timeout=60, env=env)
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout.strip()


def _commit(repo: Path, when: str, msg: str) -> None:
    import os
    env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    _git(repo, "add", "-A", env=env)
    _git(repo, "commit", "-qm", msg, env=env)


def _put(repo: Path, rel: str, text: str) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@t.t")
    _git(r, "config", "user.name", "t")
    for bid, name in [("board-a", "Board A"), ("board-b", "Board B")]:
        _put(r, f"data/boards/acme/{bid}/board.md", BOARD.format(bid=bid, name=name))
    for fid, name in [("fw-old", "Old FW"), ("fw-1", "Alpha"), ("fw-2", "Beta"), ("fw-3", "Gamma"), ("fw-q", "Quarantined")]:
        _put(r, f"data/firmware/{fid}/firmware.md", FIRMWARE.format(fid=fid, name=name))
    _put(r, "data/recipes/board-a__fw-old/recipe.md", RECIPE.format(bid="board-a", fid="fw-old", status="known-good"))
    _put(r, "data/quarantine.json", json.dumps({"version": 1, "recipes": {}}))
    _commit(r, "2026-11-10T12:00:00Z", "base")
    # inside the window 2026-11-23 .. 2026-11-30
    _put(r, "data/recipes/board-a__fw-1/recipe.md", RECIPE.format(bid="board-a", fid="fw-1", status="known-good"))
    _put(r, "data/recipes/board-a__fw-2/recipe.md", RECIPE.format(bid="board-a", fid="fw-2", status="reported"))
    _commit(r, "2026-11-24T12:00:00Z", "two recipes for board-a")
    _put(r, "data/recipes/board-b__fw-3/recipe.md", RECIPE.format(bid="board-b", fid="fw-3", status="build-target"))
    _put(r, "data/recipes/board-b__fw-q/recipe.md", RECIPE.format(bid="board-b", fid="fw-q", status="unverified"))
    _put(r, "data/quarantine.json", json.dumps({"version": 1, "recipes": {"board-b__fw-q": {"reason": "x"}}}))
    _commit(r, "2026-11-25T12:00:00Z", "a build-target and a quarantined recipe for board-b")
    # an edit (not an addition) inside the window never counts
    _put(r, "data/recipes/board-a__fw-old/recipe.md", RECIPE.format(bid="board-a", fid="fw-old", status="reported"))
    _commit(r, "2026-11-26T12:00:00Z", "edit an old recipe")
    return r


def test_the_digest_lists_only_served_recipes_added_in_the_window(repo):
    digests = nd.build_digests(repo, "2026-11-23", "2026-11-30")
    assert list(digests) == ["board-a"]
    d = digests["board-a"]
    assert d["board_name"] == "Board A"
    assert [(f["id"], f["name"], f["status"]) for f in d["firmware"]] == [("fw-1", "Alpha", "known-good"), ("fw-2", "Beta", "reported")]


def test_outside_the_window_nothing(repo):
    assert nd.build_digests(repo, "2026-11-27", "2026-11-30") == {}


def test_the_email_is_deterministic_and_carries_the_unsubscribe_placeholder(repo):
    d = nd.build_digests(repo, "2026-11-23", "2026-11-30")["board-a"]
    one, two = nd.compose("board-a", d), nd.compose("board-a", d)
    assert one == two
    assert one["subject"] == "New firmware for Board A: Alpha, Beta"
    assert "https://esp-atlas.com/firmware/fw-1" in one["text"] and "https://esp-atlas.com/parts/board-a" in one["text"]
    assert "{{{RESEND_UNSUBSCRIBE_URL}}}" in one["text"] and "{{{RESEND_UNSUBSCRIBE_URL}}}" in one["html"]


class FakeResend:
    def __init__(self, topics, segments=({"id": "seg_1", "name": "esp-atlas newsletter"},), fail=()):
        self.topics, self.segments, self.fail, self.calls = list(topics), list(segments), fail, []

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if any(f in path for f in self.fail):
            return 500, {"message": "boom"}
        if method == "GET" and path.startswith("/segments"):
            return 200, {"object": "list", "has_more": False, "data": self.segments}
        if method == "GET" and path.startswith("/topics"):
            return 200, {"object": "list", "has_more": False, "data": self.topics}
        if method == "POST" and path == "/broadcasts":
            return 200, {"id": f"bc_{len(self.calls)}"}
        raise AssertionError((method, path))


def test_dry_run_sends_nothing(repo, capsys):
    http = FakeResend(topics=[{"id": "t_a", "name": "board:board-a"}])
    assert nd.run(repo, "2026-11-23", "2026-11-30", send=False, http=http, sender="esp-atlas <news@example.com>") == 0
    assert http.calls == []
    assert "board-a" in capsys.readouterr().out


def test_send_makes_one_broadcast_per_board_with_a_topic(repo):
    http = FakeResend(topics=[{"id": "t_a", "name": "board:board-a"}, {"id": "t_z", "name": "board:other"}])
    assert nd.run(repo, "2026-11-23", "2026-11-30", send=True, http=http, sender="esp-atlas <news@example.com>") == 0
    posts = [c for c in http.calls if c[0] == "POST"]
    assert len(posts) == 1
    body = posts[0][2]
    assert body["segment_id"] == "seg_1" and body["topic_id"] == "t_a" and body["send"] is True
    assert body["from"] == "esp-atlas <news@example.com>" and body["subject"] == "New firmware for Board A: Alpha, Beta"


def test_a_board_nobody_subscribed_to_is_skipped(repo):
    http = FakeResend(topics=[])
    assert nd.run(repo, "2026-11-23", "2026-11-30", send=True, http=http, sender="x <x@example.com>") == 0
    assert [c for c in http.calls if c[0] == "POST"] == []


def test_a_provider_error_fails_the_run(repo):
    http = FakeResend(topics=[{"id": "t_a", "name": "board:board-a"}], fail=("/broadcasts",))
    assert nd.run(repo, "2026-11-23", "2026-11-30", send=True, http=http, sender="x <x@example.com>") == 1


def test_sending_without_a_sender_or_key_refuses(repo, monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.delenv("NEWSLETTER_FROM", raising=False)
    assert nd.main(["--repo", str(repo), "--since", "2026-11-23", "--until", "2026-11-30", "--send"]) == 2


def test_ci_never_sends(repo, monkeypatch, capsys):
    monkeypatch.setenv("CI", "true")
    monkeypatch.setenv("RESEND_API_KEY", "re_x")
    monkeypatch.setenv("NEWSLETTER_FROM", "esp-atlas <news@esp-atlas.com>")
    assert nd.main(["--repo", str(repo), "--since", "2026-11-23", "--until", "2026-11-30", "--send"]) == 2
    assert "CI" in capsys.readouterr().out


def test_the_reply_to_rides_on_each_broadcast(repo):
    http = FakeResend(topics=[{"id": "t_a", "name": "board:board-a"}])
    nd.run(repo, "2026-11-23", "2026-11-30", send=True, http=http, sender="x <x@example.com>", reply_to="hello@esp-atlas.com")
    assert [c[2]["reply_to"] for c in http.calls if c[0] == "POST"] == ["hello@esp-atlas.com"]
