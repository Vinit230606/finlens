"""Loading reports into pages and chunks.

Every piece of text keeps the page it came from, so every claim the AI makes
can be traced back to a page and checked.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field

from . import config


@dataclass
class Page:
    number: int          # 1-based
    text: str
    label: str = ""      # e.g. "p. 12" or "p. 12 · Item 7"


@dataclass
class Chunk:
    id: int
    page: int
    text: str


@dataclass
class Document:
    doc_id: str
    title: str
    source: str                      # "pdf" | "sec-10k"
    pages: list[Page]
    meta: dict = field(default_factory=dict)
    _chunks: list[Chunk] | None = field(default=None, repr=False, compare=False)

    def page(self, number: int) -> Page | None:
        if 1 <= number <= len(self.pages):
            return self.pages[number - 1]
        return None

    def page_label(self, number: int) -> str:
        p = self.page(number)
        return p.label if p and p.label else f"p. {number}"

    @property
    def chunks(self) -> list[Chunk]:
        if self._chunks is None:
            self._chunks = chunk_pages(self.pages)
        return self._chunks

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("_chunks", None)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Document":
        return cls(doc_id=d["doc_id"], title=d["title"], source=d["source"],
                   pages=[Page(**p) for p in d["pages"]], meta=d.get("meta", {}))


def _clean(text: str) -> str:
    text = text.replace("\xa0", " ").replace(" ", " ").replace(" ", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def doc_hash(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()[:16]


# --------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------
def load_pdf(data: bytes, title: str) -> Document:
    import pymupdf

    pages: list[Page] = []
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        for i, pg in enumerate(pdf):
            if i >= config.MAX_PAGES:
                break
            pages.append(Page(number=i + 1, text=_clean(pg.get_text("text")), label=f"p. {i + 1}"))
    if not any(p.text for p in pages):
        raise ValueError("No text found in this PDF. Scanned PDFs (images) aren't supported.")
    return Document(doc_id=doc_hash(data), title=title, source="pdf", pages=pages,
                    meta={"page_count": len(pages)})


# --------------------------------------------------------------------------
# HTML (SEC 10-K filings)
# --------------------------------------------------------------------------
ITEM_RE = re.compile(r"^\s*item\s+(\d{1,2}[a-c]?)\s*[.:\-–—]", re.I)


def html_to_text(html: str) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "head"]):
        tag.decompose()
    # Inline-XBRL filings hide machine-readable metadata in display:none blocks.
    for tag in soup.find_all(style=re.compile(r"display\s*:\s*none", re.I)):
        tag.decompose()
    # Flatten tables row by row so numbers stay next to their labels.
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            cells = [c for c in cells if c and c not in {"$", "%", ")"}]
            if cells:
                rows.append(" | ".join(cells))
        table.replace_with(soup.new_string("\n" + "\n".join(rows) + "\n"))
    return _clean(soup.get_text("\n"))


def split_into_pages(text: str, target_chars: int = 3500) -> list[Page]:
    pages: list[Page] = []
    buf: list[str] = []
    size = 0
    item = ""
    page_item = ""
    for line in text.split("\n"):
        m = ITEM_RE.match(line)
        if m:
            item = f"Item {m.group(1).upper()}"
        if not buf:
            page_item = item
        buf.append(line)
        size += len(line) + 1
        if size >= target_chars:
            n = len(pages) + 1
            pages.append(Page(n, "\n".join(buf), f"p. {n}" + (f" · {page_item}" if page_item else "")))
            buf, size = [], 0
    if buf:
        n = len(pages) + 1
        pages.append(Page(n, "\n".join(buf), f"p. {n}" + (f" · {page_item}" if page_item else "")))
    return pages[: config.MAX_PAGES]


def load_html(html: str, title: str, source: str = "sec-10k", meta: dict | None = None) -> Document:
    text = html_to_text(html)
    pages = split_into_pages(text)
    if not pages:
        raise ValueError("No text found in this filing.")
    return Document(doc_id=doc_hash(html.encode("utf-8", "ignore")), title=title, source=source,
                    pages=pages, meta={**(meta or {}), "page_count": len(pages)})


# --------------------------------------------------------------------------
# Chunking for retrieval
# --------------------------------------------------------------------------
def chunk_pages(pages: list[Page], size: int = 1200, overlap: int = 200) -> list[Chunk]:
    chunks: list[Chunk] = []
    for p in pages:
        text = p.text
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(len(text), start + size)
            if end < len(text):  # try to end on a line break
                nl = text.rfind("\n", start + size // 2, end)
                if nl != -1:
                    end = nl
            chunks.append(Chunk(id=len(chunks), page=p.number, text=text[start:end]))
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks
