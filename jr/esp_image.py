"""EspAtlas Jr — the offline ESP image validator (jr/esp_image.py).

device_evidence's release_bin probe used to call a release .bin an ESP image on its first 16 bytes
(magic 0xE9 + a chip id). Owner spec 2026-11-04: those bytes prove nothing. validate() takes the
whole asset and answers

  esp_target    a single ESP-IDF app/bootloader image for a chip the pinned parser knows, whose
                every declared segment was walked and whose checksum (and appended SHA-256, when
                the header says one is there) was RECOMPUTED here and matched the stored bytes.
  needs_review  anything else, with the reasons: no 0xE9 header at offset 0 (a merged flash image
                with the bootloader at 0x1000, a .uf2, an ELF, text), an unknown chip id, a
                bootloader + partition table + app merge, truncation, a checksum or digest
                mismatch, unexplained bytes after the image, or ANY parser exception.

esp_target is chip target plus integrity only: never authorship, never board compatibility. A
successful parse — or esptool's own verify() — never counts on its own; the parser is used to read
the structure, and this module re-derives every integrity fact from the raw bytes.

The parser is esptool's image module (`esptool.bin_image.LoadFirmwareImage`), pinned exactly in
jr/requirements-image.txt; a different installed version is a review, not a guess. Nothing here
opens a port or flashes: `import esptool` loads its serial/flashing modules as a side effect of the
package __init__, but only bin_image is ever called. Pure: bytes in, verdict out, no I/O.
"""
from __future__ import annotations

import hashlib
import struct

ESP_TARGET = "esp_target"
MERGED_TARGET = "merged_target"
NEEDS_REVIEW = "needs_review"
PINNED_ESPTOOL = "5.6.0"        # keep in step with jr/requirements-image.txt

# ESP-IDF components/bootloader_support/include/esp_app_format.h: esp_image_header_t is 24 bytes —
# magic, segment_count, spi_mode, spi_speed/size, entry_addr, wp_pin, 3 drive bytes, chip_id (u16 LE
# at 12), min_chip_rev, min/max_chip_rev_full, 4 reserved, hash_appended (byte 23). Each segment is
# an 8-byte esp_image_segment_header_t (load_addr, data_len) then its data. After the last segment,
# padding to the 16-byte boundary whose last byte is the checksum: 0xEF XOR every segment data byte.
# With hash_appended=1, a SHA-256 of everything before it follows.
IMAGE_MAGIC = 0xE9
HEADER_LEN = 24
SEGMENT_HEADER_LEN = 8
CHECKSUM_SEED = 0xEF
DIGEST_LEN = 32
FLASH_FILL = 0xFF               # erased flash: what `esptool merge-bin` and pad_to_size write
# Where a merged flash image keeps what a bare app image never has: the ESP32/S2 bootloader at
# 0x1000 (its offset 0 is then 0xFF), and ESP-IDF's default partition table (magic 0xAA50) at 0x8000.
MERGED_BOOTLOADER_OFFSET = 0x1000
PARTITION_TABLE_OFFSET = 0x8000
PARTITION_MAGIC = b"\xaa\x50"

# The esptool.bin_image classes LoadFirmwareImage dispatches to (all but ESP8266, whose images carry
# no chip id); each one's ROM_LOADER names the chip and its IMAGE_CHIP_ID.
_IMAGE_CLASSES = ("ESP32FirmwareImage", "ESP32S2FirmwareImage", "ESP32S3FirmwareImage", "ESP32C2FirmwareImage",
                  "ESP32C3FirmwareImage", "ESP32C5FirmwareImage", "ESP32C6FirmwareImage", "ESP32C61FirmwareImage",
                  "ESP32E22FirmwareImage", "ESP32H2FirmwareImage", "ESP32H21FirmwareImage", "ESP32H4FirmwareImage",
                  "ESP32P4FirmwareImage", "ESP32S31FirmwareImage")


class _Review(Exception):
    """A structural reason the bytes are not a single, intact ESP image."""


def validate(data: bytes) -> dict:
    """{"status": ESP_TARGET | NEEDS_REVIEW, "chip": "esp32s3" | None, "reasons": [str]} for the
    bytes of one release asset. chip is set only for ESP_TARGET."""
    if not isinstance(data, (bytes, bytearray)):
        return _review(f"not bytes ({type(data).__name__})")
    data = bytes(data)
    try:
        return _validate(data)
    except _Review as r:
        return _review(str(r))
    except Exception as e:  # noqa: BLE001 — owner rule: any parser exception is a review, never a pass
        return _review(f"parser error: {type(e).__name__}: {e}"[:300])


def _review(*reasons: str) -> dict:
    return {"status": NEEDS_REVIEW, "chip": None, "reasons": list(reasons)}


def _validate(data: bytes) -> dict:
    bin_image = _pinned_parser()
    if len(data) < HEADER_LEN or data[0] != IMAGE_MAGIC:
        raise _Review(_no_header(data))
    chip_id = int.from_bytes(data[12:14], "little")
    chip = chip_names(bin_image).get(chip_id)
    if chip is None:
        raise _Review(f"unknown chip id {chip_id:#06x} at offset 12")
    segments, end = _walk(data)
    checksum_at = end + (15 - end % 16)
    image_end = checksum_at + 1 + (DIGEST_LEN if _hash_appended(data) else 0)
    if image_end > len(data):
        raise _Review(f"truncated: the image needs {image_end} bytes, the asset has {len(data)}")
    _agrees_with_parser(bin_image.LoadFirmwareImage(chip, data), segments, chip_id)
    problems = _integrity(data, segments, checksum_at, image_end) + _trailing(data, image_end)
    if problems:
        return _review(*problems)
    digest = "SHA-256 verified" if _hash_appended(data) else "no SHA-256 appended"
    return {"status": ESP_TARGET, "chip": chip,
            "reasons": [f"{chip} image: {len(segments)} segments walked, checksum {data[checksum_at]:#04x} verified, {digest}"]}


# --- merged flash images (jr/lab, 2026-11-30) -------------------------------------------------------------------
# What the hardware lab writes at 0x0: the 2nd-stage bootloader at the chip's offset (0x1000 on ESP32/ESP32-S2, 0x0 on
# every later chip: ESP-IDF's CONFIG_BOOTLOADER_OFFSET_IN_FLASH), the partition table at 0x8000 (esp_partition_info_t,
# 32 bytes each, magic 0xAA50; an optional MD5 entry 0xEBEB + 14 x 0xFF + MD5 of the entries before it), and the app at
# its partition's offset. 0xFF (erased flash) everywhere else, and after the app.
PARTITION_ENTRY_LEN = 32
PARTITION_TABLE_MAX = 0xC00
PARTITION_MD5_MAGIC = b"\xeb\xeb"
PARTITION_TYPE_APP = 0x00
BOOTLOADER_AT_0x1000 = ("esp32", "esp32s2")


