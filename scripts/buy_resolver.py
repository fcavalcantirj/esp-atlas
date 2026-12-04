#!/usr/bin/env python3
"""Where-to-buy resolver (scripts/buy_resolver.py, SPEC-monetization.md §2).

For each board, find the maker's own store page for EXACTLY the product the record describes, starting only from the
pages the record already cites. Deterministic and stdlib-only: no LLM, no marketplace search, no hand-typed URL.

Allowed host: the URL's registrable domain equals the brand record's `url` registrable domain, over https.
Product page: the page carries schema.org Product / ProductGroup JSON-LD.
Proofs, first that yields exactly one product page wins (more than one is `ambiguous`):
  cited-product-page  a cited URL is itself a product page;
  doc-table-column    a cited page's table header equals the record name (letters+digits only) and that column links
                      exactly one product page;
  doc-sku             a cited page's title block states exactly one `SKU:<code>`; a store it links answers Shopify's
                      predictive search, and exactly one product has a variant whose sku is exactly <code>.
A product the maker titles `[EOL]` is refused (`eol`). Any cited vendor page that does not answer refuses the board
(`fetch-failed`): an unread page could hold a second product, so nothing is guessed.

    python3 scripts/buy_resolver.py --boards m5stick-s3,xiao-esp32s3 --write data/buy.json
    python3 scripts/buy_resolver.py --all --write data/buy.json      # every board record, ~1 request/s
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "apps" / "core" / "src"))

from esp_atlas_core.buy import registrable_domain  # noqa: E402  (one definition, shared with the validator)

USER_AGENT = "esp-atlas-buy-resolver/1 (+https://esp-atlas.com/how-we-work)"
MAX_BYTES = 4 * 1024 * 1024
BINARY_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".zip", ".bin", ".json", ".txt", ".c", ".h",
              ".step", ".stp", ".dxf", ".kicad_pcb")
EOL = re.compile(r"\[\s*eol\s*\]", re.I)
SKU = re.compile(r"SKU:\s*([A-Za-z0-9][A-Za-z0-9-]{0,39})")
_ABOUT = ("Where to buy each board (SPEC-monetization.md §2). Written only by scripts/buy_resolver.py from the pages each "
          "record cites; never edit by hand. Not a fact: no index, search, ranking or record reads this file.")


# --- fetching -----------------------------------------------------------------------------------------------------

@dataclass
class Page:
    url: str
    final_url: str
    status: int
    content_type: str
    text: str

    @property
    def ok(self) -> bool:
        return self.status == 200


class UrlFetcher:
    """Plain urllib GET, one request per `delay` seconds, every answer cached for the run."""

    def __init__(self, delay: float = 1.0, timeout: float = 30.0):
        self.delay, self.timeout, self._last, self._cache = delay, timeout, 0.0, {}

    def fetch(self, url: str) -> Page:
        if url in self._cache:
            return self._cache[url]
        wait = self.delay - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = r.read(MAX_BYTES + 1)
                charset = r.headers.get_content_charset() or "utf-8"
                page = Page(url, r.geturl(), r.status if len(body) <= MAX_BYTES else 413,
                            r.headers.get_content_type(), body[:MAX_BYTES].decode(charset, errors="replace"))
        except urllib.error.HTTPError as e:
            page = Page(url, url, e.code, "", "")
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            page = Page(url, url, 0, "", "")
        self._last = time.monotonic()
        self._cache[url] = page
        return page


# --- hosts --------------------------------------------------------------------------------------------------------

def allowed(url: str, brand_url: str) -> bool:
    """https, and the same registrable domain as the brand record's url."""
    try:
        u, b = urlsplit(url), urlsplit(brand_url)
    except ValueError:
        return False
    if u.scheme != "https" or not u.hostname or not b.hostname:
        return False
    return registrable_domain(u.hostname) == registrable_domain(b.hostname)


def _binary(url: str) -> bool:
    return urlsplit(url).path.lower().endswith(BINARY_EXT)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


# --- page reading -------------------------------------------------------------------------------------------------

def _jsonld_types(html: str) -> set[str]:
    types: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            t = node.get("@type")
            for v in (t if isinstance(t, list) else [t]):
                if isinstance(v, str):
                    types.add(v)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html, re.S | re.I):
        try:
            walk(json.loads(block))
        except ValueError:
            types.update(re.findall(r'"@type"\s*:\s*"([A-Za-z]+)"', block))
    return types


