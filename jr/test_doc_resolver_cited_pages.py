"""Boards admitted after the vendor resolver maps were written (2026-09-10/11) resolve to the vendor
page their own record already cites (incident 214785f8dec6: unmapped boards were skipped
doc-unreachable and cooled forever, so the backfill lane produced nothing)."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import board_backfill as bb

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

CITED_PAGES = {
    ("adafruit", "adafruit-pycamera-s3"): "https://learn.adafruit.com/adafruit-memento-camera-board",
    ("m5stack", "m5stack-core"): "https://docs.m5stack.com/en/core/basic",
    ("m5stack", "m5stack-core-aws"): "https://docs.m5stack.com/en/core/core2_for_aws",
    ("m5stack", "m5stack-cores3-se"): "https://docs.m5stack.com/en/products/sku/K128-SE",
    ("m5stack", "m5stick-c"): "https://docs.m5stack.com/en/core/m5stickc",
    ("m5stack", "m5stack-fire"): "https://docs.m5stack.com/en/core/fire",
    ("m5stack", "m5stick-cplus"): "https://docs.m5stack.com/en/core/m5stickc_plus",
    ("seeed", "xiao-esp32c5"): "https://wiki.seeedstudio.com/xiao_esp32c5_getting_started/",
    ("seeed", "xiao-esp32s3-sense"): "https://wiki.seeedstudio.com/xiao_esp32s3_getting_started/",
}


@pytest.mark.parametrize("brand,board_id", sorted(CITED_PAGES))
def test_board_resolves_to_the_page_its_record_cites(brand, board_id):
    path = DATA / "boards" / brand / board_id / "board.md"
    fm, _ = bb.parse_frontmatter(path)
    cited = {s.get("url") for s in fm.get("sources") or [] if isinstance(s, dict)}
    url = CITED_PAGES[(brand, board_id)]
    assert url in cited
    assert bb.VENDOR_DOC_RESOLVERS[brand](board_id, bb.resolve_soc(fm, DATA)) == [url]


# Their PinMap section's first image is an IMU axis diagram (fire) or the schematic (StickC Plus), which
# extract_images_m5stack takes as the pinout. They were left unmapped for that (incident 214785f8dec6) until
# the stage stopped publishing `images` (incident 0a6272058890); unmapped, they cooled doc-unreachable forever
# (incident 214785f8dec6-2). Mapped, the stage must still never write that image.
WRONG_PINOUT = {
    "m5stack-fire": "https://docs.m5stack.com/static/mpu6886_bmm150_axis.png",
    "m5stick-cplus": "https://docs.m5stack.com/static/m5stickc_plus_sch_01.webp",
}


def _write_record_before_getting_started(src: Path, dst: Path) -> None:
    """Copy the committed record as it stood before the stage grounded its getting_started (field and
    citation dropped), so the fixture does not depend on whether a tick PR already backfilled it
    (incident acdad64deee3-2: PR #2235 added fire's getting_started and this test went red on it)."""
    fm, body = bb.parse_frontmatter(src)
    fm.pop("getting_started", None)
    fm["sources"] = [s for s in fm.get("sources") or [] if not (isinstance(s, dict) and s.get("field") == "getting_started")]
    front = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False, allow_unicode=True).strip()
    dst.write_text(f"---\n{front}\n---\n\n{body}\n")


@pytest.mark.parametrize("board_id", sorted(WRONG_PINOUT))
def test_board_whose_pinmap_section_leads_with_another_image_publishes_no_image(tmp_path, board_id):
    import stage_backfill
    from test_stage_backfill import Ctx
    rel = f"data/boards/m5stack/{board_id}/board.md"
    (tmp_path / rel).parent.mkdir(parents=True)
    _write_record_before_getting_started(ROOT / rel, tmp_path / rel)
    base, _ = bb.parse_frontmatter(tmp_path / rel)
    url = CITED_PAGES[("m5stack", board_id)]
    page = f'<html><body><h2 id="pinmap">PinMap</h2><img src="{WRONG_PINOUT[board_id]}"></body></html>'
    assert bb.extract_images_m5stack(page, url) == {"pinout": WRONG_PINOUT[board_id]}

    def fetch(u):
        return {"ok": True, "status": 200, "text": page} if u == url else {"ok": False, "status": 404, "error": "HTTP 404"}
    res = stage_backfill.run(Ctx(tmp_path), budget=1, fetch=fetch)
    assert res.paths == [rel]
    head, _ = bb.parse_frontmatter(tmp_path / rel)
    assert {k: v for k, v in head.items() if k not in base and k != "sources"} == {"getting_started": url}
