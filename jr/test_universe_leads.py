"""Board-universe leads (SPEC-demand-work-consumer.md, "Universe work"): a pioarduino registry board the catalog
lacks is ONE lead, a hint for the executor and never a catalog fact. Offline: a small universe fixture for each
rule, then main's own universe and catalog for the invariants (the counts move as the catalog grows)."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import board_alias as ba
import research_work as rw
import universe_leads as ul

REPO = Path(__file__).resolve().parent.parent
PIO = "https://github.com/pioarduino/platform-espressif32/blob/32f6/boards/"
SOURCES = [{"name": "arduino-esp32 boards.txt", "repo": "espressif/arduino-esp32", "ref": "6048",
            "url": "https://raw.githubusercontent.com/espressif/arduino-esp32/6048/boards.txt", "fetched": "2026-09-07",
            "count": 2},
           {"name": "pioarduino boards/*.json", "repo": "pioarduino/platform-espressif32", "ref": "32f6",
            "url": "https://github.com/pioarduino/platform-espressif32/tree/32f6/boards", "fetched": "2026-09-07",
            "count": 13}]


def pio(bid, name, vendor="Acme", soc="esp32-s3", page=None):
    return {"key": f"pioarduino:{bid}", "source": "pioarduino", "id": bid, "name": name, "vendor": vendor,
            "mcu": (soc or "esp32zz").replace("-", ""), "soc": soc, "variant": bid,
            "vendor_url": page or f"https://acme.example/{bid}", "url": f"{PIO}{bid}.json"}


def ard(bid, name, soc="esp32-s3"):
    return {"key": f"arduino-esp32:{bid}", "source": "arduino-esp32", "id": bid, "name": name, "mcu": "esp32s3",
            "soc": soc, "variant": bid, "board_define": bid.upper(),
            "url": "https://raw.githubusercontent.com/espressif/arduino-esp32/6048/boards.txt", "line": 7}


ENTRIES = [
    pio("acme_widget_s3", "Acme Widget S3"),
    pio("esp32dev", "Espressif ESP32 Dev Module", vendor="Espressif", soc="esp32"),
    pio("esp32-p4", "Espressif ESP32-P4 ES (pre rev.300) generic", vendor="Espressif", soc="esp32-p4"),
    pio("esp32-solo1", "Espressif Generic ESP32-solo1 4M Flash", vendor="Espressif", soc="esp32"),
    pio("esp32s3_120_16_8-qio_opi", "ESP32-S3 16MB QIO, 8MB OPI PSRAM", vendor="espressif"),
    pio("esp32-s3-fh4r2", "Espressif ESP32-S3-FH4R2 (4 MB QD, 2MB PSRAM)", vendor="Espressif"),
    pio("esp32s3_powerfeather", "ESP32-S3 PowerFeather", vendor="PowerFeather"),
    pio("acme_known", "Acme Known Board"),                      # the catalog has it
    pio("twin", "Twin Thing XL"),                               # its arduino-esp32 twin resolves through an alias
    pio("nosoc", "Acme No Chip", soc=None),
    pio("acme_frog", "Acme Frog", soc="esp32-c6"),              # a soc the catalog has no record for
    pio("freenove-s3-n8r8", "Freenove ESP32-S3 WROOM N8R8 (8MB Flash / 8MB PSRAM)", vendor="Freenove"),
    pio("freenove_s3_wroom", "Freenove ESP32-S3 WROOM N8R8 (8MB Flash / 8MB PSRAM)", vendor="Freenove"),
    pio("lilygo-t-thing", "LilyGo T-Thing", vendor="LilyGo"),
    pio("ttgo-t-old", "TTGO T-Old", vendor="TTGO", soc="esp32"),
    ard("lonely", "Lonely Arduino Board"),                      # arduino-esp32 only: not this slice
    ard("twin", "Twin"),
]
UNIVERSE = {"generated": "2026-09-07", "sources": SOURCES, "boards": ENTRIES}
BOARDS = {"acme-known": {"id": "acme-known", "name": "Acme Known Board", "aka": [], "soc": "esp32-s3", "brand": "acme"},
          "twin-thing": {"id": "twin-thing", "name": "Twin Thing", "aka": [], "soc": "esp32-s3", "brand": "acme"}}
ALIASES = {"arduino-esp32:twin": {"atlas_id": "twin-thing", "why": "fixture"}}
SOCS = {"esp32", "esp32-s3", "esp32-p4"}
BRANDS = {"lilygo": {"lilygo"}, "freenove": {"freenove"}, "espressif": {"espressif"}}


def build(**kw):
    args = {"boards": BOARDS, "aliases": ALIASES, "socs": SOCS, "brands": BRANDS, **kw}
    return ul.build(copy.deepcopy(kw.pop("universe", UNIVERSE)), **{k: v for k, v in args.items() if k != "universe"})


def keys(state):
    return [lead["source_key"] for lead in state["leads"]]


def test_one_lead_per_unmatched_pioarduino_product_board_in_the_stated_order():
    state = build()
    assert keys(state) == ["pioarduino:freenove-s3-n8r8", "pioarduino:lilygo-t-thing", "pioarduino:ttgo-t-old",
                           "pioarduino:acme_widget_s3", "pioarduino:esp32s3_powerfeather"]
    assert state["generated"] == "2026-09-07"
    assert state["registry"] == {k: SOURCES[1][k] for k in ("name", "repo", "ref", "url", "fetched")}


def test_generic_core_definitions_are_not_products():
    for name in ("Espressif ESP32 Dev Module", "Espressif ESP32-P4 rev.300 generic", "ESP32C3 Dev Module",
                 "Espressif Generic ESP32-solo1 4M Flash", "ESP32-S3 16MB QIO, 8MB OPI PSRAM",
                 "Espressif ESP32-S3-FH4R2 (4 MB QD, 2MB PSRAM)", "ESP32-WROOM-DA Module"):
        assert ul.generic_definition({"name": name}), name
    for name in ("ESP32-S3 PowerFeather", "ESP32S3 CAM LCD", "ESP32-2432S028R CYD", "ESP32 FM DevKit",
                 "Espressif ESP32-S3-USB-OTG", "Onehorse ESP32 Dev Module", "Espressif ESP32-C2-DevKitM-1"):
        assert not ul.generic_definition({"name": name}), name


def test_the_lead_is_a_hint_with_the_registry_as_provenance():
    lead = next(x for x in build()["leads"] if x["source_key"] == "pioarduino:lilygo-t-thing")
    assert lead == {"source_key": "pioarduino:lilygo-t-thing", "entries": ["pioarduino:lilygo-t-thing"],
                    "name_hint": "LilyGo T-Thing", "chip_hint": "esp32-s3", "vendor_hint": "LilyGo",
                    "brand": "lilygo", "page": "https://acme.example/lilygo-t-thing",
                    "registry_url": f"{PIO}lilygo-t-thing.json"}


def test_entries_board_alias_makes_one_board_are_one_lead_and_brand_prefixes_count():
    leads = {x["source_key"]: x for x in build()["leads"]}
    assert leads["pioarduino:freenove-s3-n8r8"]["entries"] == ["pioarduino:freenove-s3-n8r8",
                                                               "pioarduino:freenove_s3_wroom"]
    assert leads["pioarduino:ttgo-t-old"]["brand"] == "lilygo"            # board_alias's vendor prefixes: ttgo
    assert leads["pioarduino:acme_widget_s3"]["brand"] is None


def test_catalogued_boards_their_twins_unknown_socs_and_arduino_only_entries_are_not_leads():
    got = set(keys(build()))
    for k in ("pioarduino:acme_known", "pioarduino:twin", "pioarduino:nosoc", "pioarduino:acme_frog",
              "arduino-esp32:lonely", "pioarduino:esp32dev", "pioarduino:esp32-p4", "pioarduino:esp32-solo1",
              "pioarduino:esp32s3_120_16_8-qio_opi", "pioarduino:esp32-s3-fh4r2"):
        assert k not in got, k


def test_an_entry_without_a_product_page_or_name_is_skipped_never_fatal():
    u = copy.deepcopy(UNIVERSE)
    u["boards"].append({**pio("no_page", "Acme No Page"), "vendor_url": None})
    u["boards"].append({**pio("no_name", ""), "name": None})
    u["boards"].append({**pio("ftp_page", "Acme Ftp"), "vendor_url": "ftp://acme.example/x"})
    assert keys(build(universe=u)) == keys(build())


def test_every_lead_makes_a_readable_universe_provenance():
    state = build()
    for lead in state["leads"]:
        prov = ul.provenance(state, lead, "2026-12-12")
        assert rw.readable_universe_provenance(prov), lead
        assert rw.universe_key(prov).startswith("universe-") and rw.safe_key(rw.universe_key(prov))


def test_the_build_is_deterministic_and_never_mutates_its_inputs():
    u = copy.deepcopy(UNIVERSE)
    before = json.dumps(u, sort_keys=True)
    first = ul.build(u, boards=BOARDS, aliases=ALIASES, socs=SOCS, brands=BRANDS)
    assert json.dumps(u, sort_keys=True) == before
    shuffled = {**u, "boards": list(reversed(u["boards"]))}
    assert ul.build(shuffled, boards=BOARDS, aliases=ALIASES, socs=SOCS, brands=BRANDS) == first


def test_an_unreadable_universe_raises_instead_of_an_empty_list():
    for bad in (None, {}, {"generated": "2026-09-07", "sources": SOURCES}, {"generated": "x", "sources": SOURCES,
                                                                          "boards": []},
                {"generated": "2026-09-07", "sources": SOURCES[:1], "boards": []}):
        try:
            ul.build(bad, boards=BOARDS, aliases=ALIASES, socs=SOCS, brands=BRANDS)
        except ul.UniverseError:
            continue
        raise AssertionError(f"accepted {bad!r}")


# --- main's own universe and catalog --------------------------------------------------------------------------

def test_on_mains_universe_every_lead_is_an_unmatched_pioarduino_product_board_of_a_catalog_soc():
    state = ul.read(REPO)
    universe = json.loads((REPO / "data" / "board_universe.json").read_text(encoding="utf-8"))
    by_key = {e["key"]: e for e in universe["boards"]}
    boards, aliases = ba.atlas_boards(REPO), ba.explicit_aliases()
    assert state["leads"], "main's universe yields no lead"
    seen = set()
    for lead in state["leads"]:
        for k in lead["entries"]:
            e = by_key[k]
            assert e["source"] == "pioarduino" and ba.resolve_entry(e, boards, aliases) is None, k
            assert not ul.generic_definition(e) and k not in seen, k
            seen.add(k)
    for k in ("pioarduino:esp32dev", "pioarduino:esp32-p4", "pioarduino:esp32-p4_r3", "pioarduino:esp32-solo1",
              "pioarduino:esp32s3_120_16_8-qio_opi", "pioarduino:esp32-s3-fh4r2",
              "pioarduino:adafruit_qtpy_esp32s3_nopsram",
              "pioarduino:featheresp32-s2"):     # aliased: builds the Adafruit Feather S2 (research rejected it Dec 13)
        assert k not in seen, k
    # the Unexpected Maker FeatherS2 boards are other products the catalog lacks: the alias above never hides them
    assert {"pioarduino:um_feathers2", "pioarduino:um_feathers2_neo"} <= seen
    freenove = [x for x in state["leads"] if "pioarduino:freenove_esp32_s3_wroom" in x["entries"]]
    assert len(freenove) == 1 and freenove[0]["entries"] == ["pioarduino:freenove-esp32-s3-n8r8",
                                                             "pioarduino:freenove_esp32_s3_wroom"]
    branded = [x["brand"] is not None for x in state["leads"]]
    assert branded == sorted(branded, reverse=True)                  # every catalog-brand lead comes first


def test_the_featheresp32_s2_alias_is_what_takes_it_off_the_leads():
    """Without its explicit alias (jr/board_aliases.json, 2026-12-16) the entry is a lead: no other rule matches a
    definition whose page is another board (adafruit.com/product/4769, the Unexpected Maker FeatherS2)."""
    universe = json.loads((REPO / "data" / "board_universe.json").read_text(encoding="utf-8"))
    boards = ba.atlas_boards(REPO)
    aliases = {k: v for k, v in ba.explicit_aliases().items() if k != "pioarduino:featheresp32-s2"}
    leads = ul.build(universe, boards=boards, aliases=aliases, socs=ul._catalog_socs(REPO),
                     brands=ul._catalog_brands(REPO, boards))["leads"]
    assert any("pioarduino:featheresp32-s2" in x["entries"] for x in leads)
    assert ba.explicit_aliases()["pioarduino:featheresp32-s2"]["atlas_id"] == "adafruit-feather-esp32-s2"
