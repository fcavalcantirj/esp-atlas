"""EspAtlas Jr — Track A: grounded board-field backfill (SPEC-data-completion.md).

DETERMINISTIC, GROUNDED, cite-or-omit backfill of the FINITE board ground. For every
Espressif board missing any of `download_mode`, `usb_serial`, or `getting_started`, it
fetches that board's OFFICIAL Espressif dev-kit user-guide page, extracts ONLY
explicitly-stated fields via plain text/regex over the fetched doc, and writes them into
the board's frontmatter — each quote-and-cited to that URL. Anything it cannot ground is
OMITTED, never guessed.

The PlatformIO manifest and the Arduino-ESP32 boards.txt (pinned commits) are corroboration only
(owner mandate G3, jr/board_corroboration.py): they never write `usb_serial` or `download_mode`;
a vendor `usb_serial` they contradict is withheld and routed to review (`needs_review`), and
download mode is never inferred from the chip.

This is SAFETY-CRITICAL: a wrong download-mode instruction can leave a user unable to
flash (or brick) their board. So the rule is strictly cite-or-omit — when the doc does
not explicitly state a field, the field is left absent.

NO LLM and NO API KEY anywhere here: the extraction is regex/text over the fetched page.
Every side effect (network fetch, git, gh) is injected behind a function so tests use
fakes and the real fetch only runs on an actual run.

Scope v1 = ESPRESSIF boards only (docs.espressif.com dev-kit user guides are structured
and consistent). Non-Espressif boards are OUT of scope and are only LISTED as
"needs doc URL" — never modified.

    python3 jr/board_backfill.py            # real run (opens a PR); do NOT run in CI
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent           # the esp-atlas repo root

# esp_atlas_core lives under apps/core/src — make the module self-contained (mirrors
# scripts/data_completion.py) so it imports with or without PYTHONPATH set.
_CORE_SRC = REPO / "apps" / "core" / "src"
if str(_CORE_SRC) not in sys.path:
    sys.path.insert(0, str(_CORE_SRC))
from esp_atlas_core.frontmatter import parse_frontmatter  # noqa: E402,F401 (re-exported for tests)
from esp_atlas_core.paths import DATA_DIR  # noqa: E402

FETCH_USER_AGENT = "esp-atlas-jr/0.1 (+https://esp-atlas.com; board-backfill bot)"
# Room for the largest source (the pinned Arduino-ESP32 boards.txt is ~3 MB). A body over the
# cap is a clean miss, never a silently truncated text that could drop a board's lines.
FETCH_MAX_BYTES = 8_000_000

# The fields this backfill can ground, in write order (also the frontmatter order).
BACKFILL_FIELDS = ("download_mode", "usb_serial", "getting_started", "images", "dimensions_mm")
# A field source whose board record cites no page for it (nothing was fetched), or whose page read names no one page
# that states it (FieldSource.locate): not doc_unreachable.
NO_SOURCE_PAGE = "no_source_page"
# Fields only a vendor FIELD source grounds (jr/vendor_extractors): on a board's worklist only when its brand has one,
# and never read off the vendor doc page. `images` (2026-12-04): its photo comes only from the page the board cites for
# the whole record; the doc-page heuristics (jr/board_image_extractors.py) ground nothing any more.
SOURCED_FIELDS = ("images", "dimensions_mm")


# ─── vendor doc-URL resolver layer (moved to jr/board_doc_resolvers.py) ────────
# The per-vendor doc-URL resolvers, their verified per-board URL/slug maps, the
# VENDOR_DOC_RESOLVERS registry and the VENDOR_UNGROUNDABLE_FIELDS gate were split into
# board_doc_resolvers.py once this file neared the ~900-line ceiling. They are re-imported
# here UNCHANGED so board_backfill.chip_seg / board_user_guide_url / USER_GUIDE_BASE /
# doc_url_candidates / <vendor>_doc_candidates / VENDOR_DOC_RESOLVERS / etc. resolve exactly
# as before (behaviour-preserving; identical URLs, identical output). backfill_board() and
# run() below drive off VENDOR_DOC_RESOLVERS / VENDOR_UNGROUNDABLE_FIELDS from this import.
from board_doc_resolvers import (  # noqa: E402,F401
    ADAFRUIT_DOC_BASE,
    ADAFRUIT_DOC_PATHS,
    DFROBOT_DOC_URLS,
    ELECROW_DOC_URLS,
    FREENOVE_DOC_URLS,
    DOC_URL_OVERRIDES,
    HELTEC_DOC_BASE,
    LILYGO_DOC_BASE,
    LILYGO_DOC_PATHS,
    LOLIN_DOC_BASE,
    M5STACK_DOC_BASE,
    M5STACK_DOC_PATHS,
    SEEED_DOC_URLS,
    SPARKFUN_DOC_URLS,
    UM_DOC_BASE,
    USER_GUIDE_BASE,
    VENDOR_DOC_RESOLVERS,
    VENDOR_UNGROUNDABLE_FIELDS,
    WAVESHARE_DOC_URLS,
    adafruit_doc_candidates,
    board_user_guide_url,
    chip_seg,
    dfrobot_doc_candidates,
    doc_url_candidates,
    elecrow_doc_candidates,
    freenove_doc_candidates,
    heltec_doc_candidates,
    lilygo_doc_candidates,
    lolin_doc_candidates,
    m5stack_doc_candidates,
    seeed_doc_candidates,
    sparkfun_doc_candidates,
    unexpected_maker_doc_candidates,
    waveshare_doc_candidates,
)


def resolve_soc(fm: dict, data_root: Path) -> str | None:
    """The board's effective soc id: its own `soc`, or its `module`'s `soc` (resolved
    through data/modules/<module>/module.md). None when neither resolves."""
    if fm.get("soc"):
        return fm["soc"]
    module = fm.get("module")
    if module:
        mpath = Path(data_root) / "modules" / module / "module.md"
        if mpath.exists():
            try:
                mfm, _ = parse_frontmatter(mpath)
            except (ValueError, OSError):
                return None
            return (mfm or {}).get("soc")
    return None


# ─────────────────────────── fetch (injected on real runs) ───────────────────────────

def default_fetch(url: str) -> dict:
    """Plain GET of an official user-guide page with a short timeout. Returns
    {"ok": True, "status": 200, "text": <raw html>} on 200, else {"ok": False, ...}.
    A 404 or ANY failure is a clean miss (ok=False) so the caller SKIPS the board and
    records it 'doc-unreachable' — never inventing. No crawling, no JS, one request."""
    if not url or not url.startswith(("http://", "https://")):
        return {"ok": False, "status": None, "error": f"not an http(s) url: {url!r}"}
    req = urllib.request.Request(url, headers={"User-Agent": FETCH_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            charset = r.headers.get_content_charset() or "utf-8"
            body = r.read(FETCH_MAX_BYTES + 1)
            if len(body) > FETCH_MAX_BYTES:
                return {"ok": False, "status": getattr(r, "status", 200),
                        "error": f"body too large (> {FETCH_MAX_BYTES} bytes)"}
            return {"ok": True, "status": getattr(r, "status", 200),
                    "text": body.decode(charset, "ignore")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "error": f"HTTP {e.code}"}
    except Exception as e:  # noqa: BLE001 — any fetch failure = clean miss, board skipped
        return {"ok": False, "status": None, "error": f"{type(e).__name__}: {e}"}


# ─────────────────────────── extraction (regex/text, NO LLM) ───────────────────────────

def _visible_text(raw: str) -> str:
    """Strip scripts/styles/tags and unescape entities to readable page text; collapse
    whitespace so sentence-splitting is stable. Idempotent on already-plain text."""
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw or "")
    # site chrome is never a statement about the product (2026-11-26: LILYGO's global <header><nav> menu
    # "Driver of CH9102" sits on every product page, and became T-Display-S3's usb_serial)
    text = re.sub(r"(?is)<(header|nav|footer)\b[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _sentences(text: str) -> list[str]:
    """Split page text into trimmed sentences on ./!/? boundaries."""
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def extract_download_mode(text: str) -> dict | None:
    """Grounded download-mode extraction (SPEC cite-or-omit):

      * MANUAL — a single sentence that explicitly names the button sequence: it names the
        Firmware Download / upload mode AND the Boot button AND the second button, which
        Espressif docs write as either "Reset" or "EN" (EN is the ESP32 reset/enable pin),
        e.g. "Holding down Boot and then pressing Reset initiates Firmware Download mode" or
        "...pressing EN initiates Firmware Download mode". Audio (esp-adf) boards phrase the
        same act as "...initiates the firmware upload mode" — treated as equivalent.
        -> {"mode": "manual", "steps": <that exact sentence>}.
      * MANUAL (m5stack family) — those docs state download mode in a different grammar with
        NO "Boot" sequence: under a "Download Mode" label / binding a physical button action
        to entering it (PaperS3/StickS3 "...press and hold the reset button..."). Grounds the
        CONCISE instruction sentence only — it must name "download mode" AND carry an
        imperative AFFIRMATIVE ENGAGE action (press/hold/long-press/connect/plug) in the SAME
        sentence, so a result-only confirmation ("When the internal green LED flashes, the
        device has successfully entered download mode") is NOT captured, a bare-"release" half-
        instruction (m5cardputer's tail, whose hold-G0 precondition is stranded in a spec
        table) is NOT captured, and a flattened spec-table blob (over _M5_STEPS_MAX chars,
        which also contains the words "download mode") is skipped. -> {"mode": "manual",
        "steps": <that exact instruction sentence>}. Runs only after the Espressif branch, so
        Espressif boards are byte-identical.
      * MANUAL (Seeed XIAO family) — the XIAO wiki calls the identical ESP32 ROM-download state
        "bootloader mode" (entered via the BOOT button), which is semantically the same as
        download mode. Grounds a sentence that BOTH names "bootloader mode" AND carries an
        imperative BOOT-button ENGAGE action (hold/press BOOT), so descriptive hardware lines
        ("...a bootloader mode button on the board.") and the non-actionable "you can try to
        put XIAO into BootLoader mode..." hint do NOT ground. UF2 lines are skipped: the UF2
        flow (board appears as a USB drive) is a DIFFERENT mechanism, not the esptool ROM-
        download entry. -> {"mode": "manual", "steps": <that exact instruction sentence>}.
      * AUTO — a sentence that explicitly BINDS an auto-word to a flashing verb: `auto-reset`,
        or `automatic(ally)` sitting next to download/flash/bootloader (in either order). The
        auto-word MUST be tied to the flashing act, not merely co-occur in the sentence — some
        vendor pages say "automatic port recognition" (the OS auto-detecting the serial PORT),
        which is NOT an auto-download claim and MUST NOT ground (m5stack PaperS3). -> {"mode": "auto"}.
      * Neither found -> None (OMIT). NEVER guessed — a wrong step can brick a board.
      `\\bEN\\b` is matched with word boundaries so it only catches the standalone EN button,
      never the fragment inside "then"/"when"/"enter"."""
    for s in _sentences(text):
        low = s.lower()
        names_mode = "download mode" in low or "firmware upload mode" in low
        second_button = "reset" in low or re.search(r"\ben\b", low) is not None
        if names_mode and "boot" in low and second_button:
            return {"mode": "manual", "steps": s.rstrip(".")}
    for s in _sentences(text):  # m5stack-family manual phrasing (no Boot sequence)
        low = s.lower()
        if "download mode" not in low or len(s) > _M5_STEPS_MAX:
            continue
        if _M5_MANUAL_ACTION_RE.search(low):
            return {"mode": "manual", "steps": s.rstrip(".")}
    for s in _sentences(text):  # Seeed XIAO family: "bootloader mode" == ROM download mode
        low = s.lower()
        if "bootloader mode" not in low or len(s) > _M5_STEPS_MAX:
            continue
        if "uf2" in low:  # UF2 flow (USB-drive), NOT the esptool ROM-download entry — skip
            continue
        # Ground ONLY when the sentence BOTH names bootloader mode AND carries an imperative
        # physical BOOT-button action (hold/press BOOT). This excludes descriptive hardware
        # lines ("...a bootloader mode button on the board.") and the non-actionable
        # "you can try to put XIAO into BootLoader mode..." hint (cite-or-omit, flash-critical).
        if "boot" in low and _M5_MANUAL_ACTION_RE.search(low):
            return {"mode": "manual", "steps": s.rstrip(". ")}
    for s in _sentences(text):
        m = _AUTO_DOWNLOAD_RE.search(s.lower())
        # "does not support automatic download" is the OPPOSITE claim (2026-11-26): a negation before the
        # auto-word in the same sentence never grounds auto
        if m and not _NEGATION_RE.search(s.lower()[:m.start()]):
            return {"mode": "auto"}
    return None


# m5stack manual download-mode: an imperative AFFIRMATIVE ENGAGE action bound (same
# sentence) to entering download mode. Matches press / press-and-hold / long press / hold /
# connect / plug. Deliberately NOT bare "flash(es)"/"enter(ed)" (a result-only confirmation
# line must not ground), and deliberately NOT "release": a release presupposes a prior HOLD,
# so a sentence whose only action is "release" is a HALF-instruction (it tells the user to
# let go of a button they were never told to hold) — worse than an omission on a flash-
# critical field. m5cardputer's tail sentence ("...release the button, and the device will
# enter download mode") is exactly that fragment; its hold-G0 precondition survives only
# inside a flattened >_M5_STEPS_MAX spec table, so cardputer correctly OMITS (cite-or-omit).
_M5_MANUAL_ACTION_RE = re.compile(
    r"\b(?:press(?:ing)?|hold(?:ing)?|connect|plug)\b", re.I)
# Concise-instruction guard: genuine m5stack instruction sentences are short; a flattened
# spec/feature table (which also contains the words "download mode") runs to hundreds of
# chars — never quote one as `steps`.
_M5_STEPS_MAX = 300


# Auto-download only grounds when an auto-word is BOUND to a flashing verb — not merely
# present in a (table-flattened) sentence. `auto[- ]?reset` is unambiguous; otherwise
# `automatic(ally)` must sit within two words of download/flash/bootloader (either order).
# This deliberately EXCLUDES "automatic port recognition" (serial-port auto-detect, not
# auto-flash) so a wrong download-mode claim is never written (cite-or-omit, flash-critical).
_AUTO_DOWNLOAD_RE = re.compile(
    r"auto[- ]?reset"
    r"|automatic(?:ally)?\s+(?:\w+\s+){0,2}(?:download|flash(?:ing)?|bootloader)"
    r"|(?:download|flash(?:ing)?|bootloader)(?:\s+\w+){0,3}\s+automatic(?:ally)?",
    re.I,
)


# A statement is about the product only when it is not negated, not about a driver package, and not about
# an optional accessory (2026-11-26: the M5Stack Core Basic and Core2 for AWS pages name CP2104 and CH9102
# in driver lists and "two chip versions" lines; first-token matching wrote ch9102 for both).
_NEGATION_RE = re.compile(r"\b(?:not|no|without|never|instead of)\b|n't\b", re.I)
_DRIVER_CTX_RE = re.compile(r"driver|\bvcp\b|download|install|\.zip|\.exe|\.pkg", re.I)
_ACCESSORY_RE = re.compile(r"optional|sold separately|adapter|accessor(?:y|ies)", re.I)
_CHIP_RE = re.compile(r"cp2102n|cp2102|cp2104|ch9102|ch343|ch340|ft2232|ft232", re.I)
_CHIP_ENUM = {"cp2102n": "cp2102n", "cp2102": "cp2102", "cp2104": "cp2104", "ch9102": "ch9102", "ch343": "ch343",
              "ch340": "ch340", "ft2232": "other", "ft232": "other"}


def _clause_before(low: str, i: int, width: int = 60) -> str:
    """The text before position i, cut at the last sentence or clause boundary within `width` chars."""
    seg = low[max(0, i - width):i]
    cut = max(seg.rfind(". "), seg.rfind("; "), seg.rfind(", "))
    return seg[cut + 2:] if cut >= 0 else seg


_CONTESTED_RE = re.compile(r"removed|replaced|deleted|discontinued|dropped", re.I)


def _contested(low: str) -> set:
    """Chips the page itself marks as removed or replaced ("USB to Serial Chip CP2102 Removed CP2102" in Heltec's
    V3/V4 comparison; "CP2104 replaced with CH9102F"): never evidence for the product, wherever else named."""
    out = set()
    for m in _CHIP_RE.finditer(low):
        if _CONTESTED_RE.search(low[max(0, m.start() - 15):m.start()]) or _CONTESTED_RE.search(low[m.end():m.end() + 15]):
            out.add(_CHIP_ENUM[m.group(0)])
    return out


def _mention_kind(low: str, start: int, end: int) -> str | None:
    """How a mention at [start, end) speaks about the product: "direct" (a statement about the board),
    "driver" (a driver/download/install instruction for it), or None (negated, or an optional accessory: never
    evidence)."""
    before = _clause_before(low, start)
    if _NEGATION_RE.search(before) or _ACCESSORY_RE.search(before) or _ACCESSORY_RE.search(low[end:end + 25]):
        return None
    around = low[max(0, start - 60):min(len(low), end + 25)]
    # the whole sentence counts too: "Two driver-chip versions are available: CP210X (for CP2104) and CP34X (for
    # CH9102)" names its driver words far before the second chip
    head = low[max(0, start - 300):start]
    tail = low[end:end + 300]
    b = max(head.rfind(". "), head.rfind("! "), head.rfind("? "))
    e = min([i for i in (tail.find(". "), tail.find("! "), tail.find("? ")) if i >= 0] or [len(tail)])
    sentence = head[b + 2 if b >= 0 else 0:] + low[start:end] + tail[:e]
    return "driver" if (_DRIVER_CTX_RE.search(around) or _DRIVER_CTX_RE.search(sentence)) else "direct"


def _positive(low: str, start: int, end: int) -> bool:
    return _mention_kind(low, start, end) is not None


def _schema_usb_serial() -> set:
    import json
    try:
        return set(json.loads((REPO / "schema" / "board.schema.json").read_text())["properties"]["usb_serial"]["enum"])
    except (OSError, ValueError, KeyError):
        return set()


# Most-specific token first so cp2102n is never miscounted as cp2102 (and ft2232h → ft2232).
_BRIDGE_TOKENS = (
    ("cp2102n", "cp2102n"),
    ("cp2102", "cp2102"),
    ("ch9102", "ch9102"),
    ("ch343", "ch343"),
    ("ch340", "ch340"),
    ("ft2232", "other"),    # FTDI (e.g. ESP-WROVER-KIT's FT2232HL) — no dedicated enum value yet,
    ("ft232", "other"),     # so map to the schema-valid "other" (never emit a value outside the
)                           # usb_serial enum, or the guard rejects the board and the tick aborts)


# Espressif user guides that DON'T name the part number still state, verbatim in the
# components table, that the board carries a dedicated bridge: "Single USB-to-UART bridge
# chip provides transfer rates up to 3 Mbps" / "Integrated USB-UART Bridge Chip". That is an
# explicit, citeable claim that a USB-UART bridge exists — which the schema has a dedicated
# enum for: "usb-uart-bridge-unspecified". We require the words "bridge chip" (not a bare
# "USB-to-UART bridge") so a passing mention of a UART interface is NOT mistaken for a chip.
_UNSPEC_BRIDGE_RE = re.compile(r"usb[- ]?(?:to[- ]?)?uart bridge chip", re.I)


def explain_usb_serial(text: str) -> tuple[str | None, str]:
    """(value, why). The bridge chip only from POSITIVE statements about this product (see _positive):
    exactly one distinct chip, inside the schema enum, or OMIT with the reason. With no chip stated: the native
    USB-Serial-JTAG statement, then an explicit unnamed "USB-to-UART bridge chip", under the same rules."""
    low = (text or "").lower()
    kinds = {"direct": set(), "driver": set()}
    contested = _contested(low)
    for m in _CHIP_RE.finditer(low):
        k = _mention_kind(low, m.start(), m.end())
        if k:
            kinds[k].add(_CHIP_ENUM[m.group(0)])
    if contested:
        named = kinds["direct"] | kinds["driver"]
        if named - contested:
            # a removed/replaced chip next to another one: the product changed chips across revisions
            return None, f"chips changed across revisions ({', '.join(sorted(named | contested))}): omitted"
        kinds = {"direct": set(), "driver": set()}
    # direct statements decide; driver instructions only when the page states nothing directly
    tier, found = ("direct", kinds["direct"]) if kinds["direct"] else ("driver", kinds["driver"])
    chips = sorted(found)
    if len(chips) > 1:
        return None, f"several chips named ({tier}: {', '.join(chips)}): omitted"
    if chips:
        enum = _schema_usb_serial()
        if enum and chips[0] not in enum:
            return None, f"chip {chips[0]} is not in the schema usb_serial enum: omitted"
        return chips[0], f"one chip named ({tier})"
    for m in re.finditer(r"usb[-_ ]serial[-_ /]jtag", low):
        if _positive(low, m.start(), m.end()):
            return "native-usb-serial-jtag", "native USB-Serial-JTAG stated"
    for m in _UNSPEC_BRIDGE_RE.finditer(low):
        if _positive(low, m.start(), m.end()):
            return "usb-uart-bridge-unspecified", "an unnamed USB-to-UART bridge chip stated"
    return None, "no positive statement of a bridge chip or native USB"


def extract_usb_serial(text: str) -> str | None:
    """Grounded usb_serial extraction, most-specific first (every branch returns a value in
    the schema's usb_serial enum, never outside it):

      1. the bridge chip the page NAMES (cp2102n/cp2102/ch343/ch340/ch9102, or FTDI → other);
      2. native USB-Serial-JTAG, if the page states it;
      3. an explicitly-stated but UNNAMED "USB-to-UART bridge chip" -> usb-uart-bridge-unspecified.

    A named chip takes precedence (it's the default flashing path on Espressif devkits).
    Nothing stated -> None (OMIT). This is flash-critical: only ever emit what the doc says."""
    return explain_usb_serial(text)[0]


# ─────────────────────────── per-board backfill ───────────────────────────

def _is_present(value) -> bool:
    """Mirror scripts/data_completion.py: present + non-empty counts as already-filled."""
    if value is None:
        return False
    if isinstance(value, (str, list, dict)):
        return len(value) > 0
    return True


def _needs(fm: dict, field: str) -> bool:
    """Whether the record still lacks `field`. `images` is lacking while it has no `photo` (2026-12-05: 60 boards carry
    only a pinout); the photo is then written into that block (backfill_board), the pinout untouched."""
    if field == "images" and isinstance(fm.get("images"), dict):
        return not _is_present(fm["images"].get("photo"))
    return not _is_present(fm.get(field))


def photo_added(base: dict, head: dict) -> bool:
    """`head` adds a `photo` to an `images` block `base` already has without one, and changes nothing else in it: the
    gated addition `images` (the publisher here and the trusted gate, scripts/check_claims.py, read it the same way)."""
    b, h = base.get("images"), head.get("images")
    return (isinstance(b, dict) and isinstance(h, dict) and not _is_present(b.get("photo"))
            and _is_present(h.get("photo")) and {k: v for k, v in h.items() if k != "photo"} == b)


def _missing_fields(fm: dict, brand: str | None = None) -> list[str]:
    sourced = FIELD_SOURCES.get(brand, {})
    return [f for f in BACKFILL_FIELDS
            if _needs(fm, f) and (f not in SOURCED_FIELDS or f in sourced)]


# ─── per-vendor doc-page image extractors (jr/board_image_extractors.py) ──────
# Re-exported unchanged (board_backfill.extract_images / _m5stack / _adafruit / _lilygo, IMAGE_EXTRACTORS), but no
# longer wired: since 2026-12-04 `images` is a SOURCED field, grounded only by a vendor's field source from the page
# the board itself cites (jr/vendor_extractors, SPEC-vendor-image-grounding.md "Cited-page photo resolver"). The doc
# page is a constructed URL and its heuristics picked one of several images (and pinouts) by filename or position;
# once `images` is a gated field they would publish unvetted values.
# The per-field skip reasons every source reports (jr/board_manifest.py).
from board_manifest import (  # noqa: E402
    DOC_UNREACHABLE,
    FIELD_ABSENT,
    NO_PATTERN_MATCH,
    SOURCE_GATED,
)
# The PlatformIO manifest (G3a) and the Arduino-ESP32 boards.txt (G3b), both at pinned commits, are
# CORROBORATION ONLY (owner mandate G3): consulted and cited, never written.
import board_corroboration  # noqa: E402
from vendor_extractors import FIELD_SOURCES, VENDOR_DOC_EXTRACTORS  # noqa: E402
from board_image_extractors import (  # noqa: E402,F401
    IMAGE_EXTRACTORS,
    extract_images,
    extract_images_adafruit,
    extract_images_lilygo,
    extract_images_m5stack,
)


def _extract_for(text: str, url: str, missing: list[str], raw: str | None = None,
                 brand: str = "espressif") -> dict:
    """The groundable subset of `missing`, each mapped to its extracted value. Only
    fields the doc explicitly states are included (cite-or-omit); getting_started is
    always groundable once the doc resolved 200 (the link is real)."""
    out: dict = {}
    if "download_mode" in missing:
        dm = extract_download_mode(text)
        if dm is not None:
            out["download_mode"] = dm
    if "usb_serial" in missing:
        us = extract_usb_serial(text)
        vendor = VENDOR_DOC_EXTRACTORS.get(brand, {}).get("usb_serial")
        if us is None and vendor is not None:
            us = vendor(raw or "")
        if us is not None:
            out["usb_serial"] = us
    if "getting_started" in missing:
        out["getting_started"] = url
    return out


# The fields a machine may publish: each one's resolver passed its adversarial suite (2026-11-26). The single
# source of truth: scripts/check_claims.py re-derives exactly these, and the tick's backfill PR carries only these.
# 2026-11-28: read from jr/gated_fields.json, a HUMAN-ONLY file, so no machine-merged PR can widen the trusted gate
# (resolver PR #2204 added a field to the tuple that used to live here; this module is not human-only).
GATED_FIELDS = tuple(json.loads((Path(__file__).resolve().parent / "gated_fields.json").read_text(encoding="utf-8"))["fields"])


def gated_only(base_text: str, head_text: str) -> str | None:
    """`base_text` plus ONLY the gated fields `head_text` adds (with each one's own new citation), in the writer's
    format; None when it adds no gated field. 2026-11-27: the stage also writes `images`, the trusted check refuses
    an ungated field, and every backfill PR (#2146) failed whole and was timed out, again and again."""
    from esp_atlas_core.frontmatter import parse_frontmatter_text
    fb, body = parse_frontmatter_text(base_text or "")
    fh, _ = parse_frontmatter_text(head_text or "")
    if not fb or not fh:
        return None
    added = [k for k in GATED_FIELDS if k in fh and (k not in fb or (k == "images" and photo_added(fb, fh)))]
    if not added:
        return None
    fm = {k: v for k, v in fb.items() if k != "sources"}
    sources = list(fb.get("sources") or [])
    new_sources = [s for s in (fh.get("sources") or []) if s not in sources]
    for k in added:
        fm[k] = fh[k]
        sources += [s for s in new_sources if s.get("field") == k]
    fm["sources"] = sources
    front = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False, allow_unicode=True).strip()
    return f"---\n{front}\n---\n\n{(body or '').strip()}\n"


def _write_fields(path: Path, fm: dict, body: str, extracted: dict, citations: dict,
                 today: str) -> None:
    """Add ONLY the extracted (missing) fields to the frontmatter, each with its own
    {field, url, verified} source entry appended (the exact shape the C5 uses), the url being
    the source that grounded THAT field (`citations[field]`). Existing fields and their existing
    citations are preserved untouched; `sources` is kept last."""
    sources = fm.pop("sources", None) or []
    for field in BACKFILL_FIELDS:  # deterministic order
        if field not in extracted:
            continue
        if not _needs(fm, field):  # belt-and-suspenders: never overwrite a filled field
            continue
        fm[field] = extracted[field]
        sources.append({"field": field, "url": citations[field], "verified": today})
    fm["sources"] = sources
    front = yaml.safe_dump(fm, sort_keys=False, default_flow_style=False, allow_unicode=True).strip()
    path.write_text(f"---\n{front}\n---\n\n{body.strip()}\n")


def backfill_board(path: Path, data_root: Path, fetch, today: str, write: bool = True,
                   fields: tuple = BACKFILL_FIELDS) -> dict:
    """Backfill ONE board.md. Returns a report entry with `status`:
      * "complete"    — nothing was missing (not part of the worklist).
      * "skipped"     — doc-unreachable / no-soc / nothing-groundable; NOT modified.
      * "backfilled"  — >=1 missing field grounded and written; `written`/`omitted` list
                        which; `partial` is True when some missing field was omitted.
    `write=False` (the tick's dry-run) grounds exactly the same way but leaves the file alone:
    `written` then names what a real run WOULD write, `values` what, and `modified` is False.
    `fields` limits the board to those BACKFILL_FIELDS (the others are neither grounded nor written)."""
    fm, body = parse_frontmatter(path)
    board_id = fm.get("id") or path.parent.name
    brand = fm.get("brand") or path.parent.parent.name
    base = {"board_id": board_id, "brand": brand, "path": path, "modified": False}

    # Vendor-doc resolver selected by the board's brand. A brand with no registered
    # resolver is left COMPLETELY unmodified (matches today's behaviour where non-Espressif
    # brands are never touched) — reported skipped/no-resolver, not backfilled.
    resolver = VENDOR_DOC_RESOLVERS.get(brand)
    if resolver is None:
        return {**base, "status": "skipped", "reason": "no-resolver", "url": None}

    missing = [f for f in _missing_fields(fm, brand) if f in fields]
    if not missing:
        return {**base, "status": "complete"}

    soc = resolve_soc(fm, data_root)
    if not soc:
        return {**base, "status": "skipped", "reason": "no-soc", "url": None}

    res, url = _fetch_first(resolver(board_id, soc), fetch)
    extracted, vendor_reasons = _ground_from_vendor(res, url, missing, brand)
    citations = {f: url for f in extracted}

    # The toolchain sources only corroborate the vendor's board-specific values: a value of theirs
    # is never written, and one that disagrees withholds the vendor's and routes it to review.
    toolchain = board_corroboration.consult(fm, board_id, soc, data_root, missing, fetch)
    corroboration = board_corroboration.assess(extracted, toolchain)
    review = board_corroboration.needs_review(corroboration)
    for field in review:
        del extracted[field]
        del citations[field]
        vendor_reasons[field] = board_corroboration.NEEDS_REVIEW
    # after the review: a usb_serial withheld every run must not keep the field sources waiting forever
    sourced = _ground_from_field_sources(fm, brand, missing, extracted, fetch)
    withheld = board_corroboration.judge(sourced["values"], toolchain, corroboration)  # a field source's too (G3)
    if withheld:  # read again without it: a withheld value must not hold another field's page either
        first, sourced = sourced, _ground_from_field_sources(fm, brand, [f for f in missing if f not in withheld],
                                                             extracted, fetch)
        sourced["url"], sourced["read"] = sourced["url"] or first["url"], sourced["read"] or first["read"]
        for f in withheld:
            sourced["reasons"].setdefault(FIELD_SOURCES[brand][f].name, {})[f] = board_corroboration.NEEDS_REVIEW
        review += withheld
    extracted.update(sourced["values"])
    if isinstance(extracted.get("images"), dict) and isinstance(fm.get("images"), dict):
        extracted["images"] = {**fm["images"], **extracted["images"]}   # the photo beside the block's pinout
    citations.update({f: sourced["url"] for f in sourced["values"]})
    if sourced["url"] and (sourced["values"] or res is None):
        url = sourced["url"]  # the document this run read for the board
    field_reasons = _field_reasons(missing, extracted, vendor_reasons,
                                   {**sourced["reasons"],
                                    **board_corroboration.source_reasons(toolchain, corroboration)})
    checked = {"corroboration": corroboration, "needs_review": review,
               "field_reasons": field_reasons}

    if not extracted:
        reason = ("needs-review" if review else
                  "doc-unreachable" if res is None and not sourced["read"] else "nothing-groundable")
        return {**base, "status": "skipped", "reason": reason, "url": url, **checked}

    if write:
        _write_fields(path, fm, body, extracted, citations, today)
    written = [f for f in BACKFILL_FIELDS if f in extracted]
    omitted = [f for f in missing if f not in extracted]
    return {**base, "status": "backfilled", "url": url,
            "written": written, "omitted": omitted, "partial": bool(omitted), "modified": write,
            "values": {f: extracted[f] for f in written}, "citations": citations, **checked}


def _fetch_first(candidates: list[str], fetch) -> tuple[dict | None, str | None]:
    """The first candidate doc URL that fetches 200, cited as the slug that actually resolved;
    (None, last candidate) when none does, (None, None) when the resolver had none."""
    for u in candidates:
        r = fetch(u)
        if r.get("ok"):
            return r, u
    return None, (candidates[-1] if candidates else None)


def _ground_from_vendor(res: dict | None, url: str | None, missing: list[str],
                        brand: str) -> tuple[dict, dict]:
    """(extracted, reasons) from the vendor doc page: every missing field is either grounded or
    carries the reason it was not."""
    if res is None:
        return {}, {f: DOC_UNREACHABLE for f in missing}
    raw = res.get("text", "")
    text = _visible_text(raw)
    # Fields this vendor's doc source cannot reliably ground (a shared page element false-
    # positives the extractor) are excluded from extraction — never written — but kept in
    # `missing` so they surface honestly as OMITTED (cite-or-omit).
    gated = VENDOR_UNGROUNDABLE_FIELDS.get(brand, frozenset())
    extracted = _extract_for(text, url, [f for f in missing if f not in gated and f not in SOURCED_FIELDS], raw=raw,
                             brand=brand)
    reasons = {f: SOURCE_GATED if f in gated else _vendor_miss_reason(f, text, raw)
               for f in missing if f not in extracted}
    return extracted, reasons


def _ground_from_field_sources(fm: dict, brand: str, missing: list[str], extracted: dict, fetch) -> dict:
    """{"values", "url", "read", "reasons"} from the brand's field sources (jr/vendor_extractors) for the missing
    fields the vendor doc left unfilled: `url` the page read (or the last one tried), `read` whether one fetched.
    One cited document per board per run: when the vendor doc grounded a gated field the field sources wait for a
    later run, so every gated field a backfill PR adds for a board cites the one url the trusted gate
    (scripts/check_claims.py) re-derives."""
    out: dict = {"values": {}, "url": None, "read": False, "reasons": {}}
    sources = FIELD_SOURCES.get(brand, {})
    todo = [f for f in missing if f in sources and f not in extracted]
    if not todo or any(f in GATED_FIELDS for f in extracted):
        return out
    raw = text = None
    for field in todo:
        src = sources[field]
        candidates = src.candidates(fm)
        if out["read"] and out["url"] in candidates:
            pass  # the page this run already read
        elif out["values"]:
            continue  # another page: a later run (a page that grounded nothing does not hold the run)
        elif not candidates:
            out["reasons"].setdefault(src.name, {})[field] = NO_SOURCE_PAGE
            continue
        else:
            res, u, miss = _read_field_page(src, candidates, fetch)
            if res is not None or not out["read"]:
                out["url"] = u or out["url"]  # an unreachable page never displaces one this run read
            if res is not None:
                out["read"] = True
                raw = res.get("text", "")
                text = _visible_text(raw)
            if miss:
                out["reasons"].setdefault(src.name, {})[field] = miss
                continue
        value = src.extract(raw, out["url"]) if src.html else src.extract(text)
        if value is None:
            out["reasons"].setdefault(src.name, {})[field] = _vendor_miss_reason(field, text, raw)
        else:
            out["values"][field] = value
    return out


def _read_field_page(src, candidates: list[str], fetch) -> tuple[dict | None, str | None, str | None]:
    """(response, url, None) for the page a field source reads: the first candidate that fetches, or the page it names
    (FieldSource.locate). Else (None, url, DOC_UNREACHABLE) when no page fetched, or (the candidate's response, its url,
    NO_SOURCE_PAGE) when the candidate read names no one page: that page was read, and grounds nothing."""
    res, u = _fetch_first(candidates, fetch)
    if res is None:
        return None, u, DOC_UNREACHABLE
    if src.locate is None:
        return res, u, None
    page = src.locate(res.get("text", ""), u)
    if page is None:
        return res, u, NO_SOURCE_PAGE
    if page == u:
        return res, u, None
    res = fetch(page)
    return (res, page, None) if res.get("ok") else (None, page, DOC_UNREACHABLE)


# A page that MENTIONS a field's topic but grounds nothing is a no_pattern_match (an extractor
# could learn its phrasing); a page that never mentions it is field_absent (another source is
# needed). Deliberately broad: it only labels a miss, it never writes a value.
_TOPIC_RES = {
    "download_mode": re.compile(r"download mode|upload mode|bootloader|\bboot\b", re.I),
    "dimensions_mm": re.compile(r"\bdimensions?\b", re.I),
    "usb_serial": re.compile(r"\busb\b.{0,40}\b(?:serial|uart|jtag|bridge|cdc)\b"
                             r"|\b(?:serial|uart|jtag|bridge)\b.{0,40}\busb\b", re.I),
}


def _vendor_miss_reason(field: str, text: str, raw: str) -> str:
    if field == "images":
        mentioned = re.search(r"<img\b|og:image", raw or "", re.I) is not None
    else:
        topic = _TOPIC_RES.get(field)
        mentioned = topic is not None and topic.search(text) is not None
    return NO_PATTERN_MATCH if mentioned else FIELD_ABSENT


def _field_reasons(missing: list[str], extracted: dict, vendor: dict, later: dict) -> dict:
    """{field: {"vendor": reason[, "<source>": reason, ...]}} for every missing field left
    unfilled; `later` maps each later source name to its {field: reason}, in the order tried."""
    out: dict = {}
    for field in missing:
        if field in extracted:
            continue
        out[field] = {"vendor": vendor.get(field, FIELD_ABSENT)}
        for source, reasons in later.items():
            if field in reasons:
                out[field][source] = reasons[field]
    return out


# ─────────────────────────── run (worklist over espressif) ───────────────────────────

def run(data_root: Path | None = None, fetch=default_fetch, today: str | None = None) -> dict:
    """Backfill every board whose brand has a REGISTERED vendor doc resolver
    (VENDOR_DOC_RESOLVERS) and is missing any backfill field. Brands with no resolver yet
    are LISTED (needs_doc_url) and never touched. Today only "espressif" is registered, so
    the processed set is identical to the v1 espressif-only worklist. Returns {backfilled,
    skipped, needs_doc_url, today}."""
    root = Path(data_root) if data_root is not None else DATA_DIR
    today = today or datetime.now(timezone.utc).date().isoformat()
    boards_dir = root / "boards"

    report: dict = {"backfilled": [], "skipped": [], "needs_doc_url": [], "today": today}

    for brand_dir in sorted(p for p in boards_dir.glob("*") if p.is_dir()):
        if brand_dir.name in VENDOR_DOC_RESOLVERS:
            for path in sorted(brand_dir.glob("*/board.md")):
                entry = backfill_board(path, root, fetch, today)
                if entry["status"] == "backfilled":
                    report["backfilled"].append(entry)
                elif entry["status"] == "skipped":
                    report["skipped"].append(entry)
                # "complete" boards are intentionally silent (not on the worklist)
        else:
            for path in sorted(brand_dir.glob("*/board.md")):
                report["needs_doc_url"].append(f"{brand_dir.name}/{path.parent.name}")

    return report


# ─────────────────────────── orchestration (git/gh injected) ───────────────────────────

def default_git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True)


def default_gh(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], cwd=REPO, capture_output=True, text=True)


def branch_name(now: datetime | None = None) -> str:
    """jr-board-backfill-YYYYMMDD-HHMM in UTC — one branch per backfill run."""
    now = now or datetime.now(timezone.utc)
    return f"jr-board-backfill-{now.strftime('%Y%m%d-%H%M')}"


def changed_paths(report: dict) -> list[str]:
    """The board.md paths (relative to the repo root) actually modified this run — ONLY
    the backfilled boards, nothing else in the tree."""
    paths = []
    for entry in report["backfilled"]:
        p = Path(entry["path"])
        try:
            paths.append(str(p.relative_to(REPO)))
        except ValueError:
            paths.append(str(p))
    return paths


def pr_body(report: dict) -> str:
    """Deterministic PR body: every backfilled board with which fields it got (marking
    the partial ones), plus the boards skipped (doc-unreachable / nothing groundable) and
    the non-Espressif boards still needing a doc URL. Every value read off the report —
    nothing invented."""
    lines = ["Jr's Track-A board backfill — grounded, cite-or-omit "
             f"(verified {report.get('today', '')}).", ""]
    lines.append(f"### Backfilled ({len(report['backfilled'])})")
    if not report["backfilled"]:
        lines.append("- none")
    for e in report["backfilled"]:
        tag = " · partial" if e.get("partial") else ""
        got = ", ".join(f"`{f}`" for f in e.get("written", []))
        line = f"- `{e['board_id']}` — {got}{tag} — {e.get('url', '')}"
        others = [f"`{f}` via {u}" for f, u in (e.get("citations") or {}).items()
                  if u != e.get("url")]
        if others:
            line += f" ({'; '.join(others)})"
        if e.get("omitted"):
            line += f" (omitted: {', '.join(e['omitted'])})"
        lines.append(line)
        lines += _corroboration_lines(e)

    lines += ["", f"### Skipped ({len(report['skipped'])})"]
    if not report["skipped"]:
        lines.append("- none")
    for e in report["skipped"]:
        lines.append(f"- `{e['board_id']}` — {e.get('reason', '')} — {e.get('url', '') or 'n/a'}")
        lines += _corroboration_lines(e)

    others = report.get("needs_doc_url", [])
    lines += ["", f"### Out of scope — needs doc URL ({len(others)})",
              "Non-Espressif boards are not modified in v1 (no consistent official doc "
              "template yet)."]
    for b in others:
        lines.append(f"- `{b}`")

    lines += [
        "",
        "Cite-or-omit STRICTLY: every written field carries its own `{field,url,verified}` "
        "citation to the board's official vendor doc; anything it did not explicitly state "
        "was OMITTED (a wrong download-mode step is safety-critical). The PlatformIO "
        "espressif32 manifest and the Arduino-ESP32 core boards.txt, each at a pinned commit, "
        "are corroboration only: they never write a field, and a `usb_serial` they contradict "
        "is withheld for review. No LLM, no API key — extraction is regex/text over the "
        "fetched doc.",
        "",
        "**Bot proposes, humans dispose** — skim, then merge (or drop any you don't want).",
        "",
        "— 🤖 EspAtlas Jr · Track A (finite-ground backfill)",
    ]
    return "\n".join(lines)


def _corroboration_lines(entry: dict) -> list[str]:
    """What the toolchain sources said about the board, each value with its pinned citation."""
    return [f"  - {note}" for note in
            board_corroboration.describe(entry.get("corroboration") or {})]


def open_backfill_pr(report: dict, git=default_git, gh=default_gh,
                     now: datetime | None = None) -> dict:
    """Create a fresh branch, commit ONLY the changed board.md files, and open a PR
    against main summarizing what was backfilled and skipped. Always creates+switches to
    the branch FIRST; no git call ever references `main` (the only 'main' is the
    `gh pr create --base main` API call). Returns {branch, pr_ok, pr_url}."""
    now = now or datetime.now(timezone.utc)
    branch = branch_name(now)
    paths = changed_paths(report)
    git("checkout", "-B", branch)
    git("add", *paths)
    n = len(report["backfilled"])
    subject = f"feat(boards): jr Track-A backfill of {n} board(s)"
    git("commit", "-m", subject)
    git("push", "-u", "origin", branch)
    pr = gh("pr", "create", "--base", "main", "--head", branch,
            "--title", subject, "--body", pr_body(report))
    return {"branch": branch, "pr_ok": pr.returncode == 0, "pr_url": pr.stdout.strip()}


def main(run=run, git=default_git, gh=default_gh, now: datetime | None = None,
         data_root: Path | None = None, fetch=default_fetch, today: str | None = None) -> dict:
    report = run(data_root=data_root, fetch=fetch, today=today)
    if not report["backfilled"]:
        review = [e for e in report["skipped"] if e.get("needs_review")]
        print(f"jr-board-backfill: nothing to backfill — no board fields grounded "
              f"({len(report['skipped'])} skipped, {len(review)} needing review)")
        for e in review:  # a conflict opens no PR here, so a human must see it in the output
            for note in board_corroboration.describe(e["corroboration"]):
                print(f"  {e['board_id']}: {note}")
        return {"report": report, "pr": None}
    pr = open_backfill_pr(report, git=git, gh=gh, now=now)
    link = pr.get("pr_url") or "(PR creation failed)"
    print(f"jr-board-backfill: {len(report['backfilled'])} board(s) backfilled — "
          f"PR {link} · branch {pr['branch']}")
    return {"report": report, "pr": pr}


if __name__ == "__main__":
    main()
