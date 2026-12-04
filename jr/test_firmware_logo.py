"""jr/firmware_logo.py — a firmware's mark, resolved from its own repository (site-360 leftovers S2a, 2026-11-29).

Rule order (owner, REVIEW-S2-r1 + the two measured refinements): 1 a logo/icon file in the repo's top folders;
2 the project's own website, on an allowlisted host, an <img> whose alt says "logo" AND names the project;
3 the README's title block image (before the H1 or between it and the next heading), from a non-badge host,
named banner/logo/<id>; 4 the H1's emoji or GitHub shortcode; 5 nothing (the card draws a monogram).
Fixtures are the shapes measured on the 12 most-demanded firmware's repositories on 2026-11-29."""
from __future__ import annotations

import pytest

import firmware_logo as fl

SHA = "2b6ba4d" + "0" * 33
REPO = "BruceDevices/firmware"
EMOJIS = {"shark": "https://github.githubassets.com/images/icons/emoji/unicode/1f988.png?v8",
          "flag_us": "https://github.githubassets.com/images/icons/emoji/unicode/1f1fa-1f1f8.png?v8",
          "octocat": "https://github.githubassets.com/images/icons/emoji/octocat.png?v8"}
BRUCE_README = """<p align="center"><img src="./media/pictures/bruce_banner.jpg" alt="Bruce banner"></p>

# :shark: Bruce

Bruce is meant to be a versatile ESP32 firmware.
![screen](media/pictures/screen1.png)
"""
BRUCE_TREE = ["README.md", "media/pictures/bruce_banner.jpg", "media/pictures/screen1.png", "src/main.cpp"]
BRUCE_SITE = """<html><head><meta property="og:image" content="/img/social.png"></head><body>
<img src="/img/hero.jpg" alt="Hacker with a stick">
<img src="/img/bruce.png" alt="Bruce Logo">
</body></html>"""
HOSTS = frozenset({"bruce.computer"})


def resolve(**kw):
    args = dict(repo=REPO, sha=SHA, fid="bruce", name="Bruce", tree=BRUCE_TREE, readme_path="README.md",
                readme=BRUCE_README, emojis=EMOJIS, site=None, hosts=HOSTS)
    args.update(kw)
    return fl.resolve(**args)


def test_bruce_takes_the_logo_on_its_own_allowlisted_website():
    got = resolve(site={"page": "https://bruce.computer", "html": BRUCE_SITE})
    assert got == {"kind": "site", "url": "https://bruce.computer/img/bruce.png", "page": "https://bruce.computer"}


def test_bruce_without_a_website_takes_the_readme_banner_over_the_shark():
    got = resolve()
    assert got == {"kind": "readme-image", "sha": SHA, "path": "media/pictures/bruce_banner.jpg",
                   "url": f"https://raw.githubusercontent.com/{REPO}/{SHA}/media/pictures/bruce_banner.jpg"}


def test_a_website_off_the_allowlist_or_an_alt_without_the_project_name_is_refused():
    """Marauder, measured: its homepage is the maintainer's shop; the first alt-"logo" image is a merch item."""
    shop = '<img src="//justcallmekokollc.com/cdn/shop/files/DSC02934-Edit.jpg?v=1&width=533" alt="Logo Patch">'
    assert fl.site_logo(shop, "https://justcallmekokollc.com", "esp32marauder", "ESP32 Marauder", HOSTS) is None
    on_list = frozenset(HOSTS | {"justcallmekokollc.com"})
    assert fl.site_logo(shop, "https://justcallmekokollc.com", "esp32marauder", "ESP32 Marauder", on_list) is None
    off_host_img = '<img src="https://cdn.example.com/bruce.png" alt="Bruce Logo">'
    assert fl.site_logo(off_host_img, "https://bruce.computer", "bruce", "Bruce", HOSTS) is None


