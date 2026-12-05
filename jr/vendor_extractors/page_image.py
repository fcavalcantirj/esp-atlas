"""The one product image a vendor page states (the board photo resolver, SPEC-vendor-image-grounding.md "Cited-page
photo resolver", 2026-12-04). Pure functions over a page's raw HTML: no network, no LLM.

A store's product page states its product image twice: in its Open Graph tags (`og:image`, `og:image:secure_url`)
and in its schema.org Product (`image`). The photo is the og:image when the page states exactly ONE image there (its
spellings normalized: scheme, query), on the vendor's own domain, naming an image file, and every Product the page
declares leads with that same file. Anything else is omitted: two images, a foreign or lookalike host, a path that
names no image file, a Product leading with another image, two Products with different images (a bundle or an
accessory page), a JSON-LD block that cannot be read (it could hold either). A ProductGroup (lilygo: one board, its
radio variants) leads with its own first image or, naming none, its first variant's."""
from __future__ import annotations

import html
import json
import re
from urllib.parse import quote, unquote, urljoin, urlparse

IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif")
_PATH_SAFE = "/%:@!$&'()*+,;=-._~"            # RFC 3986 path characters; an existing %XX stays as is
_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR = re.compile(r'([A-Za-z_:-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')')
_OG_IMAGE = ("og:image", "og:image:secure_url", "og:image:url")
_LD_JSON = re.compile(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)


def attrs(tag: str) -> dict:
    """The attributes of one HTML tag, lower-cased names, entity-decoded values."""
    return {m.group(1).lower(): html.unescape(m.group(2) if m.group(2) is not None else m.group(3))
            for m in _ATTR.finditer(tag)}


def cited_page(fm: dict, pattern: re.Pattern, fields: tuple = ("*", "images")) -> list[str]:
    """[the one page matching `pattern` the board record cites for the whole record or for its images], or [] when
    it cites none or several distinct ones (which one is this board's would be a guess). A page cited for one other
    field may be an accessory's (a display, a battery): never read."""
    urls = {s.get("url") for s in fm.get("sources") or [] if isinstance(s, dict) and s.get("field") in fields}
    pages = sorted(u for u in urls if isinstance(u, str) and pattern.match(u))
    return pages if len(pages) == 1 else []


def _bare(src: str, page_url: str) -> str:
    """The image a src names, whatever its spelling: host and path, no scheme, query or fragment."""
    p = urlparse(urljoin(page_url, src.strip()))
    return f"{(p.netloc or '').lower()}{p.path}"


def image_url(src: str, page_url: str, own: tuple[str, ...]) -> str | None:
    """`src` as an absolute https URL without its query (a resize or cache key), when its host is one of `own` or a
    subdomain of one and its path names an image file; else None."""
    p = urlparse(urljoin(page_url, src.strip()))
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not any(host == d or host.endswith("." + d) for d in own):
        return None
    if not p.path.lower().endswith(IMAGE_SUFFIXES):
        return None
    return f"https://{p.netloc.lower()}{quote(p.path, safe=_PATH_SAFE)}"   # a literal space (dfrobot) becomes %20


def _file(url: str) -> str:
    return unquote(urlparse(url).path.rsplit("/", 1)[-1]).lower()


def _is(node: dict, kind: str) -> bool:
    t = node.get("@type")
    return t == kind or (isinstance(t, list) and kind in t)


def _page_products(node, out: list) -> None:
    """The products a JSON-LD block declares at its top level (or in its @graph): a Product or a ProductGroup. The
    variants of a group (`hasVariant`: the same board with another radio or option) are not other products."""
    if isinstance(node, list):
        for item in node:
            _page_products(item, out)
    elif isinstance(node, dict):
        if _is(node, "Product") or _is(node, "ProductGroup"):
            out.append(node)
        _page_products(node.get("@graph"), out)


def _first_image(node: dict) -> str | None:
    image = node.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get("url") or image.get("contentUrl")
    return image if isinstance(image, str) and image.strip() else None


def _lead_image(product: dict) -> str | None:
    """The image a product leads with: its own first image; for a group naming none, its first variant's."""
    image = _first_image(product)
    if image is None and _is(product, "ProductGroup"):
        variants = product.get("hasVariant")
        first = variants[0] if isinstance(variants, list) and variants else variants
        image = _first_image(first) if isinstance(first, dict) else None
    return image


def product_first_images(raw: str, page_url: str) -> set[str] | None:
    """The file name each product the page declares (schema.org Product or ProductGroup) leads with, products naming
    no image skipped; None when a JSON-LD block cannot be read."""
    products: list = []
    for block in _LD_JSON.findall(raw or ""):
        try:
            _page_products(json.loads(block.strip(), strict=False), products)
        except ValueError:
            return None
    return {_file(urljoin(page_url, im.strip())) for p in products if (im := _lead_image(p))}


def og_photo(raw: str, page_url: str, own: tuple[str, ...]) -> str | None:
    """The page's one stated product image (see the module docstring), or None."""
    raw = raw or ""
    stated = {}
    for tag in _META.findall(raw):
        a = attrs(tag)
        if a.get("property", "").lower() in _OG_IMAGE and a.get("content", "").strip():
            stated[_bare(a["content"], page_url)] = a["content"]
    if len(stated) != 1:
        return None
    photo = image_url(next(iter(stated.values())), page_url, own)
    if photo is None:
        return None
    firsts = product_first_images(raw, page_url)
    if firsts is None or (firsts and firsts != {_file(photo)}):
        return None
    return photo
