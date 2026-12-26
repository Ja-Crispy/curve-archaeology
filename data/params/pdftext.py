"""Shared helpers for parsing constants out of primary-source PDFs.

Operating rule 1 (CLAUDE.md): every constant is parsed *by script* from a
fetched primary document whose SHA-256 is pinned in `SOURCES.json`; nothing
is retyped. These helpers turn pypdf text into labelled big integers while
refusing the usual traps (page numbers glued to a hex block, footnote marks,
`\\` line continuations in decimal numbers, glyph-encoded fonts).

Downloaded PDFs are untrusted data: run the parsers with `python3 -I` and
keep the download directory separate from this code (agent brief rule 7).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

PAGE_RE = re.compile(r"^=== PAGE (\d+) ===$")
HEXWORD_RE = re.compile(r"^[0-9A-Fa-f]+$")
DECWORD_RE = re.compile(r"^[0-9]+$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_text(pdf_path: Path) -> tuple[str, dict]:
    """pypdf text of every page, with `=== PAGE n ===` markers; plus metadata."""
    import pypdf  # imported lazily so the pure parsers need no pypdf

    reader = pypdf.PdfReader(str(pdf_path))
    out = []
    for i, page in enumerate(reader.pages):
        out.append(f"=== PAGE {i + 1} ===")
        try:
            out.append(page.extract_text() or "")
        except Exception as e:  # pragma: no cover - pypdf quirks
            out.append(f"[extract error: {e}]")
    meta = {k: str(v) for k, v in (reader.metadata or {}).items()}
    return "\n".join(out) + "\n", {"pages": len(reader.pages), "metadata": meta}


@dataclass
class Line:
    page: int
    no: int
    text: str


# Running headers/footers that interrupt multi-line values at page breaks.
FURNITURE = [
    r"^\s*\d{1,3}\s*$",                                   # bare page number
    r"^NIST SP 800-186\s",                                  # SP 800-186 header
    r"^February 2023\s",
    r"^NIST SP 800-90A, Rev 1\s",
    r"^\u00a9 1998 American Bankers Association X9\.62-1998", # X9.62 draft footer
    r"^- \d+ -\s*$",
    r"^SEC 2 - \d .*Page \d+\s*$",                           # SEC 2 v1 header
    r"^Page \d+ of \d+ \u00a7",                               # SEC 2 v2 footer
    r"^SEC 2 \(Draft\) Ver\. 2\.0 ",                         # SEC 2 v2 header
    r"^\d\.\d .*SEC 2 \(Draft\) Ver\. 2\.0\s*$",
]
FURNITURE_RE = re.compile("|".join(f"(?:{f})" for f in FURNITURE))


def lines_with_pages(text: str, drop_furniture: bool = True) -> list[Line]:
    """Split pypdf text into Line records carrying the PDF page number.

    Page headers, footers and bare page numbers are dropped (they would
    otherwise terminate a hex value that continues across a page break)."""
    page = 0
    out = []
    for i, raw in enumerate(text.splitlines()):
        m = PAGE_RE.match(raw.strip())
        if m:
            page = int(m.group(1))
            continue
        if drop_furniture and FURNITURE_RE.search(raw):
            continue
        out.append(Line(page, i, raw))
    return out


def find_line(lines: list[Line], pattern: str, start: int = 0, flags=0) -> int:
    rx = re.compile(pattern, flags)
    for i in range(start, len(lines)):
        if rx.search(lines[i].text):
            return i
    return -1


# --------------------------------------------------------------------------
# labelled-value extraction
# --------------------------------------------------------------------------

@dataclass
class Field:
    label: str
    kind: str              # "hex" | "dec"
    words: list[str] = field(default_factory=list)
    page: int = 0
    line: int = 0

    @property
    def text(self) -> str:
        return " ".join(self.words)

    @property
    def value(self) -> int:
        s = "".join(self.words)
        return int(s, 16) if self.kind == "hex" else int(s, 10)


def _clean_words(s: str) -> list[str]:
    s = s.replace("\\", " ").replace(",", " ").replace(".", " ")
    return s.split()


def _is_continuation(words: list[str], kind: str) -> bool:
    """A line continues the current value if it is nothing but digit words
    and is not a lone page number (short, all-decimal)."""
    if not words:
        return False
    rx = HEXWORD_RE if kind == "hex" else DECWORD_RE
    if not all(rx.match(w) for w in words):
        return False
    if len(words) == 1 and len(words[0]) <= 3:
        return False           # page number / footnote mark
    return True


def grab_fields(lines: list[Line], start: int, stop: int,
                labels: dict[str, str], sep: str = "=",
                stop_at: str | None = None) -> list[Field]:
    """Scan `lines[start:stop]` for `label <sep> value` with continuation lines.

    `labels` maps a regex (anchored at line start, after optional spaces) to
    the value kind ("hex" or "dec"). The label text is normalised by removing
    spaces (so `G x` and `Gx` both become `Gx`). `stop_at` is a regex that ends
    the scan early.
    """
    label_rx = re.compile(
        r"^\s*(" + "|".join(f"(?:{k})" for k in labels) + r")\s*" + re.escape(sep) + r"\s*(.*)$")
    stop_rx = re.compile(stop_at) if stop_at else None
    out: list[Field] = []
    cur: Field | None = None
    for i in range(start, min(stop, len(lines))):
        t = lines[i].text
        if stop_rx and stop_rx.search(t):
            break
        m = label_rx.match(t)
        if m:
            lab = re.sub(r"\s+", "", m.group(1))
            kind = None
            for k, v in labels.items():
                if re.fullmatch(k, m.group(1).strip()):
                    kind = v
                    break
            cur = Field(lab, kind or "hex", [], lines[i].page, lines[i].no)
            out.append(cur)
            words = _clean_words(m.group(2))
            if words and all((HEXWORD_RE if cur.kind == "hex" else DECWORD_RE).match(w) for w in words):
                cur.words.extend(words)
            elif words:
                # value does not start on the label line (e.g. "p =" then digits)
                # or has trailing prose; keep only the leading digit words
                lead = []
                for w in words:
                    if (HEXWORD_RE if cur.kind == "hex" else DECWORD_RE).match(w):
                        lead.append(w)
                    else:
                        break
                cur.words.extend(lead)
                if len(lead) != len(words):
                    cur = None   # prose follows: no continuation
            continue
        if cur is not None:
            words = _clean_words(t)
            if _is_continuation(words, cur.kind):
                cur.words.extend(words)
            elif t.strip() == "":
                continue      # blank lines inside a value (page breaks)
            else:
                cur = None
    return out


def fields_to_dict(fields: list[Field]) -> dict[str, Field]:
    d: dict[str, Field] = {}
    for f in fields:
        if f.label not in d:
            d[f.label] = f
    return d


# --------------------------------------------------------------------------
# SEC 2 v1.0 glyph-name font decoding
# --------------------------------------------------------------------------

def decode_sec2v1_glyphs(text: str) -> str:
    """SEC 2 v1.0 (dvips, 1998) embeds its typewriter font with glyph names
    `/B<letter>` instead of Unicode mappings, so pypdf emits `/BY/BY/BX` for
    `FFE`. The names are systematic: `/B` followed by the letter at index
    (character code - 0x2E) of the alphabet, i.e. `/BC`..`/BL` = `0`..`9`,
    `/BP` = `=`, `/BT`..`/BY` = `A`..`F`. This is a code-point rule, not a
    value lookup, so decoding it is parsing, not retyping.
    """
    def repl(m: re.Match) -> str:
        idx = ord(m.group(1)) - ord("A")
        return chr(0x2E + idx)
    return re.sub(r"/B([A-Z])", repl, text)
