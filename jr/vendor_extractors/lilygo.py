"""lilygo field extractors (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page photo resolver",
2026-12-04).

lilygo's store page (`lilygo.cc/products/<slug>`, the page a board record cites for the whole record) states its
product image as `og:image` (http) and `og:image:secure_url` (https), the same file its gallery leads with; its
schema.org Product names no image. The photo is that one og:image (vendor_extractors.page_image.og_photo).
Fixtures: jr/fixtures/vendor_images/SOURCES.md.

download_mode (resolver work resolver-4d1f466517db913ef570a8db, 2026-12-24): the store page never states how to enter
download mode; the product's page on LILYGO's documentation site (`wiki.lilygo.cc/products/<series>/<slug>/`) does, as
one entry of its FAQ section (`<h2 id="faq">`): `<li><p><strong>Q. Upload keeps failing?</strong><br> A. Hold the BOOT
button while plugging the T-Dongle-S3 into the computer USB port to enter download mode. …</p></li>`. The answer is
quoted whole, as the page writes it: a precondition ("Ensure USB CDC On Boot is enabled.") and the way back ("press RST
to exit download mode") are part of it. A FAQ that speaks of download mode or BOOT anywhere but in one such answer is
omitted: T-Display-S3 (a bold line over a bullet list: it cannot be quoted whole), T-Beam (BOOT steps that never name
the mode).
Only the FAQ is read: the Quick Start's upload hint is another wording of the same act, never compared (as the m5stack
extractor reads only its Download Mode sections). Fixtures: jr/fixtures/doc_resolvers/lilygo/SOURCES.md.

usb_serial (resolver work resolver-35658ca5d89364a53770f01a, 2026-12-28): the same wiki page, its one Arduino IDE
settings table (see extract_usb_serial); the backfill's toolchain corroboration (G3) judges the value like a vendor doc
page's."""
from __future__ import annotations

import html
import re

from vendor_extractors.page_image import cited_page, og_photo

_PRODUCT_PAGE_RE = re.compile(r"^https://lilygo\.cc/products/[A-Za-z0-9-]+/?$")
OWN = ("lilygo.cc",)


def product_page_candidates(fm: dict) -> list[str]:
    """The one lilygo.cc product page the board record cites for the whole record (or its images), or []."""
    return cited_page(fm, _PRODUCT_PAGE_RE)


def extract_photo(raw: str, page_url: str) -> dict | None:
    """{"photo": <the page's one og:image>}, or None."""
    photo = og_photo(raw, page_url, OWN)
    return {"photo": photo} if photo else None


# The board's own wiki page. Its <series> folder is not derivable from the board id (t-deck -> t-deck-series,
# t5-e-paper-s3-pro -> t5-series) and the store page links only to the wiki root, so this is an explicit map: each page
# opened on 2026-12-24 (200, its <title> naming the board). The wiki has no T-QT Pro page (404): that board is not mapped.
WIKI_BASE = "https://wiki.lilygo.cc/products"
WIKI_PATHS: dict[str, str] = {
    "lilygo-t-beam": "t-beam-series/t-beam",
    "lilygo-t-beam-supreme": "t-beam-series/t-beam-supreme",
    "lilygo-t-deck": "t-deck-series/t-deck",
    "lilygo-t-display": "t-display-series/t-display",
    "lilygo-t-display-s3": "t-display-series/t-display-s3",
    "lilygo-t-display-s3-amoled": "t-display-series/t-display-s3-amoled",
    "lilygo-t-dongle-s3": "t-dongle-series/t-dongle-s3",
    "lilygo-t-embed": "t-embed-series/t-embed",
    "lilygo-t-watch-s3": "t-watch-series/t-watch-s3",
    "lilygo-t5-epaper-s3-pro": "t5-series/t5-e-paper-s3-pro",
}


def wiki_page_candidates(fm: dict) -> list[str]:
    """The wiki page of the board's own product, or [] when the wiki has none for it."""
    path = WIKI_PATHS.get(fm.get("id") or "")
    return [f"{WIKI_BASE}/{path}/"] if path else []


# the FAQ section: its heading up to the next h2
_FAQ_SECTION_RE = re.compile(r'<h2 id="faq"[^>]*>.*?</h2>(?P<body>.*?)(?=<h2\b|$)', re.I | re.S)
# one FAQ entry: the bold question, an optional line break, then the answer, all in the entry's one paragraph (an answer
# that runs on into a list or a second paragraph is not this shape, so it is never cut short)
_ENTRY_RE = re.compile(r"<li>\s*<p>\s*<strong>\s*Q\.(?P<question>(?:(?!</strong>).)*)</strong>\s*(?:<br\s*/?>)?\s*"
                       r"A\.(?P<answer>(?:(?!</p>).)*)</p>\s*</li>", re.I | re.S)
# what makes FAQ text about entering download mode: the mode by name, the bootloader, the BOOT button (however cased) or
# its pin (the IDE's "Upload Mode" menu and its "USB CDC On Boot" option are neither)
_TOPIC_RE = re.compile(r"\bdownload mode\b|\bbootloader\b|\bboot\s+(?:button|key)\b|(?-i:\bBOOT\b)"
                       r"|\b(?:GPIO|IO)0\b", re.I)
_MODE_RE = re.compile(r"\bdownload mode\b", re.I)
# the instruction: a sentence that opens by holding or pressing BOOT ("Hold the BOOT button …", "Hold the trackball
# center button (BOOT), …"), before the answer first names download mode: the entry, not a caveat ("Do not hold BOOT …",
# "It isn't necessary to press BOOT …") nor a way out first ("Press RST to exit download mode; hold BOOT …")
_BOOT_ENGAGE_RE = re.compile(r"(?:^|[.;!?]\s+)(?:press\s+and\s+hold|hold|press)(?:\s+down)?\s+(?:the\s+)?"
                             r"(?:[\w-]+\s+){0,3}?\(?(?-i:BOOT)\b", re.I)
_NOT_MANUAL_RE = re.compile(r"\bautomatic|\bby itself\b|\bon its own\b|\bno need\b", re.I)
# the question asks how to flash this board; an entry naming another chip on it (T-Deck's ESP32-C3 keyboard) is
# another's
_FLASHING_QUESTION_RE = re.compile(r"\b(?:flash|upload|download|burn|program)", re.I)
_OTHER_CHIP_RE = re.compile(r"\bESP32|\bkeyboard\b|\bMCU\b|\bcoprocessor\b", re.I)
# inline tags are text as the page shows it; a line break is a space; any other tag is a block the answer cannot hold
_INLINE_TAG_RE = re.compile(r"</?(?:a|b|code|em|i|span|strong|sub|sup|u)\b[^>]*>|<br\s*/?>", re.I)
_STEPS_MAX = 600


def _text(fragment: str) -> str | None:
    """The fragment's visible text, or None when it holds a block tag (its text would run on across blocks)."""
    fragment = _INLINE_TAG_RE.sub(lambda m: " " if m.group(0).lower().startswith("<br") else "", fragment)
    if "<" in fragment:
        return None
    return re.sub(r"\s+", " ", html.unescape(fragment)).strip()


def _visible(fragment: str) -> str:
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", fragment))


def _engages_boot(answer: str) -> bool:
    engage, mode = _BOOT_ENGAGE_RE.search(answer), _MODE_RE.search(answer)
    return engage is not None and mode is not None and engage.start() < mode.start()


def _instruction(question: str | None, answer: str | None) -> str | None:
    """The answer when its entry is one complete manual instruction to put this board in download mode: a question about
    flashing it, an answer that names download mode and holds or presses BOOT; else None."""
    if (not question or not answer or len(answer) > _STEPS_MAX or not _FLASHING_QUESTION_RE.search(question)
            or _OTHER_CHIP_RE.search(question) or _OTHER_CHIP_RE.search(answer) or not _engages_boot(answer)
            or _NOT_MANUAL_RE.search(answer)):
        return None
    return answer.rstrip(".").rstrip()


def extract_download_mode(raw: str, page_url: str) -> dict | None:
    """{"mode": "manual", "steps": <the one FAQ answer that puts the board in download mode, as written>}; None when the
    page has no FAQ section or two, or its FAQ speaks of download mode or BOOT anywhere but in complete manual
    instructions (an entry of another shape, a question about another chip, an answer that never names the mode), or in
    two different ones (then which one is the board's would be a guess: never pick another)."""
    sections = list(_FAQ_SECTION_RE.finditer(raw or ""))
    if len(sections) != 1:
        return None
    body = sections[0].group("body")
    found = set()
    for entry in _ENTRY_RE.finditer(body):
        if not _TOPIC_RE.search(_visible(entry.group(0))):
            continue
        steps = _instruction(_text(entry.group("question")), _text(entry.group("answer")))
        if steps is None:
            return None
        found.add(steps)
    if _TOPIC_RE.search(_visible(_ENTRY_RE.sub(" ", body))):
        return None  # the FAQ speaks of it where no one entry can be quoted whole
    return {"mode": "manual", "steps": found.pop()} if len(found) == 1 else None