def test_a_logo_file_in_a_top_folder_wins_and_deeper_icons_never_do():
    tree = ["assets/logo.svg", "applications/main/gpio/icon.png", "pictures/jcmk_icon_black.png", "README.md"]
    got = resolve(tree=tree, site={"page": "https://bruce.computer", "html": BRUCE_SITE})
    assert got == {"kind": "file", "sha": SHA, "path": "assets/logo.svg",
                   "url": f"https://raw.githubusercontent.com/{REPO}/{SHA}/assets/logo.svg"}
    deep_only = ["applications/main/gpio/icon.png", "applications/main/bad_usb/icon.png",
                 "pictures/jcmk_icon_black.png", "SLS/assets/bitcoin-btc-logo-100.png", "README.md"]
    assert fl.repo_file(deep_only, "bruce") is None
    assert fl.repo_file(["icon.png", "images/logo.png", "logo.webp"], "bruce") == "logo.webp"   # logo before icon, top first


def test_the_title_block_image_counts_after_the_h1_until_the_next_heading():
    """CatHack, measured: the logo line sits right under the H1."""
    readme = "# CatHack Firmware for M5StickCPlus2\n![CatHack Logo](images/cathack.png)\n\n## Version 1.4\n"
    got = resolve(fid="cathack", name="CatHack", repo="Stachugit/CatHack", readme=readme,
                  tree=["README.md", "images/cathack.png"])
    assert got["kind"] == "readme-image" and got["path"] == "images/cathack.png"
    later = "# CatHack\n\nintro\n\n## Setup\n![CatHack Logo](images/cathack.png)\n"
    assert resolve(fid="cathack", name="CatHack", readme=later, tree=["README.md", "images/cathack.png"]) is None


def test_badges_screenshots_gifs_and_foreign_hosts_are_never_a_mark():
    shapes = [
        "# ESP32 Marauder\n[![Join](https://badges.gitter.im/justcallmekoko/ESP32Marauder.png)](https://gitter.im/x)\n",
        "# Launcher\n![M5Launcher](https://github.com/bmorcelli/Launcher/blob/main/M5Launcher.png?raw=true)\n",
        "# NerdSoloMiner\n![bg](images/bgNerdMinerV2.png)\n",
        "![](./images/desktop-animation.gif)\n# Picoware\n",
        "# Foo\n![foo logo](https://example.com/foo-logo.png)\n",
        "# Foo\n![logo](https://img.shields.io/badge/logo-x-blue)\n",
    ]
    tree = ["README.md", "images/bgNerdMinerV2.png", "images/desktop-animation.gif", "M5Launcher.png"]
    for readme in shapes:
        assert fl.readme_image(readme, "README.md", tree, "foo", "Foo", REPO, SHA) is None, readme


def test_a_same_repo_github_link_is_pinned_to_the_sha_and_must_exist_in_the_tree():
    readme = f"# Foo\n![Foo logo](https://github.com/{REPO}/blob/main/art/foo-logo.png?raw=true)\n"
    assert fl.readme_image(readme, "README.md", ["art/foo-logo.png"], "foo", "Foo", REPO, SHA) == "art/foo-logo.png"
    assert fl.readme_image(readme, "README.md", ["README.md"], "foo", "Foo", REPO, SHA) is None
    nested = "# Foo\n![Foo banner](../art/banner.png)\n"
    assert fl.readme_image(nested, "docs/README.md", ["art/banner.png"], "foo", "Foo", REPO, SHA) == "art/banner.png"


def test_the_h1_emoji_or_shortcode_is_the_last_mark_before_the_monogram():
    assert fl.h1_emoji("# :shark: Bruce\n", EMOJIS) == "\U0001F988"
    assert fl.h1_emoji("# 🐱 Cat\n", EMOJIS) == "🐱"
    assert fl.h1_emoji("# :flag_us: Thing\n", EMOJIS) == "\U0001F1FA\U0001F1F8"
    assert fl.h1_emoji("# :octocat: Thing\n", EMOJIS) is None      # a GitHub image, not a Unicode emoji
    assert fl.h1_emoji("# Plain\n", EMOJIS) is None
    got = resolve(readme="# :shark: Bruce\n", tree=["README.md"])
    assert got == {"kind": "emoji", "emoji": "\U0001F988", "sha": SHA, "path": "README.md"}
    assert resolve(readme="# Plain\n", tree=["README.md"]) is None


