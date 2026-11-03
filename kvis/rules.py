"""Deterministic signals: brand matching, lookalike entities, citations, competitors, list position.

Nothing in here calls a model. These functions are the ground floor the LLM output is checked against.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

BRAND_RE = re.compile(r"\bkasparro\b", re.I)
OWNED_DOMAIN = "kasparro.com"

# Different real entities whose names resemble "Kasparro". Matching them is NOT a Kasparro mention.
# rules_v1 had no lookalike handling; see eval/report.md failure F1.
LOOKALIKE_TEXT_RE = re.compile(
    r"\b(Kaspr|Kasper(?:\.ai)?|getkasper\.ai|Kaspersky|Kasparov|Kasplo|Gaspar(?:\s+AI)?)\b")
LOOKALIKE_DOMAIN_RE = re.compile(r"(^|\.)(kaspr\.io|getkasper\.ai|meetkasper\.com|joinkasper\.com|"
                                 r"kaspersky\.[a-z.]+|kasparco\.com|kasperi\.com|kasplo\.)", re.I)

# Seed list of AI-visibility / AEO vendors, built from bold list items across the 150 answers.
# Case-sensitive, word-bounded. Ambiguous common words (e.g. "Gauge", "Hall") deliberately excluded.
COMPETITOR_ALIASES: dict[str, list[str]] = {
    "Profound": ["Profound"],
    "Peec AI": ["Peec AI", "Peec.ai", "Peec"],
    "Otterly.AI": ["Otterly.AI", "Otterly AI", "Otterly"],
    "AthenaHQ": ["AthenaHQ", "Athena HQ"],
    "Dageno AI": ["Dageno AI", "Dageno"],
    "Semrush": ["Semrush", "SEMrush"],
    "Ahrefs": ["Ahrefs"],
    "HubSpot AI Search Grader": ["HubSpot AI Search Grader", "AI Search Grader"],
    "SE Ranking": ["SE Ranking"],
    "Writesonic": ["Writesonic"],
    "Conductor": ["Conductor"],
    "Scrunch AI": ["Scrunch AI", "Scrunch"],
    "Siftly": ["Siftly"],
    "BrightEdge": ["BrightEdge"],
    "Goodie AI": ["Goodie AI", "Goodie"],
    "Rankscale": ["Rankscale"],
    "LLMrefs": ["LLMrefs"],
    "ZipTie": ["ZipTie", "Ziptie"],
    "Evertune": ["Evertune"],
    "Bluefish": ["Bluefish"],
    "Knowatoa": ["Knowatoa"],
    "Nightwatch": ["Nightwatch"],
    "Search Atlas": ["Search Atlas"],
    "Surfer": ["Surfer SEO", "SurferSEO", "Surfer"],
    "XFunnel": ["XFunnel", "xFunnel"],
    "Brandlight": ["Brandlight"],
    "Gumshoe": ["Gumshoe"],
    "Trakkr": ["Trakkr"],
    "Moz": ["Moz"],
    "Similarweb": ["Similarweb", "SimilarWeb"],
    "Yext": ["Yext"],
}
_COMP_RES = {canon: re.compile(r"(?<![\w.])(" + "|".join(re.escape(a) for a in aliases) + r")(?![\w])")
             for canon, aliases in COMPETITOR_ALIASES.items()}

TRACKING_PARAMS = re.compile(r"^(utm_[a-z]+|srsltid|ref|gclid|fbclid)$", re.I)

ORDERED_RE = re.compile(r"^\s{0,3}(?:#{1,6}\s*)?(\d{1,2})[.)]\s+(.*\S)")
BULLET_RE = re.compile(r"^\s{0,3}[-*+]\s+(.*\S)")
TABLE_RE = re.compile(r"^\s*\|(.+)\|\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}")


def normalize_url(url: str) -> str:
    """Lowercase host, drop fragment and tracking params. Used only for dedup; the original is kept."""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    query = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                       if not TRACKING_PARAMS.match(k)])
    path = p.path.rstrip("/") or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower().removeprefix("www."), path, query, ""))


def domain_of(url: str, given: str | None = None) -> str:
    host = (given or urlsplit(url).netloc or "").lower()
    return host.split(":")[0]


def is_owned_domain(domain: str) -> bool:
    return domain == OWNED_DOMAIN or domain.endswith("." + OWNED_DOMAIN)


def is_lookalike_domain(domain: str) -> bool:
    return bool(LOOKALIKE_DOMAIN_RE.search(domain)) and not is_owned_domain(domain)


@dataclass
class ListItem:
    index: int
    text: str
    kind: str  # ordered_list | bulleted_list | table_row
    brands: list[str] = field(default_factory=list)


@dataclass
class Signals:
    brand_hits: list[tuple[int, int]]
    lookalike_hits: list[tuple[int, int, str]]
    owned_citations: int
    brand_url_citations: int
    lookalike_citations: int
    citation_count_occ: int
    citation_count_unique: int
    competitors_seen: list[str]          # canonical names in order of first appearance
    position: int | None
    position_basis: str                  # ordered_list | bulleted_list | table_row | prose | not_listed
    list_size: int | None
    windows: list[str]

    def needs_semantic_judgement(self) -> bool:
        return bool(self.brand_hits or self.owned_citations or self.lookalike_hits)

    def as_dict(self) -> dict:
        return {
            "brand_hits": self.brand_hits[:20], "lookalike_hits": self.lookalike_hits[:20],
            "owned_citations": self.owned_citations, "brand_url_citations": self.brand_url_citations,
            "lookalike_citations": self.lookalike_citations,
            "citation_count_occ": self.citation_count_occ, "citation_count_unique": self.citation_count_unique,
            "competitors_seen": self.competitors_seen, "position": self.position,
            "position_basis": self.position_basis, "list_size": self.list_size,
        }


def find_competitors(text: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for canon, rx in _COMP_RES.items():
        m = rx.search(text)
        if m:
            found.append((m.start(), canon))
    return [c for _, c in sorted(found)]


def _brands_in(s: str) -> list[str]:
    """The product an item is *about*: a brand name at the start of the item (after markdown
    emphasis/link syntax). A feature bullet that merely mentions a brand mid-sentence is not a ranked item."""
    head = re.sub(r"^[\s*_\[#>`]+", "", s)[:80]
    if re.match(r"kasparro\b", head, re.I):
        return ["Kasparro"]
    for canon, rx in _COMP_RES.items():
        m = rx.match(head)
        if m:
            return [canon]
    return []


def _list_blocks(md: str) -> list[list[ListItem]]:
    """Group consecutive list items / table rows into blocks. Blank lines and indented
    continuation text do not break an ordered list; a different list kind does."""
    blocks: list[list[ListItem]] = []
    cur: list[ListItem] = []
    cur_kind = None
    table_header_seen = False
    for line in md.splitlines():
        kind, body = None, None
        if TABLE_RE.match(line):
            if TABLE_SEP_RE.match(line.replace("|", " |", 1)) or set(line.strip()) <= set("|-: "):
                table_header_seen = True
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not table_header_seen:          # header row: column names, not ranked items
                kind, body = "table_header", " | ".join(cells)
            else:
                kind, body = "table_row", cells[0]
        elif (m := ORDERED_RE.match(line)):
            kind, body = "ordered_list", m.group(2)
        elif line.startswith(("- ", "* ", "+ ")) and (m := BULLET_RE.match(line)):  # top-level bullets only
            kind, body = "bulleted_list", m.group(1)
        if kind is None:
            if line.strip() == "" or line.startswith((" ", "\t")):
                continue
            if not TABLE_RE.match(line):
                table_header_seen = False
            if cur:
                blocks.append(cur)
            cur, cur_kind = [], None
            continue
        if kind == "table_header":
            if cur:
                blocks.append(cur)
            cur, cur_kind = [], None
            continue
        if cur_kind not in (None, kind):
            blocks.append(cur)
            cur = []
        cur_kind = kind
        cur.append(ListItem(len(cur) + 1, body, kind, _brands_in(body)))
    if cur:
        blocks.append(cur)
    return blocks


def find_position(md: str) -> tuple[int | None, str, int | None]:
    """Kasparro's 1-based position in the first list/table that names >=2 products, else None.
    Only list *items* count; a brand mentioned in prose has no automatic rank."""
    for block in _list_blocks(md):
        product_items = [it for it in block if it.brands]
        if len(product_items) < 2:
            continue
        for rank, it in enumerate(product_items, start=1):
            # an item "is" Kasparro if Kasparro is the first brand named in it
            if it.brands and it.brands[0] == "Kasparro":
                return rank, it.kind, len(product_items)
    if BRAND_RE.search(md):
        return None, "prose", None
    return None, "not_listed", None


def _windows(text: str, hits: list[tuple[int, int]], radius: int = 240, limit: int = 8) -> list[str]:
    out = []
    for s, e in hits[:limit]:
        out.append(text[max(0, s - radius): e + radius].replace("\n", " "))
    return out


def signals(answer_text: str, answer_markdown: str | None, citations: list[dict]) -> Signals:
    brand_hits = [(m.start(), m.end()) for m in BRAND_RE.finditer(answer_text)]
    look = [(m.start(), m.end(), m.group(1)) for m in LOOKALIKE_TEXT_RE.finditer(answer_text)]
    owned = sum(1 for c in citations if c["is_owned"])
    brand_url = sum(1 for c in citations if c["url_mentions_brand"])
    look_c = sum(1 for c in citations if c["is_lookalike"])
    if look_c and not look:
        look = [(-1, -1, "lookalike_citation")]
    pos, basis, size = find_position(answer_markdown or answer_text)
    return Signals(
        brand_hits=brand_hits,
        lookalike_hits=look,
        owned_citations=owned,
        brand_url_citations=brand_url,
        lookalike_citations=look_c,
        citation_count_occ=len(citations),
        citation_count_unique=len({c["url_normalized"] for c in citations}),
        competitors_seen=find_competitors(answer_text),
        position=pos,
        position_basis=basis,
        list_size=size,
        windows=_windows(answer_text, brand_hits or [(a, b) for a, b, _ in look if a >= 0]),
    )


def locate_quote(text: str, quote: str) -> tuple[int, int] | None:
    """Find a model-supplied quote verbatim (whitespace- and markdown-emphasis-insensitive)."""
    q = quote.strip().strip('"').strip()
    if len(q) < 4:
        return None
    i = text.find(q)
    if i >= 0:
        return i, i + len(q)
    # tolerate collapsed whitespace and markdown emphasis anywhere, including inside a token
    # ("search**," in the answer vs "search," in the quote; failure F4 in eval/report.md)
    tokens = [t for t in re.split(r"\s+", q.replace("**", "").replace("__", "")) if t]
    if not tokens:
        return None
    tok_rx = ["[*_]*".join(re.escape(ch) for ch in t) for t in tokens]
    rx = re.compile(r"[\s*_]*".join(tok_rx), re.I)
    m = rx.search(text)
    return (m.start(), m.end()) if m else None