# usb_serial (resolver work resolver-35658ca5d89364a53770f01a, 2026-12-28): the store page cannot ground it (its nav
# names "Driver of CH9102" on every product); the wiki page states the port in its Quick Start's one Arduino IDE
# settings table (`<th>Arduino IDE Setting</th><th>Value</th>`): a "USB Mode" row that is the ESP32-S3's
# USB-Serial-JTAG peripheral ("Hardware CDC and JTAG", "CDC and JTAG") and a "USB CDC On Boot" row "Enable"/"Enabled"
# (the console is that port), for a "Board" that is one ESP32-S3 (Arduino-ESP32's USB Mode menu, which the row is, is
# an S3 board's: a C3/C6 board has none, so such a row under one is a pasted table). A page that names a USB bridge
# chip anywhere states no one port.
_SETTINGS_TABLE_RE = re.compile(r"<table\b[^>]*>(?:(?!</table>).)*?<th\b[^>]*>\s*Arduino IDE Setting\s*</th>"
                                r"(?P<body>(?:(?!</table>).)*)</table>", re.I | re.S)
# a row keyed in a <td> or a <th> cell
_ROW_RE = re.compile(r"<tr\b[^>]*>\s*<(?P<cell>t[dh])\b[^>]*>(?P<key>(?:(?!</t[dh]>).)*)</(?P=cell)>\s*<td\b[^>]*>"
                     r"(?P<value>(?:(?!</td>).)*)</td>\s*</tr>", re.I | re.S)
_SERIAL_JTAG_MODE_RE = re.compile(r"(?:Hardware\s+)?CDC\s+and\s+JTAG", re.I)
_CDC_ON_RE = re.compile(r"Enabled?", re.I)
_S3_RE = re.compile(r"\bESP32-?S3\b", re.I)
_CHIP_RE = re.compile(r"\bESP32", re.I)
# a USB bridge as a page names it: a part (CH34x, CH910x, CP210x, FT23x/FT2232, PL2303) or the kind ("USB to UART",
# "USB-Serial", "USB2TTL", "UART bridge", "USB to serial/JTAG"); the S3's own bare "USB-Serial-JTAG" is no bridge
_BRIDGE_CHIP_RE = re.compile(r"\b(?:ch34\d\w*|ch910\w*|cp210\w*|ft2?23\w*|pl2303\w*|uart[- ]bridge"
                             r"|usb[- ]?(?:to[- ]?|2)(?:uart|serial|ttl)"
                             r"|usb[- ]?(?:uart|serial|ttl)\b(?![-_ /]*jtag))", re.I)
NATIVE_USB_SERIAL_JTAG = "native-usb-serial-jtag"


def _settings(body: str) -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for row in _ROW_RE.finditer(body):
        key = re.sub(r"\s+", " ", _visible(row.group("key"))).strip()
        rows.setdefault(key.lower(), []).append(re.sub(r"\s+", " ", _visible(row.group("value"))).strip())
    return rows


def _one(rows: dict[str, list[str]], key: str, pattern: re.Pattern) -> bool:
    values = rows.get(key, [])
    return len(values) == 1 and pattern.fullmatch(values[0]) is not None


def _one_s3_board(rows: dict[str, list[str]]) -> bool:
    values = rows.get("board", [])
    return len(values) == 1 and _S3_RE.search(values[0]) is not None and len(_CHIP_RE.findall(values[0])) == 1


def extract_usb_serial(raw: str, page_url: str) -> str | None:
    """"native-usb-serial-jtag" when the page's one Arduino IDE settings table sets USB Mode to the USB-Serial-JTAG
    peripheral and USB CDC On Boot on, for one ESP32-S3 board; None when the page has no such table or two, a row
    is missing, repeated or another value, or the page names a USB bridge chip anywhere (outside its site chrome)."""
    raw = raw or ""
    tables = list(_SETTINGS_TABLE_RE.finditer(raw))
    if len(tables) != 1:
        return None
    rows = _settings(tables[0].group("body"))
    if not (_one(rows, "usb mode", _SERIAL_JTAG_MODE_RE) and _one(rows, "usb cdc on boot", _CDC_ON_RE)
            and _one_s3_board(rows)):
        return None
    if _BRIDGE_CHIP_RE.search(_visible(re.sub(r"(?is)<(script|style|header|nav|footer)\b[^>]*>.*?</\1>", " ", raw))):
        return None
    return NATIVE_USB_SERIAL_JTAG