def validate_merged(data, *, chip: str, flash_bytes: int) -> dict:
    """{"status": MERGED_TARGET | NEEDS_REVIEW, "chip", "app_offset", "table_end", "reasons"} for a merged flash image
    meant for a board with `chip` ("esp32s3") and `flash_bytes` of flash. MERGED_TARGET only when the bootloader and
    the first app partition's image are each an intact ESP image for `chip` (validate(), checksums and SHA-256
    recomputed), the table parses (and its MD5 entry, when present, matches), the table fits the flash, and nothing
    but erased flash follows the app. Pure: bytes in, verdict out."""
    def review(*reasons):
        return {"status": NEEDS_REVIEW, "chip": None, "app_offset": None, "table_end": None, "reasons": list(reasons)}
    if not isinstance(data, (bytes, bytearray)) or not data:
        return review("not a merged image: empty or not bytes")
    data = bytes(data)
    try:
        known = set(chip_names(_pinned_parser()).values())
    except _Review as r:
        return review(str(r))
    if chip not in known:
        return review(f"unknown board chip {chip!r}")
    boot_at = MERGED_BOOTLOADER_OFFSET if chip in BOOTLOADER_AT_0x1000 else 0
    boot = _image_at(data, boot_at)
    if boot is None:
        other_at = 0 if boot_at else MERGED_BOOTLOADER_OFFSET
        other = _image_at(data, other_at)
        if other is not None and other.get("chip"):
            return review(f"the image's bootloader is for {other['chip']} (at {other_at:#x}); the board is {chip}")
        return review(f"no bootloader image at {boot_at:#x}: not a merged image for {chip}")
    if boot["status"] != ESP_TARGET or boot["chip"] != chip:
        return review(f"bootloader at {boot_at:#x}: {boot['chip'] or 'not an intact image'} for a {chip} board "
                      f"({'; '.join(boot['reasons'])[:200]})")
    table = data[PARTITION_TABLE_OFFSET:PARTITION_TABLE_OFFSET + PARTITION_TABLE_MAX]
    if table[:2] != PARTITION_MAGIC:
        return review(f"no partition table at {PARTITION_TABLE_OFFSET:#x} (magic {table[:2].hex() or 'missing'})")
    entries, apps, i = [], [], 0
    while i + PARTITION_ENTRY_LEN <= len(table) and table[i:i + 2] == PARTITION_MAGIC:
        e = table[i:i + PARTITION_ENTRY_LEN]
        entries.append(e)
        off, size = int.from_bytes(e[4:8], "little"), int.from_bytes(e[8:12], "little")
        if e[2] == PARTITION_TYPE_APP:
            apps.append((off, size, e[12:28].rstrip(b"\x00").decode("ascii", "replace")))
        i += PARTITION_ENTRY_LEN
    md5 = table[i:i + PARTITION_ENTRY_LEN]
    if md5[:2] == PARTITION_MD5_MAGIC and hashlib.md5(b"".join(entries)).digest() != md5[16:32]:
        return review("partition table MD5 entry does not match its entries")
    table_end = max(int.from_bytes(e[4:8], "little") + int.from_bytes(e[8:12], "little") for e in entries)
    if table_end > flash_bytes:
        return review(f"the partition table ends at {table_end:#x}, past the board's {flash_bytes:#x} bytes of flash")
    if not apps:
        return review("the partition table has no app partition")
    # Every byte past the table is accounted for by a declared partition, or is erased flash. An app partition that
    # holds bytes starts with an intact image for the chip, erased flash after it; a data partition (nvs, otadata,
    # spiffs, ...) may hold anything. A release can ship several apps (Tasmota's factory image: `safeboot` + `app0`).
    spans = sorted((int.from_bytes(e[4:8], "little"), int.from_bytes(e[8:12], "little"), e[2],
                    e[12:28].rstrip(b"\x00").decode("ascii", "replace")) for e in entries)
    cursor, imaged = PARTITION_TABLE_OFFSET + PARTITION_TABLE_MAX, []
    for off, size, kind, name in spans:
        if data[cursor:off].strip(bytes([FLASH_FILL])):
            return review(f"bytes outside every partition between {cursor:#x} and {off:#x} are not erased flash")
        region = data[off:off + size]
        cursor = max(cursor, off + size)
        if kind != PARTITION_TYPE_APP or not region.strip(bytes([FLASH_FILL])):
            continue
        img = _image_at(data, off)
        if img is None or img["status"] != ESP_TARGET or img["chip"] != chip:
            why = "; ".join(img["reasons"])[:200] if img else f"no image header at {off:#x}"
            return review(f"app {name!r} at {off:#x}: not an intact {chip} image ({why})")
        if region[img["length"]:].strip(bytes([FLASH_FILL])):
            return review(f"app {name!r}: bytes after the app (from {off + img['length']:#x}) are not erased flash")
        imaged.append((off, name, img))
    if data[cursor:].strip(bytes([FLASH_FILL])):
        return review(f"bytes outside every partition from {cursor:#x} are not erased flash")
    if not imaged:
        return review("no app partition holds an image")
    app_off, app_name, app = imaged[0]
    return {"status": MERGED_TARGET, "chip": chip, "app_offset": app_off, "table_end": table_end,
            "reasons": [f"bootloader at {boot_at:#x}: {boot['reasons'][0]}",
                        f"partition table: {len(entries)} entries{', MD5 verified' if md5[:2] == PARTITION_MD5_MAGIC else ''}, ends {table_end:#x} <= flash {flash_bytes:#x}",
                        f"{len(imaged)} app image(s): " + "; ".join(f"{n!r} at {o:#x} ({i['reasons'][0]})" for o, n, i in imaged)]}