def test_the_record_gets_the_logo_and_exactly_one_cited_source_row():
    md = ("---\nid: bruce\ntype: firmware\nname: Bruce\nurl: https://github.com/BruceDevices/firmware\n"
          "sources:\n- field: summary\n  url: https://github.com/BruceDevices/firmware\n  verified: '2026-11-01'\n---\n\nBody.\n")
    mark = {"kind": "readme-image", "sha": SHA, "path": "media/pictures/bruce_banner.jpg",
            "url": f"https://raw.githubusercontent.com/{REPO}/{SHA}/media/pictures/bruce_banner.jpg"}
    out = fl.apply(md, mark, REPO, "README.md", "2026-11-29")
    fm, body = fl._split(out)
    assert body == "\n\nBody.\n"
    assert fm["logo"] == {"kind": "readme-image", "url": mark["url"], "sha": SHA}
    rows = [s for s in fm["sources"] if s["field"] == "logo"]
    assert rows == [{"field": "logo", "url": f"https://github.com/{REPO}/blob/{SHA}/README.md", "verified": "2026-11-29"}]
    again = fl.apply(out, mark, REPO, "README.md", "2026-11-29")
    assert again == out                                              # idempotent
    site = {"kind": "site", "url": "https://bruce.computer/img/bruce.png", "page": "https://bruce.computer"}
    fm2, _ = fl._split(fl.apply(md, site, REPO, "README.md", "2026-11-29", sha256="a" * 64))
    assert fm2["logo"] == {"kind": "site", "url": site["url"], "sha256": "a" * 64, "fetched": "2026-11-29"}
    assert [s["url"] for s in fm2["sources"] if s["field"] == "logo"] == ["https://bruce.computer"]
    fm3, _ = fl._split(fl.apply(out, None, REPO, "README.md", "2026-11-29"))
    assert "logo" not in fm3 and not [s for s in fm3["sources"] if s["field"] == "logo"]   # gone upstream: omitted


def test_the_same_inputs_give_the_same_mark():
    a = resolve(site={"page": "https://bruce.computer", "html": BRUCE_SITE})
    assert a == resolve(site={"page": "https://bruce.computer", "html": BRUCE_SITE})


def test_measured_junk_from_the_full_run_is_refused():
    """The 2026-11-29 run over all 176 records: a UI icon, screenshots and a hardware photo whose alt named the
    project. The id counts only in the file name; "banner"/"logo" in the file name or alt."""
    assert fl.repo_file(["assets/icon_battery-charging.png", "README.md"], "clawdmeter") is None
    assert fl.repo_file(["icon.png"], "cardbuddy") == "icon.png"
    assert fl.repo_file(["assets/icon-512.png"], "x") == "assets/icon-512.png"
    assert fl.repo_file(["assets/icon_clawdmeter.svg"], "clawdmeter") == "assets/icon_clawdmeter.svg"
    shots = [("plai", "# Plai\n![Plai Node List](pics/nodes_list.png)\n", ["pics/nodes_list.png"]),
             ("clawputer", "# ClawPuter\n![ClawPuter on M5Stack Cardputer](assets/hardware.png)\n", ["assets/hardware.png"]),
             ("microgroove", "# Microgroove\n![Microgroove \u2014 a pocket groovebox](docs/hero.jpg)\n", ["docs/hero.jpg"])]
    for fid, readme, tree in shots:
        assert fl.readme_image(readme, "README.md", tree, fid, fid, REPO, SHA) is None, fid
    nameonly = [("acid-drop", "# acid-drop\n![](.screens/aciddrop2.png)\n", [".screens/aciddrop2.png"]),
                ("m5stamp-c3dev", "# m5stamp-c3dev\n![Main Board](docs/images/m5stamp_c3dev_01.jpg)\n", ["docs/images/m5stamp_c3dev_01.jpg"]),
                ("nerdminer-v2", "# NerdSoloMiner\n![image](images/bgNerdMinerV2.png)\n", ["images/bgNerdMinerV2.png"]),
                ("seeed-xiao-esp32c5", "# XIAO\n![Seeed XIAO ESP32-C5](docs/images/seeed-xiao-esp32c5.jpg)\n", ["docs/images/seeed-xiao-esp32c5.jpg"]),
                ("badcard", "# BadCard\n![](https://github.com/%s/blob/main/BADCARD.png)\n" % REPO, ["BADCARD.png"]),
                ("reticulum-tdeck", "# R\n![NomadNet browser rendering a node page with block-glyph banners](images/nomadnet-reader.jpeg)\n",
                 ["images/nomadnet-reader.jpeg"])]
    for fid, readme, tree in nameonly:                       # a photo or screenshot named after the project: no mark
        assert fl.readme_image(readme, "README.md", tree, fid, fid, REPO, SHA) is None, fid
    nightdriver = "# NightDriver\n![NightDriver](assets/NightDriverLogo-small.png)\n"
    assert fl.readme_image(nightdriver, "README.md", ["assets/NightDriverLogo-small.png"], "nightdriverstrip", "NightDriverStrip",
                           REPO, SHA) == "assets/NightDriverLogo-small.png"
    egs = "# EGS\n![SDLogo](img/EGS-ImagemPrincipal.png)\n"
    assert fl.readme_image(egs, "README.md", ["img/EGS-ImagemPrincipal.png"], "esp-game-server", "ESP Game Server",
                           REPO, SHA) == "img/EGS-ImagemPrincipal.png"
    nemo = "# Nemo\n![M5-Nemo Matrix Logo](NEMOMatrix.png)\n"
    assert fl.readme_image(nemo, "README.md", ["NEMOMatrix.png"], "m5stick-nemo", "M5Stick NEMO", REPO, SHA) == "NEMOMatrix.png"


