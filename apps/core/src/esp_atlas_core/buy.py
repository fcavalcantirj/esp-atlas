"""Where to buy (SPEC-monetization.md §2): serve and validate data/buy.json.

The file is written only by scripts/buy_resolver.py. It is not a catalog record: it sits outside
frontmatter.DATA_PATTERNS, so the index, search, ranking, the wizard and Jr never read it, and this module reads
nothing else. Serving fails closed: a missing or malformed file serves no links and never raises.
"""
import copy
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import jsonschema

from esp_atlas_core.paths import DATA_DIR, REPO_ROOT

BUY_FILE = "buy.json"
SCHEMA_PATH = REPO_ROOT / "schema" / "buy.schema.json"
_SECOND_LEVEL = {"co", "com", "net", "org", "ac", "gov", "edu", "or", "ne", "go"}
_CACHE: dict = {}


def registrable_domain(host):
    labels = [x for x in (host or "").lower().rstrip(".").split(".") if x]
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _schema():
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _schema_errors(doc):
    validator = jsonschema.Draft202012Validator(_schema(), format_checker=jsonschema.FormatChecker())
    return [f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
            for e in sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path))]


def validate(doc, board_brands, brand_urls):
    """Errors for a buy document: the schema, every board id a real board, every URL https on its brand's own
    registrable domain, and no board both linked and refused. `board_brands` maps board id -> brand id,
    `brand_urls` brand id -> brand url."""
    errors = _schema_errors(doc)
    if errors or not isinstance(doc, dict):
        return errors
    for board, entries in doc["boards"].items():
        if board not in board_brands:
            errors.append(f"boards/{board}: no such board record")
            continue
        brand_url = brand_urls.get(board_brands[board]) or ""
        for i, entry in enumerate(entries):
            url = urlsplit(entry["url"])
            if url.scheme != "https":
                errors.append(f"boards/{board}/{i}: url must be https")
            elif entry["kind"] == "maker-store" and \
                    registrable_domain(url.hostname) != registrable_domain(urlsplit(brand_url).hostname):
                errors.append(f"boards/{board}/{i}: {url.hostname} is not on the brand's own domain")
    for board in doc["refusals"]:
        if board not in board_brands:
            errors.append(f"refusals/{board}: no such board record")
        if board in doc["boards"]:
            errors.append(f"{board}: both linked and refused")
    return errors


def load(data_dir=None):
    """The buy document, or None when the file is missing or fails the schema. Cached per process when the data
    tree is immutable (a deployed API), like frontmatter.parse_frontmatter."""
    path = Path(data_dir if data_dir is not None else DATA_DIR) / BUY_FILE
    immutable = os.environ.get("ESP_ATLAS_IMMUTABLE_DATA") == "1"
    key = str(path)
    if immutable and key in _CACHE:
        return copy.deepcopy(_CACHE[key])
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc = doc if not _schema_errors(doc) else None
    except (OSError, ValueError):
        doc = None
    if immutable:
        _CACHE[key] = copy.deepcopy(doc)
    return doc


def entries_for(board_id, data_dir=None):
    """The board's where-to-buy entries; [] when it has none or the file cannot be served."""
    doc = load(data_dir)
    if not doc:
        return []
    return list(doc["boards"].get(board_id) or [])
