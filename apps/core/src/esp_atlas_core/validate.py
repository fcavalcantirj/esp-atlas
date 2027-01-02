"""Shared record validation for esp-atlas data.

Single implementation behind scripts/validate.py (the CI gate), the `esp-atlas
validate` CLI command, and the API's POST /validate — so a human or agent can
self-check a proposed soc/module/board record before opening a PR, using exactly
the rules CI enforces. It checks: JSON Schema conformance against schema/<kind>.schema.json
(which itself carries the source-or-omit rule via each schema's non-empty `sources`
array), frontmatter id (and, for boards, brand) agreement with the data/ folder a
record lives in, and inheritance references (module.soc, board.module/soc)
resolving to a real record.
"""
import json
from pathlib import Path
from urllib.parse import urlsplit

import jsonschema
import yaml

from esp_atlas_core.frontmatter import DATA_PATTERNS, parse_frontmatter_text
from esp_atlas_core.paths import DATA_DIR, REPO_ROOT

SCHEMA_DIR = REPO_ROOT / "schema"

SCHEMA_FILES = {
    "soc": "soc.schema.json",
    "module": "module.schema.json",
    "board": "board.schema.json",
    "brand": "brand.schema.json",
    "firmware": "firmware.schema.json",
    "recipe": "recipe.schema.json",
}


def _load_schema(kind):
    if kind not in SCHEMA_FILES:
        raise ValueError(f"unknown or missing kind {kind!r}, expected one of {sorted(SCHEMA_FILES)}")
    return json.loads((SCHEMA_DIR / SCHEMA_FILES[kind]).read_text(encoding="utf-8"))


# One checked validator per schema text (2026-12-04): jsonschema.validate() re-checks the schema against its metaschema
# and builds a new validator on every call, ~700 times per scripts/validate.py run, which was most of its ~10 s and
# made each Jr test that runs the real guard take 10-20 s. Keyed by the file's text, so an edited schema is always used.
_VALIDATORS: dict = {}


def _validator(kind):
    if kind not in SCHEMA_FILES:
        raise ValueError(f"unknown or missing kind {kind!r}, expected one of {sorted(SCHEMA_FILES)}")
    text = (SCHEMA_DIR / SCHEMA_FILES[kind]).read_text(encoding="utf-8")
    validator = _VALIDATORS.get(text)
    if validator is None:
        schema = json.loads(text)
        cls = jsonschema.validators.validator_for(schema)
        cls.check_schema(schema)
        validator = _VALIDATORS[text] = cls(schema)
    return validator


def _read_fm(path):
    try:
        fm, _body = parse_frontmatter_text(path.read_text(encoding="utf-8"))
    except (ValueError, yaml.YAMLError):
        return None
    return fm if isinstance(fm, dict) and fm.get("id") else None


def known_ids(data_dir=None):
    """Scan data/ for existing soc/module/board/firmware ids, to resolve inheritance
    refs against. Also returns `board_soc`: {board_id: resolved soc id} (via the
    board's own `soc`, or its `module`'s `soc`), used to check a recipe's
    `chip_family` against the board it targets, and `recipe_firmware_refs`: every
    firmware id referenced by at least one recipe, used by check_orphan_firmware()."""
    ids = {"soc": set(), "module": set(), "board": set(), "firmware": set()}
    root = Path(data_dir) if data_dir is not None else DATA_DIR

    module_soc = {}
    for path in root.glob(DATA_PATTERNS["module"]):
        fm = _read_fm(path)
        if fm:
            ids["module"].add(fm["id"])
            module_soc[fm["id"]] = fm.get("soc")

    for path in root.glob(DATA_PATTERNS["soc"]):
        fm = _read_fm(path)
        if fm:
            ids["soc"].add(fm["id"])

    board_soc = {}
    for path in root.glob(DATA_PATTERNS["board"]):
        fm = _read_fm(path)
        if fm:
            ids["board"].add(fm["id"])
            board_soc[fm["id"]] = fm.get("soc") or module_soc.get(fm.get("module"))

    for path in root.glob(DATA_PATTERNS["firmware"]):
        fm = _read_fm(path)
        if fm:
            ids["firmware"].add(fm["id"])

    recipe_firmware_refs = set()
    for path in root.glob(DATA_PATTERNS["recipe"]):
        fm = _read_fm(path)
        if fm and fm.get("firmware"):
            recipe_firmware_refs.add(fm["firmware"])

    ids["board_soc"] = board_soc
    ids["recipe_firmware_refs"] = recipe_firmware_refs
    return ids


