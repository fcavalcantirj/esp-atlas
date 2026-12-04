"""scripts/seo_titles.py — SERP titles from search demand (site-360 leftovers S1, 2026-11-29). Pure: a saved GSC pull
and the firmware records in, a dry-run diff out; `write_title` edits one record's frontmatter."""
from pathlib import Path

import seo_titles as st

PAGE = "https://esp-atlas.com/firmware/"


def pull(pages, queries):
    return {"gsc_page": [{"keys": [PAGE + p], "impressions": i, "clicks": 0, "ctr": c, "position": pos}
                         for p, i, c, pos in pages],
            "gsc_page_query": [{"keys": [PAGE + p, q], "impressions": i, "clicks": 0, "ctr": 0, "position": 5}
                               for p, q, i in queries]}


RECORDS = {
    "flipper-zero-esp32-adv": {"name": "Flipper Zero Meets Cardputers",
                               "summary": "Flipper Zero ESP32 Port is a firmware that brings the Flipper Zero user interface."},
    "evil-portal-m5stack": {"name": "Evil Portal for Cardputer",
                            "summary": "Evil Portal is firmware for the M5 Stick C Plus and M5 Cardputer that creates a fake Wi-Fi network."},
    "picoware": {"name": "Picoware", "summary": "Picoware is an open-source custom firmware."},
    "m5cardputer-webradio": {"name": "M5Cardputer_WebRadio Cardputer and Adv",
                             "summary": "M5Cardputer_WebRadio is firmware for the M5Cardputer that streams internet radio."},
    "quiet": {"name": "Quiet", "summary": "Not in demand."},
}

PULL = pull(
    pages=[("flipper-zero-esp32-adv", 1337, 0.017, 7.5), ("evil-portal-m5stack", 281, 0.014, 9.3),
           ("picoware", 242, 0.012, 7.0), ("m5cardputer-webradio", 103, 0.019, 6.9),
           ("bruce", 740, 0.020, 10.1), ("quiet", 99, 0.01, 3.0), ("esp32marauder", 569, 0.021, 9.1)],
    queries=[("flipper-zero-esp32-adv", "flipper zero esp32 port", 195), ("flipper-zero-esp32-adv", "flipper zero port", 47),
             ("evil-portal-m5stack", "evil cardputer", 10), ("evil-portal-m5stack", "evil portal", 4),
             ("picoware", "picoware", 121),
             ("m5cardputer-webradio", "cardputer adv fm radio", 8), ("m5cardputer-webradio", "cardputer radio", 6)])


def plan(pull_doc=PULL, records=RECORDS):
    return {p.id: p for p in st.plan(pull_doc, records)}


def test_only_pages_that_rank_but_are_not_clicked_are_candidates():
    assert sorted(plan()) == ["evil-portal-m5stack", "flipper-zero-esp32-adv", "m5cardputer-webradio", "picoware"]


def test_a_query_phrase_the_record_states_becomes_the_title_in_the_records_own_casing():
    p = plan()["flipper-zero-esp32-adv"]
    assert p.action == "change" and p.title == "Flipper Zero ESP32 Port — Flipper Zero Meets Cardputers"
    assert p.query == "flipper zero esp32 port" and len(p.title) <= 60


def test_words_the_record_has_but_not_as_a_phrase_are_refused_with_the_reason():
    """'evil cardputer' is another project's name (Evil-Cardputer): both words are on the page, the phrase is not."""
    p = plan()["evil-portal-m5stack"]
    assert p.action == "refuse" and p.title is None
    assert "evil cardputer" in p.reason and "below 20" in p.reason          # 10 impressions, and not a phrase here


def test_a_query_whose_words_the_record_lacks_is_refused():
    p = plan()["m5cardputer-webradio"]
    assert p.action == "refuse" and "not a phrase in the record" in p.reason


def test_a_title_that_already_carries_the_query_is_kept():
    p = plan()["picoware"]
    assert p.action == "keep" and "already" in p.reason


def test_a_title_over_sixty_characters_or_without_the_phrase_is_never_produced():
    long_name = {"name": "An Extremely Long Firmware Name That Fills The Whole Title Budget",
                 "summary": "Flipper Zero ESP32 Port in a sentence."}
    p = plan(records={**RECORDS, "flipper-zero-esp32-adv": long_name})["flipper-zero-esp32-adv"]
    assert p.action == "change" and p.title == "Flipper Zero ESP32 Port — flash guide" and len(p.title) <= 60
    assert st.valid_title("x" * 61, "x") is False
    assert st.valid_title("Bruce — flash guide", "flipper zero esp32 port") is False
    assert st.valid_title("Flipper Zero ESP32 Port — flash guide", "flipper zero esp32 port") is True


def test_the_same_inputs_give_the_same_plan_and_the_diff_names_every_decision():
    a, b = st.plan(PULL, RECORDS), st.plan(PULL, RECORDS)
    assert a == b
    diff = st.render_diff(a)
    assert diff.splitlines() == [
        "CHANGE flipper-zero-esp32-adv: '(formula)' -> 'Flipper Zero ESP32 Port — Flipper Zero Meets Cardputers' (query 'flipper zero esp32 port', 195 impressions)",
        "REFUSE evil-portal-m5stack: " + plan()["evil-portal-m5stack"].reason,
        "KEEP picoware: " + plan()["picoware"].reason,
        "REFUSE m5cardputer-webradio: " + plan()["m5cardputer-webradio"].reason,
    ]


def test_write_title_inserts_after_name_or_replaces_and_touches_nothing_else(tmp_path):
    md = tmp_path / "firmware.md"
    md.write_text("---\nid: f\ntype: firmware\nname: Flipper Zero Meets Cardputers\nurl: https://x\n---\n\nBody.\n")
    st.write_title(md, "Flipper Zero ESP32 Port — Flipper Zero Meets Cardputers")
    assert md.read_text() == ("---\nid: f\ntype: firmware\nname: Flipper Zero Meets Cardputers\n"
                              "seo_title: \"Flipper Zero ESP32 Port \\u2014 Flipper Zero Meets Cardputers\"\n"
                              "url: https://x\n---\n\nBody.\n")
    st.write_title(md, "Other — title")
    assert md.read_text().count("seo_title:") == 1 and 'seo_title: "Other \\u2014 title"' in md.read_text()


def test_the_real_records_load_name_and_summary(tmp_path):
    repo = Path(__file__).resolve().parent.parent
    recs = st.load_records(repo / "data" / "firmware")
    assert recs["flipper-zero-esp32-adv"]["name"] == "Flipper Zero Meets Cardputers"
    assert "Flipper Zero ESP32 Port" in recs["flipper-zero-esp32-adv"]["summary"]