# --- Launcher apps (jr/lab, 2026-12-14): an app image written into the parking image's app slot --------------------
# A release whose only image for the chip is an app (no bootloader, no table) is what Launcher-style app stores install:
# the app alone, in the Launcher's app partition. The lab tests it as `parking[0:slot] + app`, validated whole by
# validate_merged (SPEC-coverage-verification.md, amendment 2026-12-14).
def app_slot(table: bytes) -> dict:
    """{"offset", "size", "name"} of the single app partition in a partition table (the bytes at 0x8000), or
    {"reason"} when there is no table or it does not hold exactly one app partition."""
    table = bytes(table or b"")
    if table[:2] != PARTITION_MAGIC:
        return {"reason": f"no partition table (magic {table[:2].hex() or 'missing'})"}
    apps, i = [], 0
    while i + PARTITION_ENTRY_LEN <= min(len(table), PARTITION_TABLE_MAX) and table[i:i + 2] == PARTITION_MAGIC:
        e = table[i:i + PARTITION_ENTRY_LEN]
        if e[2] == PARTITION_TYPE_APP:
            apps.append({"offset": int.from_bytes(e[4:8], "little"), "size": int.from_bytes(e[8:12], "little"),
                         "name": e[12:28].rstrip(b"\x00").decode("ascii", "replace")})
        i += PARTITION_ENTRY_LEN
    if len(apps) != 1:
        return {"reason": f"{len(apps)} app partitions in the parking table, the lab composes into exactly one"}
    return apps[0]


def compose(parking, app, *, chip: str, flash_bytes: int) -> dict:
    """{"status": MERGED_TARGET | NEEDS_REVIEW, "data", "slot", "size", "sha256", "reasons"}: `parking[0:slot] + app`,
    MERGED_TARGET only when the app fits the parking image's single app partition and the whole passes
    validate_merged with its first app at that slot. Pure: bytes in, verdict out."""
    def review(*reasons):
        return {"status": NEEDS_REVIEW, "data": None, "slot": None, "size": None, "sha256": None, "reasons": list(reasons)}
    parking, app = bytes(parking or b""), bytes(app or b"")
    slot = app_slot(parking[PARTITION_TABLE_OFFSET:PARTITION_TABLE_OFFSET + PARTITION_TABLE_MAX])
    if "reason" in slot:
        return review("parking image: " + slot["reason"])
    off, size = slot["offset"], slot["size"]
    if len(app) > size:
        return review(f"the app is {len(app)} bytes and does not fit the parking slot {slot['name']!r} "
                      f"({size} bytes at {off:#x})")
    if len(parking) < off:
        return review(f"the parking image ends at {len(parking):#x}, before its slot at {off:#x}")
    data = parking[:off] + app
    v = validate_merged(data, chip=chip, flash_bytes=flash_bytes)
    if v["status"] != MERGED_TARGET:
        return review(*v["reasons"])
    if v["app_offset"] != off:
        return review(f"the composed image's first app is at {v['app_offset']:#x}, not the slot {off:#x}")
    return {"status": MERGED_TARGET, "data": data, "slot": off, "size": size, "sha256": hashlib.sha256(data).hexdigest(),
            "reasons": [f"app at the parking slot {slot['name']!r} ({off:#x}, {len(app)} of {size} bytes)", *v["reasons"]]}


def _image_at(data: bytes, offset: int) -> dict | None:
    """validate() of the one ESP image starting at `offset` (its own length, walked from its header), with
    "length"; None when there is no image header there."""
    if offset >= len(data) or data[offset] != IMAGE_MAGIC:
        return None
    rest = data[offset:]
    try:
        _segments, end = _walk(rest)
    except _Review as r:
        return {"status": NEEDS_REVIEW, "chip": None, "reasons": [str(r)], "length": len(rest)}
    except Exception as e:  # noqa: BLE001 — any structural surprise is a review
        return {"status": NEEDS_REVIEW, "chip": None, "reasons": [f"{type(e).__name__}: {e}"[:200]], "length": len(rest)}
    length = end + (15 - end % 16) + 1 + (DIGEST_LEN if len(rest) > 23 and _hash_appended(rest) else 0)
    return {**validate(rest[:length]), "length": length}


def _pinned_parser():
    import esptool
    if esptool.__version__ != PINNED_ESPTOOL:
        raise _Review(f"esptool {esptool.__version__} installed, the validator is pinned to {PINNED_ESPTOOL}")
    from esptool import bin_image
    return bin_image


