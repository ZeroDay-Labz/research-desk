"""Citation formatting: BibTeX, RIS, APA 7 and MLA 9."""

from __future__ import annotations

import re
import unicodedata

from ..db.models import Source

BIB_TYPES = {"article": "article", "review": "article", "preprint": "misc", "book": "book",
             "chapter": "incollection", "thesis": "phdthesis", "web": "online", "dataset": "misc"}
RIS_TYPES = {"article": "JOUR", "review": "JOUR", "preprint": "UNPB", "book": "BOOK",
             "chapter": "CHAP", "thesis": "THES", "web": "ELEC", "dataset": "DATA", "pdf": "GEN"}


def split_name(name: str) -> tuple[str, str]:
    """Return (given, family) for 'Jane Q. Doe' or 'Doe, Jane Q.'."""
    name = name.strip()
    if "," in name:
        family, given = (p.strip() for p in name.split(",", 1))
        return given, family
    parts = name.split()
    if len(parts) == 1:
        return "", parts[0]
    particles = {"van", "von", "de", "der", "den", "da", "del", "di", "la", "le", "du"}
    i = len(parts) - 1
    while i > 1 and parts[i - 1].lower() in particles:
        i -= 1
    return " ".join(parts[:i]), " ".join(parts[i:])


def initials(given: str) -> str:
    chunks = re.split(r"[\s]+", given.strip())
    out = []
    for c in chunks:
        if not c:
            continue
        out.append("-".join(p[0].upper() + "." for p in c.split("-") if p))
    return " ".join(out)


def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def citation_key(src: Source) -> str:
    family = split_name(src.authors[0])[1] if src.authors else "anon"
    word = next((w for w in re.findall(r"[A-Za-z]+", src.title) if len(w) > 3), "work")
    return re.sub(r"[^A-Za-z0-9]", "", _ascii(family)).lower() + str(src.year or "") + word.lower()


def _bib_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("&", "\\&").replace("%", "\\%")


def to_bibtex(src: Source) -> str:
    kind = BIB_TYPES.get(src.source_type, "misc")
    fields: list[tuple[str, str]] = [("title", "{" + _bib_escape(src.title) + "}")]
    if src.authors:
        names = []
        for a in src.authors:
            given, family = split_name(a)
            names.append(f"{family}, {given}" if given else family)
        fields.append(("author", _bib_escape(" and ".join(names))))
    if src.year:
        fields.append(("year", str(src.year)))
    if src.venue:
        venue_field = {"article": "journal", "incollection": "booktitle"}.get(kind, "howpublished")
        if kind == "online":
            venue_field = "organization"
        fields.append((venue_field, _bib_escape(src.venue)))
    if src.doi:
        fields.append(("doi", src.doi))
    if src.link:
        fields.append(("url", src.link))
    if arxiv := src.external_ids.get("arxiv"):
        fields.extend([("eprint", arxiv), ("archivePrefix", "arXiv")])
    body = ",\n".join(f"  {k} = {{{v}}}" if not v.startswith("{") else f"  {k} = {v}" for k, v in fields)
    return f"@{kind}{{{citation_key(src)},\n{body}\n}}"


def to_ris(src: Source) -> str:
    lines = [f"TY  - {RIS_TYPES.get(src.source_type, 'GEN')}", f"TI  - {src.title}"]
    for a in src.authors:
        given, family = split_name(a)
        lines.append(f"AU  - {family}, {given}" if given else f"AU  - {family}")
    if src.year:
        lines.append(f"PY  - {src.year}")
    if src.venue:
        lines.append(f"{'T2' if src.source_type != 'article' else 'JO'}  - {src.venue}")
    if src.abstract:
        lines.append(f"AB  - {src.abstract}")
    if src.doi:
        lines.append(f"DO  - {src.doi}")
    if src.link:
        lines.append(f"UR  - {src.link}")
    for t in src.tags:
        lines.append(f"KW  - {t}")
    lines.append("ER  - ")
    return "\n".join(lines)


def _apa_authors(authors: list[str]) -> str:
    names = []
    for a in authors:
        given, family = split_name(a)
        names.append(f"{family}, {initials(given)}".strip().rstrip(",") if given else family)
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) <= 20:
        return ", ".join(names[:-1]) + ", & " + names[-1]
    return ", ".join(names[:19]) + ", … " + names[-1]


def to_apa(src: Source) -> str:
    authors = _apa_authors(src.authors)
    year = f"({src.year})" if src.year else "(n.d.)"
    title = src.title.rstrip(".")
    parts = [f"{authors} {year}." if authors else f"{title}. {year}."]
    if authors:
        parts.append(f"{title}.")
    if src.venue:
        parts.append(f"*{src.venue}*.")
    if src.doi:
        parts.append(f"https://doi.org/{src.doi}")
    elif src.url:
        parts.append(src.url)
    return " ".join(parts)


def to_mla(src: Source) -> str:
    if src.authors:
        given, family = split_name(src.authors[0])
        first = f"{family}, {given}" if given else family
        if len(src.authors) == 2:
            authors = f"{first}, and {src.authors[1]}"
        elif len(src.authors) > 2:
            authors = f"{first}, et al"
        else:
            authors = first
        lead = authors.rstrip(".") + ". "
    else:
        lead = ""
    out = f'{lead}"{src.title.rstrip(".")}."'
    if src.venue:
        out += f" *{src.venue}*,"
    if src.year:
        out += f" {src.year},"
    if src.doi:
        out += f" https://doi.org/{src.doi}."
    elif src.url:
        out += f" {src.url}."
    return out.rstrip(",") + ("" if out.endswith(".") else ".")


FORMATS = {"bibtex": to_bibtex, "ris": to_ris, "apa": to_apa, "mla": to_mla}


def export(sources: list[Source], fmt: str) -> str:
    fn = FORMATS[fmt]
    sep = "\n\n" if fmt in {"bibtex", "ris"} else "\n\n"
    return sep.join(fn(s) for s in sources) + "\n"