def test_writing_a_real_record_only_inserts_lines_and_round_trips():
    """No other line moves: the first full run's YAML re-dump re-wrapped `summary` and re-escaped `seo_title`."""
    import difflib
    from pathlib import Path
    on_disk = (Path(__file__).resolve().parent.parent / "data" / "firmware" / "bruce" / "firmware.md").read_text(encoding="utf-8")
    real = fl.apply(on_disk, None, REPO, "README.md", "2026-11-29")             # the record as it was before any logo
    assert "logo" not in fl._split(real)[0]
    site = {"kind": "site", "url": "https://bruce.computer/img/bruce.png", "page": "https://bruce.computer"}
    out = fl.apply(real, site, REPO, "README.md", "2026-11-29", sha256="a" * 64)
    ops = {tag for tag, *_ in difflib.SequenceMatcher(None, real.splitlines(), out.splitlines()).get_opcodes()}
    assert ops <= {"equal", "insert"}
    fm, _ = fl._split(out)
    assert fm["logo"]["url"] == site["url"] and fm["sources"][-1]["field"] == "logo"
    assert fl.apply(out, None, REPO, "README.md", "2026-11-29") == real          # removal restores the record exactly


# --- review BLOCK of #2282 (2026-11-30): a failed fetch is never "this project has no mark" ---------------------------
# A transient API or site failure must SKIP the record (keep its cited logo), never resolve to a monogram (which
# `--write` turns into deleting the logo and its source row) or to a lower rule (Bruce's site logo -> the banner).
import subprocess as _sp

SHA40 = "a" * 40


class _Proc:
    def __init__(self, code=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


def _fake_gh(monkeypatch, answers):
    """answers: {path-prefix: (code, json-or-'', stderr)}; the first matching prefix answers."""
    import json as _json
    def run(cmd, **kw):
        path = cmd[-1]
        for prefix, (code, body, err) in answers.items():
            if path.startswith(prefix):
                return _Proc(code, _json.dumps(body) if body != "" else "", err)
        raise AssertionError(f"unexpected gh call {path}")
    monkeypatch.setattr(fl.subprocess, "run", run)


RECORD = {"id": "meshtastic", "name": "Meshtastic", "url": "https://github.com/meshtastic/firmware"}
OK = {"repos/meshtastic/firmware/commits/": (0, {"sha": SHA40}, ""),
      "repos/meshtastic/firmware/git/trees/": (0, {"tree": [{"path": "README.md", "type": "blob"}]}, ""),
      "repos/meshtastic/firmware/readme": (0, {"path": "README.md", "content": ""}, ""),
      "repos/meshtastic/firmware": (0, {"default_branch": "main", "homepage": ""}, "")}


@pytest.mark.parametrize("failing", ["repos/meshtastic/firmware/git/trees/", "repos/meshtastic/firmware/readme"])
def test_a_failed_tree_or_readme_call_raises_into_skip_never_a_monogram(monkeypatch, failing):
    answers = {**OK, failing: (1, "", "gh: Server Error (HTTP 502)")}
    _fake_gh(monkeypatch, answers)
    with pytest.raises(RuntimeError):
        fl.resolve_record(RECORD, {}, frozenset())


def test_a_readme_404_is_a_repository_without_a_readme_not_an_error(monkeypatch):
    _fake_gh(monkeypatch, {**OK, "repos/meshtastic/firmware/readme": (1, "", "gh: Not Found (HTTP 404)")})
    mark, repo, readme_path, digest = fl.resolve_record(RECORD, {}, frozenset())
    assert mark is None and readme_path is None and repo == "meshtastic/firmware"


def test_an_unreachable_allowlisted_site_raises_never_falls_to_the_banner(monkeypatch):
    _fake_gh(monkeypatch, {**OK, "repos/meshtastic/firmware": (0, {"default_branch": "main",
                                                                  "homepage": "https://bruce.computer"}, "")})
    def down(url, limit=2_000_000):
        raise OSError("connection reset")
    monkeypatch.setattr(fl, "_get", down)
    with pytest.raises(RuntimeError):
        fl.resolve_record(RECORD, {}, frozenset({"bruce.computer"}))


def test_a_failed_emoji_list_stops_the_run_before_any_record_is_written(monkeypatch, tmp_path, capsys):
    d = tmp_path / "data" / "firmware" / "fennek"
    d.mkdir(parents=True)
    md = d / "firmware.md"
    before = "---\nid: fennek\nname: Fennek\nurl: https://github.com/o/r\nlogo:\n  kind: emoji\n  emoji: x\n  sha: " + SHA40 + "\nsources:\n- field: logo\n  url: https://github.com/o/r/blob/x/README.md\n  verified: '2026-11-30'\n---\n"
    md.write_text(before)
    monkeypatch.setattr(fl, "ROOT", tmp_path)
    monkeypatch.setattr(fl, "load_hosts", lambda: frozenset())
    _fake_gh(monkeypatch, {"emojis": (1, "", "gh: API rate limit exceeded (HTTP 403)")})
    assert fl.main(["--write"]) != 0
    assert md.read_text() == before


def test_a_record_whose_fetch_fails_is_skipped_and_left_exactly_as_it_was(monkeypatch, tmp_path, capsys):
    d = tmp_path / "data" / "firmware" / "meshtastic"
    d.mkdir(parents=True)
    md = d / "firmware.md"
    before = ("---\nid: meshtastic\nname: Meshtastic\nurl: https://github.com/meshtastic/firmware\nlogo:\n  kind: file\n"
              f"  url: https://raw.githubusercontent.com/meshtastic/firmware/{SHA40}/logo.png\n  sha: {SHA40}\nsources:\n"
              "- field: logo\n  url: https://github.com/meshtastic/firmware/blob/x/logo.png\n  verified: '2026-11-30'\n---\n")
    md.write_text(before)
    monkeypatch.setattr(fl, "ROOT", tmp_path)
    monkeypatch.setattr(fl, "load_hosts", lambda: frozenset())
    _fake_gh(monkeypatch, {"emojis": (0, {}, ""), **OK,
                           "repos/meshtastic/firmware/git/trees/": (1, "", "gh: Server Error (HTTP 502)")})
    assert fl.main(["--write"]) == 0
    assert md.read_text() == before and "SKIP   meshtastic" in capsys.readouterr().out