def chip_names(bin_image) -> dict[int, str]:
    """{chip id: LoadFirmwareImage's chip name ("esp32s3")} for every chip the pinned parser knows."""
    out = {}
    for name in _IMAGE_CLASSES:
        rom = getattr(bin_image, name).ROM_LOADER
        out[rom.IMAGE_CHIP_ID] = rom.CHIP_NAME.lower().replace("-", "")
    return out


def _no_header(data: bytes) -> str:
    if not data:
        return "empty asset"
    if len(data) > MERGED_BOOTLOADER_OFFSET and data[MERGED_BOOTLOADER_OFFSET] == IMAGE_MAGIC \
            and not data[:MERGED_BOOTLOADER_OFFSET].strip(bytes([FLASH_FILL])):
        return ("ESP image header not at offset 0 but at 0x1000 behind erased flash: "
                "a merged flash image (bootloader at 0x1000), not an app image")
    if len(data) < HEADER_LEN and data[0] == IMAGE_MAGIC:
        return f"truncated: {len(data)} bytes, an ESP image header alone is {HEADER_LEN}"
    return f"no ESP image header at offset 0 (byte 0 is {data[0]:#04x}, an ESP image starts {IMAGE_MAGIC:#04x})"


def _hash_appended(data: bytes) -> bool:
    return data[23] == 1


def _walk(data: bytes) -> tuple[list[tuple[int, int, int]], int]:
    """([(file offset, load addr, length)] for every segment the header declares, end offset),
    read straight from the bytes. A zero-length or load-address-0 (padding) segment is legal."""
    declared, off, segments = data[1], HEADER_LEN, []
    if declared == 0:
        raise _Review("the header declares no segments")
    for i in range(declared):
        if off + SEGMENT_HEADER_LEN > len(data):
            raise _Review(f"truncated: segment {i + 1} of {declared} has no header (offset {off:#x})")
        addr, size = struct.unpack_from("<II", data, off)
        if off + SEGMENT_HEADER_LEN + size > len(data):
            raise _Review(f"truncated: segment {i + 1} of {declared} declares {size} bytes at {off:#x}, "
                          f"{len(data) - off - SEGMENT_HEADER_LEN} remain")
        if size % 4:
            # esptool's writer refuses it and ESP-IDF checksums whole words; the parser would
            # silently zero-pad its own copy, so the walk is where this must be caught.
            raise _Review(f"segment {i + 1} of {declared} length {size} is not a multiple of 4")
        segments.append((off, addr, size))
        off += SEGMENT_HEADER_LEN + size
    return segments, off


def _agrees_with_parser(image, segments, chip_id: int) -> None:
    """The parser read the same structure this module walked — else neither reading is trusted."""
    parsed = [(s.file_offs, s.addr, len(s.data)) for s in image.segments]
    if parsed != segments or image.chip_id != chip_id:
        raise _Review("the parser and the raw segment walk disagree on the image structure")


def _integrity(data: bytes, segments, checksum_at: int, image_end: int) -> list[str]:
    problems = []
    checksum = CHECKSUM_SEED
    for off, _addr, size in segments:
        for b in data[off + SEGMENT_HEADER_LEN:off + SEGMENT_HEADER_LEN + size]:
            checksum ^= b
    if checksum != data[checksum_at]:
        problems.append(f"checksum mismatch: stored {data[checksum_at]:#04x}, computed {checksum:#04x} "
                        f"over {len(segments)} segments")
    if _hash_appended(data):
        stored = data[checksum_at + 1:image_end]
        computed = hashlib.sha256(data[:checksum_at + 1]).digest()
        if stored != computed:
            problems.append(f"SHA-256 mismatch: stored {stored.hex()}, computed {computed.hex()}")
    return problems


def _trailing(data: bytes, image_end: int) -> list[str]:
    """Erased-flash fill after the image is padding; anything else is not this image."""
    rest = data[image_end:]
    if not rest.strip(bytes([FLASH_FILL])):
        return []
    if data[PARTITION_TABLE_OFFSET:PARTITION_TABLE_OFFSET + 2] == PARTITION_MAGIC:
        return [f"merged flash image: a {data[1]}-segment image at 0x0, then a partition table at 0x8000 "
                f"(bootloader + partition table + app), not an app image"]
    return [f"{len(rest)} bytes after the image end ({image_end:#x}) that are not erased-flash fill "
            "(merged, signed or concatenated image?)"]