def check_orphan_firmware(ids):
    """Dataset-level check (not per-file): every seeded firmware must be referenced
    by at least one recipe. Run after per-file validation via scripts/validate.py;
    an orphan firmware (zero recipes) is a hard CI error, not a warning."""
    firmware_ids = ids.get("firmware", set())
    referenced = ids.get("recipe_firmware_refs", set())
    return [
        f"orphan firmware: no recipe references '{firmware_id}'"
        for firmware_id in sorted(firmware_ids - referenced)
    ]


def _check_inheritance(fm, kind, ids):
    errors = []
    if kind == "module" and "soc" in fm and fm["soc"] not in ids["soc"]:
        errors.append(f"soc '{fm['soc']}' not found in data/socs/")
    if kind == "board":
        if "module" in fm and fm["module"] not in ids["module"]:
            errors.append(f"module '{fm['module']}' not found in data/modules/")
        if "soc" in fm and fm["soc"] not in ids["soc"]:
            errors.append(f"soc '{fm['soc']}' not found in data/socs/")
    if kind == "recipe":
        board_id, firmware_id = fm.get("board"), fm.get("firmware")
        board_ids, firmware_ids = ids.get("board", set()), ids.get("firmware", set())
        if board_id is not None and board_id not in board_ids:
            errors.append(f"board '{board_id}' not found in data/boards/")
        if firmware_id is not None and firmware_id not in firmware_ids:
            errors.append(f"firmware '{firmware_id}' not found in data/firmware/")
        if board_id in board_ids:
            board_soc = ids.get("board_soc", {}).get(board_id)
            chip_family = fm.get("chip_family")
            if board_soc is not None and chip_family is not None and chip_family != board_soc:
                errors.append(
                    f"chip_family '{chip_family}' does not match board '{board_id}' soc '{board_soc}'"
                )
    return errors


def _check_recipe_part_sources(fm):
    """Cite-or-omit, per part, for a multi-part `flash.parts` image (SPEC-flash-catalog §6:
    the binary gets its own field-scoped source; no invented offsets). Part i needs a
    `flash.parts[i].url` source whose url IS that part's url -- the same convention as
    `flash.bin_url`, so check_sources_live.py proves the binary itself is live -- and a
    `flash.parts[i].offset` source (where the offset is stated, e.g. the release's own
    install manifest). Shape is the schema's job; a part that is not a mapping is skipped."""
    flash = fm.get("flash")
    parts = flash.get("parts") if isinstance(flash, dict) else None
    if not isinstance(parts, list):
        return []
    cited = {}
    for source in fm.get("sources") or []:
        if isinstance(source, dict) and isinstance(source.get("field"), str):
            cited.setdefault(source["field"], set()).add(source.get("url"))
    errors = []
    for index, part in enumerate(parts):
        if not isinstance(part, dict):
            continue
        url_field, offset_field = f"flash.parts[{index}].url", f"flash.parts[{index}].offset"
        if part.get("url") not in cited.get(url_field, set()):
            errors.append(f"{url_field} has no source citing that url (add a sources[] entry "
                          f"with field '{url_field}' and url {part.get('url')!r})")
        if not cited.get(offset_field):
            errors.append(f"{offset_field} has no source (add a sources[] entry with field "
                          f"'{offset_field}' pointing at where the offset is stated)")
    return errors


def _check_tested_cited(fm):
    """Cite-or-omit for the hardware lab's `tested` fact (jr/lab, 2026-11-30): `tested.asset_url` and `tested.log_url`
    each need a sources[] row with that field whose url IS that value (check_sources_live.py then proves both live), and
    so does a Launcher app's `tested.installed_with.url` (2026-12-14)."""
    tested = fm.get("tested")
    if not isinstance(tested, dict):
        return []
    cited = {}
    for source in fm.get("sources") or []:
        if isinstance(source, dict) and isinstance(source.get("field"), str):
            cited.setdefault(source["field"], set()).add(source.get("url"))
    errors = []
    for key in ("asset_url", "log_url"):
        field = f"tested.{key}"
        if tested.get(key) not in cited.get(field, set()):
            errors.append(f"{field} has no source citing that url (add a sources[] entry with field '{field}' and "
                          f"url {tested.get(key)!r})")
    # a Launcher app's parking image (amendment 2026-12-14): `tested.installed_with.url`, the same rule
    installed = tested.get("installed_with")
    if isinstance(installed, dict) and installed.get("url") not in cited.get("tested.installed_with.url", set()):
        errors.append("tested.installed_with.url has no source citing that url (add a sources[] entry with field "
                      f"'tested.installed_with.url' and url {installed.get('url')!r})")
    return errors


