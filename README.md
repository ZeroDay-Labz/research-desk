<p align="center">
  <img src="research_desk/resources/icon.png" width="96" alt="">
</p>

<h1 align="center">Research Desk</h1>

<p align="center">
  A <b>desktop workspace for scientific research</b>: search six scholarly databases at once, collect papers
  into projects, fetch and read open-access PDFs, write Markdown notes, clip web pages and export
  citations. Everything lives in one local SQLite file with full-text search over titles, abstracts,
  PDF text and your notes.
</p>

<p align="center">
  <a href="https://github.com/ZeroDay-Labz/research-desk/actions/workflows/ci.yml"><img src="https://github.com/ZeroDay-Labz/research-desk/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-3776ab" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/Qt-6%20(PySide6)-41cd52" alt="Qt 6 / PySide6">
  <img src="https://img.shields.io/badge/platform-Linux-7c6cf2" alt="Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-a6e3a1" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://zeroday-labz.github.io/research-desk/"><b>Website</b></a> ·
  <a href="https://github.com/ZeroDay-Labz/research-desk/releases/latest"><b>Download</b></a> ·
  <a href="#getting-started"><b>Install</b></a> ·
  <a href="#how-it-works"><b>How it works</b></a>
</p>

<p align="center">
  <img src="docs/screenshots/library.png" alt="Research Desk library: sidebar with collections, projects and tags, a list of saved papers, and the detail panel with abstract, tags and project membership" width="900">
</p>

Think of it as a free, local-first research manager in the spirit of Zotero or Mendeley, built around
*discovery*: one search box, six databases, one merged list. No account, no cloud, no tracking. Research Desk talks directly to public scholarly APIs, identifies itself
honestly, and keeps your library on your own disk. It exports BibTeX and RIS, so it works alongside the tools
you already use.

