"""The demand gap classifier and a board family's variants (2026-12-04, found by the ALIGN spike).

The literal failing input is the Search Console term `advanceos cardputer` (docs/demand/2026-12-04.json: 129 impressions,
3 clicks, CTR 0.0233, position 8.0). It resolves to board `m5cardputer` (the word "cardputer") and firmware
`advanceos-for-cardputer`; the catalog's only AdvanceOS recipe is `m5cardputer-adv__advanceos-for-cardputer`, and the
project's own README says "AdvanceOS is a lightweight operating system for the Cardputer ADV". The classifier called it
UNCOVERED, a pairing gap asking Jr to add AdvanceOS on the original Cardputer, which the project does not support. A
recipe on a variant of the named board's family (an id starting with `<board>-`) covers the term."""
from __future__ import annotations

import demand

FW = {"advanceos-for-cardputer"}
PAIRS = {"m5cardputer-adv__advanceos-for-cardputer"}
METRICS = {"impressions": 129, "clicks": 3, "ctr": 0.0233, "position": 8.0}


def resolved(board):
    return {"board": board, "board_model": None, "chip": "esp32-s3", "firmware_token": "advanceos-for-cardputer",
            "capability": [], "part": None}


def test_advanceos_cardputer_is_covered_by_its_cardputer_adv_recipe():
    assert demand.classify_gap(resolved("m5cardputer"), FW, PAIRS, METRICS) == demand.GAP_COVERED_OK


def test_a_board_with_no_recipe_in_its_family_is_still_a_pairing_gap():
    assert demand.classify_gap(resolved("lilygo-t-deck"), FW, PAIRS, METRICS) == demand.GAP_UNCOVERED


def test_a_family_is_matched_on_a_whole_id_segment_never_a_bare_prefix():
    pairs = {"m5stick-cplus2__advanceos-for-cardputer"}
    assert demand.classify_gap(resolved("m5stick-c"), FW, pairs, METRICS) == demand.GAP_UNCOVERED