def _check_platformio_definitions_cited(fm):
    """Cite-or-omit for a board's `platformio_definitions` (Jr redesign plan, 2026-11-22): the list is the only link
    from a build-target fact to the board, so it needs a sources[] entry with field 'platformio_definitions'."""
    if not fm.get("platformio_definitions"):
        return []
    fields = {s.get("field") for s in fm.get("sources") or [] if isinstance(s, dict)}
    if "platformio_definitions" in fields:
        return []
    return ["platformio_definitions has no source (add a sources[] entry with field 'platformio_definitions' "
            "pointing at each definition's manifest at its pinned platform version)"]


LOGO_HOSTS_PATH = SCHEMA_DIR / "logo-hosts.json"


def _check_logo_cited(fm):
    """Cite-or-omit for a firmware's `logo` (site-360 leftovers S2a, 2026-11-29): a `field: logo` source row; a
    repository image pinned to the commit the record names; a website image only from schema/logo-hosts.json."""
    logo = fm.get("logo")
    if not isinstance(logo, dict):
        return []
    errors = []
    if not any(isinstance(s, dict) and s.get("field") == "logo" for s in fm.get("sources") or []):
        errors.append("logo has no source (add a sources[] entry with field 'logo': the file or README at the "
                      "pinned commit, or the website page)")
    url = logo.get("url") or ""
    if logo.get("kind") in ("file", "readme-image") and logo.get("sha") and f"/{logo['sha']}/" not in url:
        errors.append(f"logo url is not at the record's pinned commit {logo['sha']}")
    if logo.get("kind") == "site":
        hosts = set(json.loads(LOGO_HOSTS_PATH.read_text(encoding="utf-8")).get("hosts") or [])
        host = (urlsplit(url).hostname or "").lower()
        if host not in hosts:
            errors.append(f"logo host {host!r} is not in schema/logo-hosts.json (a host joins by reviewed PR)")
    return errors


def validate_frontmatter(fm, kind, ids=None):
    """Validate one record's frontmatter dict against schema/<kind>.schema.json and
    inheritance references. There is no folder here, so id/brand-vs-folder is not checked
    (that's validate_file's job)."""
    if not isinstance(fm, dict):
        return {"ok": False, "errors": [f"frontmatter must be a mapping, got {type(fm).__name__}"]}

    try:
        validator = _validator(kind)
    except ValueError as e:
        return {"ok": False, "errors": [str(e)]}

    errors = []
    # The same error jsonschema.validate() would raise: best_match over every violation.
    error = jsonschema.exceptions.best_match(validator.iter_errors(fm))
    if error is not None:
        errors.append(error.message)

    errors.extend(_check_inheritance(fm, kind, known_ids() if ids is None else ids))
    if kind == "recipe":
        errors.extend(_check_recipe_part_sources(fm))
        errors.extend(_check_tested_cited(fm))
    if kind == "board":
        errors.extend(_check_platformio_definitions_cited(fm))
    if kind == "firmware":
        errors.extend(_check_logo_cited(fm))
    return {"ok": not errors, "errors": errors}


def _parse_and_validate(text, kind, ids):
    try:
        fm, _body = parse_frontmatter_text(text)
    except (ValueError, yaml.YAMLError) as e:
        return None, kind, [str(e)]

    if kind is None:
        kind = fm.get("type") if isinstance(fm, dict) else None
    if kind not in SCHEMA_FILES:
        return fm, kind, [f"unknown or missing 'type' in frontmatter: {kind!r}"]

    result = validate_frontmatter(fm, kind, ids=ids)
    return fm, kind, result["errors"]


def validate_markdown(text, kind=None, ids=None):
    """Validate a full markdown document (frontmatter + body). `kind` is read from
    the frontmatter's `type` field unless given explicitly."""
    _fm, kind, errors = _parse_and_validate(text, kind, ids)
    return {"ok": not errors, "errors": errors, "kind": kind}


def validate_file(path, kind=None, ids=None):
    """Validate a data/**/*.md file: everything validate_markdown() checks, plus the
    folder-vs-frontmatter id (and, for boards, brand) agreement scripts/validate.py
    has always enforced."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    fm, kind, errors = _parse_and_validate(text, kind, ids)
    errors = list(errors)

    if isinstance(fm, dict) and kind in SCHEMA_FILES:
        folder_id = path.parent.name
        if fm.get("id") != folder_id:
            errors.append(f"id '{fm.get('id')}' != folder '{folder_id}'")
        if kind == "board":
            brand_dir = path.parent.parent.name
            if fm.get("brand") != brand_dir:
                errors.append(f"brand '{fm.get('brand')}' != folder '{brand_dir}'")

    return {"ok": not errors, "errors": errors, "kind": kind}