---

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Getting started](#getting-started)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [How it works](#how-it-works)
  - [Architecture](#architecture)
  - [Federated search and rank fusion](#federated-search-and-rank-fusion)
  - [De-duplication: one work, many records](#de-duplication-one-work-many-records)
  - [The library: SQLite, FTS5 and BM25](#the-library-sqlite-fts5-and-bm25)
  - [Finding open-access PDFs](#finding-open-access-pdfs)
  - [Web clipping](#web-clipping)
  - [Concurrency model](#concurrency-model)
  - [Being a good API citizen](#being-a-good-api-citizen)
  - [UI engineering](#ui-engineering)
- [Data and privacy](#data-and-privacy)
- [Development](#development)
- [Project layout](#project-layout)
- [License](#license)

## Features

**Discover**
- One search box across **OpenAlex, PubMed, arXiv, Europe PMC, Crossref and Semantic Scholar**, or
  switch to **Web** for DuckDuckGo results.
- Results from every source are merged into one de-duplicated list, ranked with reciprocal rank fusion,
  and labelled with which databases found them.
- Filter by type, year and open access. Sort by relevance, citations or date.
- Each provider's result count and errors are shown live as the results arrive.

**Library and projects**
- Smart collections: All, Starred, Unread, With PDF, With notes, Recently added.
- Colour-coded **projects** with a research question, and free-form **tags**.
- Instant full-text filtering across titles, authors, abstracts, venues, **extracted PDF text**, notes and tags.
- Reading status (Unread, Reading, Read), stars, bulk actions, and drag and drop onto projects.
- Add anything by **DOI, arXiv id or URL**, or drop PDFs straight onto the window.

**Read and annotate**
- Built-in **PDF reader** (QtPdf) with find-in-document, zoom and fit-width, plus a notes pane beside the page.
- **Markdown notes** per source and per project, with autosave, a live preview and a findings/methods/questions template.
- **Related** tab: a paper's references and the papers that cite it (via Semantic Scholar), one click to add any of them.

**Collect from the web**
- An embedded Chromium browser (QtWebEngine) with quick links to Scholar, PubMed, bioRxiv, Cochrane and more.
- **Clip page** turns the article you're reading into a library entry: clean full text, authors, DOI and journal.
- PDFs you download in the browser are imported and indexed automatically.

**Cite**
- Copy or export **BibTeX, RIS, APA and MLA** for one source, a selection, a project or the whole library.

**Polish**
- Hand-built dark and light themes, a **Ctrl+K command palette** with fuzzy matching, toasts with quick
  actions, designed empty states, and window layout remembered between sessions.

## Screenshots

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/search.png" alt="Federated search results with provider chips and counts"></td>
    <td width="50%"><img src="docs/screenshots/reader.png" alt="Built-in PDF reader with an arXiv paper and the notes pane"></td>
  </tr>
  <tr>
    <td><b>Discover.</b> Five databases searched in parallel and merged into one ranked, de-duplicated list. The chips show how many results each provider returned.</td>
    <td><b>Reader.</b> Open-access PDFs are fetched, stored and text-indexed. Notes sit beside the page.</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/notes.png" alt="A project view with Markdown notes for the selected paper"></td>
    <td><img src="docs/screenshots/library-light.png" alt="The library in the light theme"></td>
  </tr>
  <tr>
    <td><b>Projects and notes.</b> Every project has a research question, its own sources and its own notes.</td>
    <td><b>Light theme.</b> Every colour comes from one palette, so both themes stay consistent.</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/palette.png" alt="The command palette filtering actions and projects"></td>
    <td><img src="docs/screenshots/browser.png" alt="The research browser start page"></td>
  </tr>
  <tr>
    <td><b>Command palette.</b> Ctrl+K jumps to any action, project, tag or paper.</td>
    <td><b>Research browser.</b> Browse journals, then clip the page or download its PDF into your library.</td>
  </tr>
</table>

## Getting started

### Debian, Ubuntu, Mint, Pop!_OS and other Linux

```bash
git clone https://github.com/ZeroDay-Labz/research-desk.git
cd research-desk
./run.sh
```

On the first run, `run.sh` does the following:

1. It installs [uv](https://docs.astral.sh/uv/) into `~/.local/bin` if it's missing. This doesn't need sudo, and the script asks first.
2. On Debian-family systems, it checks for the few system libraries Qt needs (`libxcb-cursor0 libxkbcommon-x11-0
   libnss3 libegl1`) and offers to `apt-get install` any that are missing.
3. It downloads a matching Python and the pinned dependencies from `uv.lock`, then starts the app.

The first start takes a minute or two. After that it opens in a couple of seconds.

To add Research Desk to your application menu with its icon:

```bash
./install-launcher.sh
```

### Manual setup

```bash
uv sync --frozen          # create .venv from the lockfile
uv run research-desk      # or: .venv/bin/python main.py
```

Without uv, use any Python 3.12+: `python -m venv .venv && .venv/bin/pip install . && .venv/bin/research-desk`.

### Optional settings

Under **Settings** you can add the following:
- **An email for Unpaywall.** Unpaywall finds a legal free PDF for many more DOIs.
- **Free API keys for NCBI, OpenAlex and Semantic Scholar.** These raise the rate limits.

They're stored only on your computer and sent only to the service they belong to.

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| <kbd>Ctrl</kbd>+<kbd>K</kbd> / <kbd>Ctrl</kbd>+<kbd>P</kbd> | Command palette: jump to anything |
| <kbd>Ctrl</kbd>+<kbd>1</kbd> / <kbd>2</kbd> / <kbd>3</kbd> | Discover / Library / Browser |
| <kbd>Ctrl</kbd>+<kbd>F</kbd> | Focus search on the current page |
| <kbd>Ctrl</kbd>+<kbd>L</kbd> | Add by DOI, arXiv id or link |
| <kbd>Ctrl</kbd>+<kbd>I</kbd> | Import PDFs |
| <kbd>Ctrl</kbd>+<kbd>N</kbd> | New note for the selected source |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>N</kbd> | New project |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>C</kbd> | Clip the page open in the browser |
| <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>L</kbd> | Toggle light / dark |
| <kbd>Ctrl</kbd>+<kbd>E</kbd> / <kbd>Ctrl</kbd>+<kbd>S</kbd> | Toggle note preview / save note now |
| <kbd>S</kbd> / <kbd>R</kbd> / <kbd>Delete</kbd> | Star / cycle read status / delete the selected sources |

---

## How it works

### Architecture

```mermaid
flowchart LR
    subgraph UI["UI thread (Qt event loop)"]
        MW[MainWindow] --> SV[Discover]
        MW --> LV[Library]
        MW --> RV[PDF reader]
        MW --> BV[Browser<br/>QtWebEngine]
        MW --> CP[Command palette]
        SV & LV & RV & BV --> CTX
        CTX[AppContext<br/>signals + actions]
    end

    subgraph BG["Worker threads"]
        AGG[SearchAggregator<br/>ThreadPoolExecutor x8]
        PDF[PDF fetch + text extraction<br/>httpx + pypdf]
        CLIP[Clipper<br/>trafilatura + citation_* meta]
    end

    subgraph NET["Public APIs"]
        OA[OpenAlex] & PM[PubMed E-utilities] & AX[arXiv] & EP[Europe PMC] & CR[Crossref] & S2[Semantic Scholar] & UP[Unpaywall] & DDG[DuckDuckGo]
    end

    CTX -- "run_async()" --> AGG & PDF & CLIP
    AGG --> OA & PM & AX & EP & CR & S2 & DDG
    PDF --> UP
    CTX <--> REPO[(Repository<br/>SQLite WAL + FTS5)]
    AGG <--> REPO
```

The code is split into four layers that depend only downward:

| Layer | Package | Responsibility |
| --- | --- | --- |
| UI | `research_desk.ui` | Widgets, theming, the command palette. No SQL and no HTTP. |
| Application | `ui/context.py`, `workers.py` | `AppContext` holds the shared services and is the single place where actions happen. It emits change signals (`library_changed`, `projects_changed`, `notes_changed`…) that every view listens to. |
| Domain and I/O | `search`, `clip`, `export` | Pure Python: providers, the aggregator, PDF and HTML handling, citation formatting. No Qt imports, so it's all testable without a display. |
| Storage | `research_desk.db` | `Repository` over SQLite with dataclass models, schema migrations and FTS. |

Views never talk to each other directly. A view calls an `AppContext` action, the action changes the
repository, and a signal tells every interested view to refresh. Adding a fourth place that shows notes,
for example, needs no changes to the other three.

### Federated search and rank fusion

Every provider implements one small interface: `search(query, limit) -> list[Source]`. Each provider
normalizes its own response format into a common `Source` dataclass:
- **OpenAlex** ships abstracts as an *inverted index* (`{"word": [positions]}`). It's rebuilt into prose by placing each word at its positions.
- **arXiv** returns Atom XML.
- **PubMed** takes two round-trips, `esearch` for ids then `efetch` for the XML records, and has structured abstracts with labelled sections.
- **Europe PMC** and **Crossref** return JSON with their own quirks. Crossref abstracts arrive as JATS XML; the `<jats:title>` heading is dropped and the remaining markup stripped to plain text.

The `SearchAggregator` sends the query to every enabled provider at the same time on a thread pool, and
reports each provider back to the UI as soon as it finishes. That's how the chips fill in live.

Merging ranked lists from systems with incomparable scores is a classic information-retrieval problem.
OpenAlex's relevance score, PubMed's "best match" and arXiv's Lucene score can't be added together. Research Desk
uses **Reciprocal Rank Fusion** (Cormack, Clarke & Büttcher, SIGIR 2009), which ignores raw scores and uses only
each result's *rank* in each list:

$$\mathrm{RRF}(d) \;=\; \sum_{p \,\in\, \text{providers}} \frac{1}{k + \mathrm{rank}_p(d)}, \qquad k = 60$$

A paper that several databases agree on collects a contribution from each of them and rises. A paper ranked
first by only one database still scores well, but not overwhelmingly: with k = 60, rank 1 is worth 1/61
and rank 10 is worth 1/70, so no single provider dominates. Two small multiplicative boosts follow: ×1.05
for records with an abstract and ×1.03 for open-access records. They break ties toward results you can
actually read. Results are cached in SQLite for 24 hours, keyed on provider, limit and the normalized
query. Re-running a search or paging between views costs no network traffic, and stale rows are purged after a week.

### De-duplication: one work, many records

The same paper usually comes back from four or five providers, each with different gaps. Merging works in two passes:

1. **DOI identity.** DOIs are normalized: lower-cased, with `https://doi.org/`, `doi:` and similar
   prefixes stripped. Records sharing a DOI are the same work.
2. **Title and year identity**, for records without a DOI, which is typical for arXiv preprints and some
   PubMed entries. Titles are normalized with Unicode NFKD, reduced to ASCII, stripped of markup tags,
   lower-cased, and every run of non-alphanumerics collapsed to one space. So
   `“Off-Target Effects in CRISPR/Cas9”` and `off target effects in crispr cas9` match.
   A second pass folds DOI-less records into DOI'd records with the same title key and year.

When records merge, `Source.merge()` keeps the best of each field:
- the longest abstract and the longest author list
- the first non-empty venue, URL, PDF link and TLDR
- the maximum citation count
- open access if any record says so
- every external id (PMID, PMCID, arXiv id, OpenAlex id…)
- the list of providers that found it

The same identity rules apply when you save a paper. If it's already in your library, the existing row is
enriched rather than duplicated, enforced by a partial unique index: `CREATE UNIQUE INDEX … ON sources(doi) WHERE doi <> ''`.

### The library: SQLite, FTS5 and BM25

The library is one SQLite database in WAL mode, with `synchronous = NORMAL` and foreign keys enforced.
WAL lets the UI thread read while a worker thread writes extracted PDF text. Schema changes are versioned
through `PRAGMA user_version`.

```mermaid
erDiagram
    projects ||--o{ project_sources : contains
    sources  ||--o{ project_sources : "belongs to"
    sources  ||--o{ source_tags : has
    tags     ||--o{ source_tags : labels
    sources  ||--o{ notes : "annotated by"
    projects ||--o{ notes : "annotated by"
    sources  ||..|| sources_fts : "indexed (FTS5)"
    notes    ||..|| notes_fts : "indexed (FTS5)"
```

Full-text search uses two **FTS5 external-content tables**, `sources_fts` and `notes_fts`. The text is
stored once, in the real tables, and the FTS index references it by `rowid`. `AFTER INSERT/UPDATE/DELETE`
triggers keep the index in sync using FTS5's `'delete'` command, so the index can never drift from the data,
even if the database is edited by hand. The tokenizer is `porter unicode61 remove_diacritics 2`:
- *porter* stems words, so `sleeping` finds `sleep`
- *unicode61* folds case
- *remove_diacritics 2* matches `Genevieve` to `Geneviève`

Library filtering sorts matches by **BM25** with weighted columns, so a hit in the title counts far more than a hit deep in the PDF:

```sql
bm25(sources_fts, 10.0,  4.0,          2.0,      1.0,   0.5)
--               title   authors_text  abstract  venue  full_text
```

User input is never handed to FTS5 as raw query syntax. It's tokenized with `\w+` and rebuilt as quoted
prefix terms (`crispr off` becomes `"crispr"* "off"*`). Typing `"`, `NEAR` or `-` can't throw a syntax
error, and results update while you type. The same query also matches notes (through `notes_fts`) and tag
names, joined back to their sources. The text box in the library therefore searches everything you know about a paper.

### Finding open-access PDFs

**Find PDF** tries candidate sources in order and stops at the first one that returns a real PDF:

1. the PDF link reported by any provider
2. `arxiv.org/pdf/<id>` for arXiv preprints
3. Europe PMC's rendered PDF for PubMed Central articles
4. **Unpaywall**'s best open-access location for the DOI, if you've set an email

Publishers often return an HTML landing page where you expected a PDF. The downloader streams the
response and checks the first kilobyte for the `%PDF` magic bytes. If it's HTML instead, the downloader
looks for a `citation_pdf_url` meta tag (the Highwire Press tags Google Scholar relies on) and follows it
once. Downloads are written to a `.part` file and atomically renamed, so a cancelled download never leaves
a corrupt PDF in your library. Files are named `<normalized-title>-<sha1[:8]>.pdf`.

After download, **pypdf** extracts the text (up to 300 pages or 2 million characters). The text goes into
`sources.full_text`, and the triggers index it. From then on a phrase you remember from page 14 finds the paper.

### Web clipping

Clipping combines two extraction strategies:
- **[trafilatura](https://trafilatura.readthedocs.io/)** removes navigation, ads and boilerplate to produce the article's main text.
- **Highwire `citation_*` meta tags** (`citation_title`, `citation_author`, `citation_doi`,
  `citation_journal_title`, `citation_publication_date`, `citation_pdf_url`) give exact bibliographic
  metadata on nearly every journal site.

When those tags are present, the clip is filed as a paper with real authors and a DOI, not as a generic web page.

### Concurrency model

Qt widgets may only be touched from the GUI thread, so all slow work runs in a `QThreadPool`.
`run_async(fn, on_done, on_error)` wraps a callable in a `QRunnable` whose result comes back through a
signal. Qt queues delivery of that signal onto the GUI thread automatically, so callbacks can update widgets
safely. The UI never blocks on the network: you can keep browsing your library while a search, a 20 MB
PDF download and a text extraction run at the same time.

Inside a search, the aggregator uses its own `ThreadPoolExecutor` (8 workers) and `as_completed`, so a slow
provider never delays results from a fast one. One provider failing, being rate-limited or timing out
produces a per-provider error chip, not a failed search.

The repository serializes writes with a re-entrant lock around a single connection. Combined with WAL, this
gives safe concurrent access without a connection pool.

### Being a good API citizen

Each provider declares a `min_interval`. A per-provider lock and a class-level timestamp enforce it across every thread, so parallel searches and PDF lookups never burst past a provider's limit:

| Provider | Spacing | Why |
| --- | --- | --- |
| arXiv | 3.0 s | arXiv's API terms ask for one request every three seconds |
| Semantic Scholar | 1.1 s | public pool limit without a key |
| DuckDuckGo | 1.0 s | courtesy |
| PubMed | 0.35 s | NCBI allows 3 requests/s without an API key (10/s with one) |
| OpenAlex | 0.12 s | stays under OpenAlex's 10 requests/s limit |
| Crossref, Europe PMC, Unpaywall | 0.1 s | |

Requests send an honest `User-Agent` (`ResearchDesk/<version>`) rather than impersonating a browser.
That's both more ethical and more reliable: several sites rate-limit spoofed browser strings harder than
honest clients. HTTP 401, 403 and 429 responses become clear messages in the UI instead of stack traces.

### UI engineering

- **Theme system.** One `Palette` dataclass per theme feeds a generated QSS stylesheet and the SVG icon
  renderer. Switching themes regenerates both and emits a signal, so custom-painted widgets (cards, badges,
  chips) repaint in the new colours.
- **Icons** are inline SVG strings rendered on demand at the right colour and device-pixel ratio, so they stay crisp on HiDPI screens.
- **Source cards** are painted by a `QStyledItemDelegate` over a `QListView` model, not built from
  widgets. This keeps the list smooth with thousands of entries.
- **Command palette.** Uses [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) `WRatio` with Unicode-aware
  normalization, drawn as an in-window overlay so it works the same on Wayland and X11.
- **Notes** autosave 500 ms after you stop typing. Every notes panel showing the same source (detail pane,
  reader, project dialog) stays in sync through `notes_changed`, with an origin guard so the panel you're
  typing in never reloads under your cursor.

## Data and privacy

| What | Where |
| --- | --- |
| Library database | `~/.local/share/ResearchDesk/library.sqlite3` |
| PDFs | `~/.local/share/ResearchDesk/files/` |
| Browser profile (cookies, cache) | `~/.local/share/ResearchDesk/browser/` |
| Settings and API keys | `~/.config/ResearchDesk/` |

- **No telemetry.** Nothing is sent anywhere except the searches you run, to the providers you've enabled.
- **API keys and email** are stored locally and sent only to the service that needs them.
- **Backups.** Copy the `ResearchDesk` data folder. It's one SQLite file plus your PDFs.

## Development

```bash
uv sync                                   # includes the dev group: pytest, pytest-qt, ruff
uv run pytest                             # 22 tests, run headless
uv run ruff check .
```

The tests run offline. Provider parsers are tested against **recorded real API responses** in
`tests/fixtures/`. The repository tests cover CRUD, merging on re-add, FTS ranking, and matching through
notes and tags. The UI tests build the full main window offscreen with pytest-qt
(`QT_QPA_PLATFORM=offscreen`) and drive it through adding sources, filtering, autosaving notes, the command palette and theme switches.

PyCharm users can open the folder directly. Point the interpreter at `.venv/bin/python` and run `main.py`.

## Project layout

```
research_desk/
├── app.py                 # QApplication setup and entry point
├── config.py              # XDG paths, persisted settings
├── workers.py             # QRunnable + signals: run_async()
├── db/
│   ├── schema.sql         # tables, partial unique DOI index, FTS5 + triggers
│   ├── models.py          # Source / Project / Note / Tag, DOI + title normalization
│   └── repository.py      # all SQL; merge-on-insert; FTS query builder
├── search/
│   ├── base.py            # Provider interface, throttling, errors
│   ├── openalex.py  pubmed.py  arxiv.py  europepmc.py
│   ├── crossref.py  semantic_scholar.py  unpaywall.py  web.py
│   └── aggregator.py      # parallel fan-out, RRF merge, 24 h cache
├── clip/
│   ├── extractor.py       # trafilatura + citation_* metadata
│   └── pdf.py             # OA PDF discovery, safe download, text extraction
├── export/citations.py    # BibTeX, RIS, APA, MLA
└── ui/                    # theme, icons, views, widgets, command palette
tests/                     # pytest + pytest-qt, recorded API fixtures
```

## License

[MIT](LICENSE). Search results and abstracts belong to their publishers and are retrieved from the providers'
public APIs under their respective terms.