def is_product_page(html: str) -> bool:
    return bool(_jsonld_types(html) & {"Product", "ProductGroup"})


def _attr(tag: str, name: str) -> str | None:
    m = re.search(rf'\b{name}\s*=\s*("([^"]*)"|\'([^\']*)\'|([^\s>]+))', tag, re.I)
    return None if not m else next(g for g in m.groups()[1:] if g is not None)


def page_identity(page: Page, brand_url: str) -> str:
    """The product page's own canonical URL when it names one on an allowed host, else the URL we landed on."""
    for tag in re.findall(r"<link\b[^>]*>", page.text, re.I):
        if (_attr(tag, "rel") or "").lower() == "canonical":
            href = urljoin(page.final_url, _attr(tag, "href") or "")
            if allowed(href, brand_url):
                return href.split("#")[0]
    return page.final_url.split("#")[0]


def product_title(html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


class _Tables(HTMLParser):
    """Tables as rows of cells {text, links}; <tr>/<td>/<th> close implicitly, as HTML allows."""

    def __init__(self, base: str):
        super().__init__(convert_charrefs=True)
        self.base, self.tables, self._stack = base, [], []

    def _cur(self):
        return self._stack[-1] if self._stack else None

    def _close_cell(self):
        t = self._cur()
        if t and t["cell"] is not None and t["row"] is not None:
            t["row"].append(t["cell"])
        if t:
            t["cell"] = None

    def _close_row(self):
        self._close_cell()
        t = self._cur()
        if t and t["row"] is not None:
            t["rows"].append(t["row"])
        if t:
            t["row"] = None

    def handle_starttag(self, tag, attrs):
        t = self._cur()
        if tag == "table":
            self._stack.append({"rows": [], "row": None, "cell": None})
        elif tag == "tr" and t:
            self._close_row()
            t["row"] = []
        elif tag in ("td", "th") and t:
            self._close_cell()
            if t["row"] is None:
                t["row"] = []
            t["cell"] = {"text": "", "links": []}
        elif tag == "a" and t and t["cell"] is not None:
            href = dict(attrs).get("href")
            if href:
                t["cell"]["links"].append(urljoin(self.base, href))

    def handle_endtag(self, tag):
        t = self._cur()
        if not t:
            return
        if tag in ("td", "th"):
            self._close_cell()
        elif tag == "tr":
            self._close_row()
        elif tag == "table":
            self._close_row()
            self.tables.append(self._stack.pop()["rows"])

    def handle_data(self, data):
        t = self._cur()
        if t and t["cell"] is not None:
            t["cell"]["text"] += data


def column_links(html: str, name: str, base: str = "") -> list[tuple[str, str]]:
    """(header text, link) for every link in a table column whose header equals `name` (letters and digits only)."""
    p = _Tables(base)
    p.feed(html)
    out: list[tuple[str, str]] = []
    want = _norm(name)
    for rows in p.tables:
        if not rows or not want:
            continue
        for ci, head in enumerate(rows[0]):
            if _norm(head["text"]) != want:
                continue
            for row in rows:
                if ci < len(row):
                    for link in row[ci]["links"]:
                        pair = (re.sub(r"\s+", " ", head["text"]).strip(), link.split("#")[0])
                        if pair not in out:
                            out.append(pair)
    return out


def title_block_skus(html: str) -> list[str]:
    """Distinct `SKU:<code>` in the page's title block: from its first <h1> to the next <h2>."""
    h1 = re.search(r"<h1[\s>]", html, re.I)
    if not h1:
        return []
    h2 = re.search(r"<h2[\s>]", html[h1.end():], re.I)
    block = html[h1.start(): h1.end() + h2.start() if h2 else len(html)]
    text = re.sub(r"<[^>]+>", " ", block)
    out: list[str] = []
    for code in SKU.findall(text):
        if code not in out:
            out.append(code)
    return out


def anchor_hosts(html: str, base: str) -> list[str]:
    out: list[str] = []
    for tag in re.findall(r"<a\b[^>]*>", html, re.I):
        href = _attr(tag, "href")
        if not href:
            continue
        host = urlsplit(urljoin(base, href)).hostname
        if host and host not in out:
            out.append(host)
    return out


# --- resolving ----------------------------------------------------------------------------------------------------

@dataclass
class Result:
    board: str
    entry: dict | None = None
    refusal: dict | None = None


def _cited(record: dict) -> list[str]:
    urls: list[str] = []
    for u in [s.get("url") for s in record.get("sources") or []] + [record.get("getting_started")]:
        if isinstance(u, str) and u not in urls:
            urls.append(u)
    return urls


def _refuse(board: str, reason: str, detail: str, today: str) -> Result:
    return Result(board, refusal={"reason": reason, "detail": detail[:300], "checked": today})


def _accept(board, brand, url, proof, evidence, today) -> Result:
    return Result(board, entry={"vendor": brand["name"], "url": url, "kind": "maker-store", "proof": proof,
                                "evidence": evidence, "verified": today})


def _product_candidates(urls: list[str], brand_url: str, fetcher) -> tuple[dict, str | None]:
    """{identity: (url, title)} of the product pages among `urls`; or a fetch failure."""
    found: dict = {}
    for url in urls:
        page = fetcher.fetch(url)
        if not page.ok:
            return found, f"{url} answered {page.status}"
        if is_product_page(page.text):
            found.setdefault(page_identity(page, brand_url), (url, product_title(page.text)))
    return found, None


def _one(board, brand, found: dict, proof: str, evidence_of, today) -> Result | None:
    if not found:
        return None
    if len(found) > 1:
        return _refuse(board, "ambiguous", f"{proof}: {', '.join(sorted(found))}", today)
    identity, (url, title) = next(iter(found.items()))
    if EOL.search(title or ""):
        return _refuse(board, "eol", f"{proof}: {identity} is titled {title!r}", today)
    return _accept(board, brand, identity, proof, evidence_of(url), today)


def resolve_board(record: dict, brand: dict, fetcher, today: str) -> Result:
    board, name, brand_url = record["id"], record.get("name") or "", brand["url"]
    cited = [u for u in _cited(record) if allowed(u, brand_url) and not _binary(u)]
    pages: dict[str, Page] = {}
    for url in cited:
        page = fetcher.fetch(url)
        if not page.ok:
            return _refuse(board, "fetch-failed", f"{url} answered {page.status}", today)
        pages[url] = page

    # 1. a cited page is itself the product page
    found: dict = {}
    for url, page in pages.items():
        if is_product_page(page.text):
            found.setdefault(page_identity(page, brand_url), (url, product_title(page.text)))
    hit = _one(board, brand, found, "cited-product-page", lambda u: {"cited_url": u}, today)
    if hit:
        return hit
    docs = {u: p for u, p in pages.items() if not is_product_page(p.text)}

    # 2. a cited page's table names the product in a column header and links it
    found, columns = {}, {}
    for url, page in docs.items():
        links = [(h, link) for h, link in column_links(page.text, name, base=page.final_url)
                 if allowed(link, brand_url) and not _binary(link)]
        got, err = _product_candidates([link for _h, link in links], brand_url, fetcher)
        if err:
            return _refuse(board, "fetch-failed", err, today)
        for identity, (link, title) in got.items():
            found.setdefault(identity, (link, title))
            columns[link] = (url, next(h for h, x in links if x == link))
    hit = _one(board, brand, found, "doc-table-column",
               lambda link: {"cited_url": columns[link][0], "column": columns[link][1]}, today)
    if hit:
        return hit

    # 3. a cited page's title block states the SKU; the maker's Shopify store has exactly that SKU
    skus = {(url, code) for url, page in docs.items() for code in title_block_skus(page.text)}
    if len({code for _u, code in skus}) == 1:
        cited_url, code = sorted(skus)[0]
        page = docs[cited_url]
        own = urlsplit(page.final_url).hostname
        matches: dict = {}
        for host in anchor_hosts(page.text, page.final_url):
            if host == own or not allowed(f"https://{host}/", brand_url):
                continue
            sugg = fetcher.fetch(f"https://{host}/search/suggest.json?q={quote(code)}"
                                 "&resources%5Btype%5D=product&resources%5Blimit%5D=10")
            try:
                products = json.loads(sugg.text)["resources"]["results"]["products"] if sugg.ok else []
            except (ValueError, KeyError, TypeError):
                products = []
            for prod in products:
                handle = prod.get("handle") if isinstance(prod, dict) else None
                if not isinstance(handle, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", handle):
                    continue
                js = fetcher.fetch(f"https://{host}/products/{handle}.js")
                try:
                    data = json.loads(js.text) if js.ok else {}
                except ValueError:
                    data = {}
                if any(isinstance(v, dict) and v.get("sku") == code for v in data.get("variants") or []):
                    matches.setdefault(f"https://{host}/products/{handle}", data.get("title") or "")
        if len(matches) > 1:
            return _refuse(board, "ambiguous", f"doc-sku {code}: {', '.join(sorted(matches))}", today)
        if matches:
            url, title = next(iter(matches.items()))
            if EOL.search(title):
                return _refuse(board, "eol", f"doc-sku {code}: {url} is titled {title!r}", today)
            got, err = _product_candidates([url], brand_url, fetcher)
            if err:
                return _refuse(board, "fetch-failed", err, today)
            hit = _one(board, brand, got, "doc-sku", lambda _u: {"cited_url": cited_url, "sku": code}, today)
            if hit:
                return hit
    return _refuse(board, "no-proof", f"{len(cited)} cited vendor page(s), no proof matched", today)


# --- the file -----------------------------------------------------------------------------------------------------

def write_results(path: Path, results: dict[str, Result], replace_all: bool) -> dict:
    path = Path(path)
    doc = {"version": 1, "boards": {}, "refusals": {}}
    if not replace_all and path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        doc["boards"], doc["refusals"] = dict(old.get("boards") or {}), dict(old.get("refusals") or {})
    for board, res in results.items():
        doc["boards"].pop(board, None)
        doc["refusals"].pop(board, None)
        if res.entry:
            doc["boards"][board] = [res.entry]
        elif res.refusal:
            doc["refusals"][board] = res.refusal
    out = {"_about": _ABOUT, "version": 1,
           "boards": dict(sorted(doc["boards"].items())), "refusals": dict(sorted(doc["refusals"].items()))}
    path.write_text(json.dumps(out, indent=2, sort_keys=False, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def load_catalog(data_dir: Path | None = None) -> tuple[dict, dict]:
    from esp_atlas_core.frontmatter import iter_data_files, parse_frontmatter
    boards, brands = {}, {}
    for kind, path in iter_data_files(data_dir):
        if kind not in ("board", "brand"):
            continue
        fm, _ = parse_frontmatter(path)
        if isinstance(fm, dict) and fm.get("id"):
            (boards if kind == "board" else brands)[fm["id"]] = fm
    return boards, brands


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sel = ap.add_mutually_exclusive_group(required=True)
    sel.add_argument("--boards", help="comma-separated board ids")
    sel.add_argument("--all", action="store_true", help="every board record")
    ap.add_argument("--write", type=Path, help="merge the results into this file (data/buy.json); --all replaces it")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1)")
    args = ap.parse_args(argv)
    boards, brands = load_catalog()
    ids = sorted(boards) if args.all else [b.strip() for b in args.boards.split(",") if b.strip()]
    unknown = [b for b in ids if b not in boards]
    if unknown:
        print(f"unknown board id(s): {', '.join(unknown)}", file=sys.stderr)
        return 2
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    fetcher = UrlFetcher(delay=args.delay)
    results = {}
    for bid in ids:
        rec = boards[bid]
        brand = brands.get(rec.get("brand"))
        if not brand or not brand.get("url"):
            results[bid] = _refuse(bid, "no-proof", f"brand {rec.get('brand')!r} has no url", today)
        else:
            results[bid] = resolve_board(rec, brand, fetcher, today)
        r = results[bid]
        print(f"{bid}: " + (f"{r.entry['proof']} {r.entry['url']}" if r.entry else
                            f"refused {r.refusal['reason']} — {r.refusal['detail']}"))
    ok = sum(1 for r in results.values() if r.entry)
    reasons: dict[str, int] = {}
    for r in results.values():
        if r.refusal:
            reasons[r.refusal["reason"]] = reasons.get(r.refusal["reason"], 0) + 1
    print(f"\n{ok}/{len(results)} resolved; refused: {json.dumps(reasons, sort_keys=True)}")
    if args.write:
        write_results(args.write, results, replace_all=args.all)
    return 0


if __name__ == "__main__":
    sys.exit(main())
