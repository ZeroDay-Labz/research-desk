"""All database access for Research Desk.

A single SQLite file holds the whole library. Access is serialized with a lock so
background workers (PDF text extraction, clipping) can safely write too.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .models import READ_STATES, Note, Project, Source, Tag, normalize_doi, normalize_title

SCHEMA_VERSION = 1
SCHEMA_FILE = Path(__file__).with_name("schema.sql")

PROJECT_COLORS = [
    "#7c6cf2", "#3ecf8e", "#f5a524", "#f0506e", "#38bdf8",
    "#e879f9", "#fb7185", "#a3e635", "#22d3ee", "#f97316",
]

COLLECTIONS = ("all", "starred", "unread", "pdfs", "recent", "notes")

SORTS = {
    "added": "s.added_at DESC",
    "year": "COALESCE(s.year, 0) DESC, s.added_at DESC",
    "title": "s.title COLLATE NOCASE ASC",
    "citations": "COALESCE(s.citation_count, 0) DESC",
    "relevance": "rank ASC",
}


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def fts_query(text: str) -> str:
    """Turn free text into a safe FTS5 query that matches word prefixes."""
    tokens = re.findall(r"\w+", text, flags=re.UNICODE)
    return " ".join(f'"{t}"*' for t in tokens)


class Repository:
    def __init__(self, path: Path | str = ":memory:") -> None:
        self.path = str(path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode = WAL")
        self._conn.execute("PRAGMA synchronous = NORMAL")
        self._migrate()

    # ------------------------------------------------------------------ infra
    def _migrate(self) -> None:
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        if version < 1:
            self._conn.executescript(SCHEMA_FILE.read_text())
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")

    def _query(self, sql: str, params: Iterable = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).fetchall()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --------------------------------------------------------------- projects
    def list_projects(self) -> list[Project]:
        rows = self._query(
            """SELECT p.*, COUNT(ps.source_id) AS source_count
               FROM projects p LEFT JOIN project_sources ps ON ps.project_id = p.id
               GROUP BY p.id ORDER BY p.name COLLATE NOCASE"""
        )
        return [self._project(r) for r in rows]

    def get_project(self, project_id: int) -> Project | None:
        rows = self._query(
            """SELECT p.*, (SELECT COUNT(*) FROM project_sources WHERE project_id = p.id)
               AS source_count FROM projects p WHERE p.id = ?""",
            (project_id,),
        )
        return self._project(rows[0]) if rows else None

    def create_project(self, name: str, description: str = "", color: str | None = None) -> Project:
        name = name.strip() or "Untitled project"
        if color is None:
            count = self._query("SELECT COUNT(*) FROM projects")[0][0]
            color = PROJECT_COLORS[count % len(PROJECT_COLORS)]
        ts = now_iso()
        with self._tx() as c:
            cur = c.execute(
                "INSERT INTO projects(name, description, color, created_at, updated_at) VALUES (?,?,?,?,?)",
                (name, description, color, ts, ts),
            )
        return self.get_project(cur.lastrowid)  # type: ignore[return-value]

    def update_project(self, project_id: int, **fields: str) -> None:
        allowed = {k: v for k, v in fields.items() if k in {"name", "description", "color"}}
        if not allowed:
            return
        sets = ", ".join(f"{k} = ?" for k in allowed)
        with self._tx() as c:
            c.execute(
                f"UPDATE projects SET {sets}, updated_at = ? WHERE id = ?",
                (*allowed.values(), now_iso(), project_id),
            )

    def delete_project(self, project_id: int) -> None:
        with self._tx() as c:
            c.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    def add_to_project(self, project_id: int, source_ids: Iterable[int]) -> int:
        ts = now_iso()
        added = 0
        with self._tx() as c:
            for sid in source_ids:
                cur = c.execute(
                    "INSERT OR IGNORE INTO project_sources(project_id, source_id, added_at) VALUES (?,?,?)",
                    (project_id, sid, ts),
                )
                added += cur.rowcount
        return added

    def remove_from_project(self, project_id: int, source_ids: Iterable[int]) -> None:
        with self._tx() as c:
            c.executemany(
                "DELETE FROM project_sources WHERE project_id = ? AND source_id = ?",
                [(project_id, sid) for sid in source_ids],
            )

    def projects_for_source(self, source_id: int) -> list[Project]:
        rows = self._query(
            """SELECT p.*, 0 AS source_count FROM projects p
               JOIN project_sources ps ON ps.project_id = p.id
               WHERE ps.source_id = ? ORDER BY p.name COLLATE NOCASE""",
            (source_id,),
        )
        return [self._project(r) for r in rows]

    # ---------------------------------------------------------------- sources
    def find_existing(self, source: Source) -> int | None:
        doi = normalize_doi(source.doi)
        if doi:
            rows = self._query("SELECT id FROM sources WHERE doi = ?", (doi,))
            if rows:
                return rows[0]["id"]
        key = normalize_title(source.title)
        if not key:
            return None
        if source.year:
            rows = self._query(
                "SELECT id FROM sources WHERE title_key = ? AND (year = ? OR year IS NULL)",
                (key, source.year),
            )
        else:
            rows = self._query("SELECT id FROM sources WHERE title_key = ?", (key,))
        if rows:
            return rows[0]["id"]
        if source.url:
            rows = self._query("SELECT id FROM sources WHERE url = ? AND url <> ''", (source.url,))
            if rows:
                return rows[0]["id"]
        return None

    def library_keys(self) -> set[str]:
        """Dedupe keys for everything in the library (marks search results 'In library')."""
        keys: set[str] = set()
        for r in self._query("SELECT doi, title_key, year FROM sources"):
            if r["doi"]:
                keys.add(f"doi:{r['doi']}")
            keys.add(f"title:{r['title_key']}|{r['year'] or ''}")
        return keys

    def add_source(self, source: Source, project_id: int | None = None) -> int:
        """Insert a source, or merge into an existing copy of the same work. Returns its id."""
        existing = self.find_existing(source)
        if existing is not None:
            current = self.get_source(existing, with_text=True)
            if current is not None:
                current.merge(source)
                if source.full_text and not current.full_text:
                    current.full_text = source.full_text
                self._write_source(current)
            if project_id is not None:
                self.add_to_project(project_id, [existing])
            return existing
        ts = now_iso()
        with self._tx() as c:
            cur = c.execute(
                """INSERT INTO sources(title, authors_json, authors_text, year, venue, abstract, tldr,
                       doi, url, pdf_url, pdf_path, source_type, providers_json, external_ids_json,
                       citation_count, is_open_access, starred, read_status, full_text, title_key,
                       added_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    source.title.strip() or "Untitled",
                    json.dumps(source.authors),
                    source.authors_text,
                    source.year,
                    source.venue,
                    source.abstract,
                    source.tldr,
                    source.doi,
                    source.url,
                    source.pdf_url,
                    source.pdf_path,
                    source.source_type,
                    json.dumps(source.providers),
                    json.dumps(source.external_ids),
                    source.citation_count,
                    int(source.is_open_access),
                    int(source.starred),
                    source.read_status if source.read_status in READ_STATES else "unread",
                    source.full_text,
                    normalize_title(source.title),
                    ts,
                    ts,
                ),
            )
            sid = cur.lastrowid
            if project_id is not None:
                c.execute(
                    "INSERT OR IGNORE INTO project_sources(project_id, source_id, added_at) VALUES (?,?,?)",
                    (project_id, sid, ts),
                )
        for tag in source.tags:
            self.add_tag(sid, tag)
        return sid  # type: ignore[return-value]

    def _write_source(self, s: Source) -> None:
        with self._tx() as c:
            c.execute(
                """UPDATE sources SET title=?, authors_json=?, authors_text=?, year=?, venue=?,
                       abstract=?, tldr=?, doi=?, url=?, pdf_url=?, pdf_path=?, source_type=?,
                       providers_json=?, external_ids_json=?, citation_count=?, is_open_access=?,
                       starred=?, read_status=?, full_text=?, title_key=?, updated_at=?
                   WHERE id=?""",
                (
                    s.title, json.dumps(s.authors), s.authors_text, s.year, s.venue, s.abstract,
                    s.tldr, s.doi, s.url, s.pdf_url, s.pdf_path, s.source_type,
                    json.dumps(s.providers), json.dumps(s.external_ids), s.citation_count,
                    int(s.is_open_access), int(s.starred), s.read_status, s.full_text,
                    normalize_title(s.title), now_iso(), s.id,
                ),
            )

    def update_source(self, source_id: int, **fields) -> None:
        current = self.get_source(source_id, with_text=True)
        if current is None:
            return
        for key, value in fields.items():
            if not hasattr(current, key):
                raise AttributeError(f"Source has no field {key!r}")
            setattr(current, key, value)
        current.doi = normalize_doi(current.doi)
        self._write_source(current)

    def set_starred(self, source_id: int, starred: bool) -> None:
        with self._tx() as c:
            c.execute("UPDATE sources SET starred = ?, updated_at = ? WHERE id = ?",
                      (int(starred), now_iso(), source_id))

    def set_read_status(self, source_id: int, status: str) -> None:
        if status not in READ_STATES:
            raise ValueError(status)
        with self._tx() as c:
            c.execute("UPDATE sources SET read_status = ?, updated_at = ? WHERE id = ?",
                      (status, now_iso(), source_id))

    def set_pdf(self, source_id: int, pdf_path: str, full_text: str = "") -> None:
        with self._tx() as c:
            c.execute(
                """UPDATE sources SET pdf_path = ?,
                       full_text = CASE WHEN ? <> '' THEN ? ELSE full_text END,
                       updated_at = ? WHERE id = ?""",
                (pdf_path, full_text, full_text, now_iso(), source_id),
            )

    def delete_sources(self, source_ids: Iterable[int]) -> None:
        with self._tx() as c:
            c.executemany("DELETE FROM sources WHERE id = ?", [(i,) for i in source_ids])

    def get_source(self, source_id: int, with_text: bool = False) -> Source | None:
        rows = self._query("SELECT * FROM sources WHERE id = ?", (source_id,))
        if not rows:
            return None
        src = self._source(rows[0], with_text=with_text)
        src.tags = self.tags_for_source(source_id)
        return src

    def list_sources(
        self,
        collection: str = "all",
        project_id: int | None = None,
        tag: str | None = None,
        query: str = "",
        sort: str = "added",
        limit: int | None = None,
    ) -> list[Source]:
        joins: list[str] = []
        where: list[str] = []
        params: list = []
        select_rank = "0 AS rank"

        q = fts_query(query) if query else ""
        if q:
            select_rank = "COALESCE(f.rank, 0) AS rank"
            joins.append(
                """LEFT JOIN (SELECT rowid, bm25(sources_fts, 10.0, 4.0, 2.0, 1.0, 0.5) AS rank
                              FROM sources_fts WHERE sources_fts MATCH ?) f ON f.rowid = s.id"""
            )
            params.append(q)
            where.append(
                """(f.rowid IS NOT NULL OR s.id IN (
                       SELECT n.source_id FROM notes n JOIN notes_fts nf ON nf.rowid = n.id
                       WHERE notes_fts MATCH ? AND n.source_id IS NOT NULL)
                    OR s.id IN (SELECT st.source_id FROM source_tags st JOIN tags t ON t.id = st.tag_id
                       WHERE t.name LIKE ?))"""
            )
            params.extend([q, f"%{query.strip()}%"])

        if project_id is not None:
            joins.append("JOIN project_sources ps ON ps.source_id = s.id AND ps.project_id = ?")
            # keep params in SQL order: joins come before WHERE
            params = self._insert_join_param(params, q, project_id)
        if tag:
            where.append(
                "s.id IN (SELECT st.source_id FROM source_tags st JOIN tags t ON t.id = st.tag_id WHERE t.name = ?)"
            )
            params.append(tag)

        if collection == "starred":
            where.append("s.starred = 1")
        elif collection == "unread":
            where.append("s.read_status = 'unread'")
        elif collection == "pdfs":
            where.append("s.pdf_path <> ''")
        elif collection == "notes":
            where.append("s.id IN (SELECT source_id FROM notes WHERE source_id IS NOT NULL)")
        elif collection == "recent":
            sort = "added"
            limit = limit or 50

        order = SORTS.get(sort, SORTS["added"])
        if sort == "relevance" and not q:
            order = SORTS["added"]
        sql = (
            f"SELECT s.*, {select_rank} FROM sources s {' '.join(joins)} "
            + (f"WHERE {' AND '.join(where)} " if where else "")
            + f"ORDER BY {order}"
            + (f" LIMIT {int(limit)}" if limit else "")
        )
        rows = self._query(sql, params)
        sources = [self._source(r, with_text=False) for r in rows]
        self._attach_tags(sources)
        return sources

    @staticmethod
    def _insert_join_param(params: list, q: str, project_id: int) -> list:
        # SQL order is: [fts join param] [project join param] [where params...]
        if q:
            return [params[0], project_id, *params[1:]]
        return [project_id, *params]

    def collection_counts(self) -> dict[str, int]:
        r = self._query(
            """SELECT COUNT(*) AS all_,
                      SUM(starred) AS starred,
                      SUM(read_status = 'unread') AS unread,
                      SUM(pdf_path <> '') AS pdfs,
                      (SELECT COUNT(DISTINCT source_id) FROM notes WHERE source_id IS NOT NULL) AS notes
               FROM sources"""
        )[0]
        return {
            "all": r["all_"] or 0,
            "starred": r["starred"] or 0,
            "unread": r["unread"] or 0,
            "pdfs": r["pdfs"] or 0,
            "notes": r["notes"] or 0,
            "recent": min(r["all_"] or 0, 50),
        }

    # ------------------------------------------------------------------- tags
    def list_tags(self) -> list[Tag]:
        rows = self._query(
            """SELECT t.*, COUNT(st.source_id) AS source_count FROM tags t
               LEFT JOIN source_tags st ON st.tag_id = t.id
               GROUP BY t.id ORDER BY t.name COLLATE NOCASE"""
        )
        return [Tag(name=r["name"], color=r["color"], id=r["id"], source_count=r["source_count"])
                for r in rows]

    def add_tag(self, source_id: int, name: str) -> None:
        name = name.strip().lstrip("#").strip()
        if not name:
            return
        with self._tx() as c:
            c.execute("INSERT OR IGNORE INTO tags(name) VALUES (?)", (name,))
            tag_id = c.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()[0]
            c.execute("INSERT OR IGNORE INTO source_tags(source_id, tag_id) VALUES (?,?)",
                      (source_id, tag_id))

    def remove_tag(self, source_id: int, name: str) -> None:
        with self._tx() as c:
            c.execute(
                """DELETE FROM source_tags WHERE source_id = ?
                   AND tag_id = (SELECT id FROM tags WHERE name = ?)""",
                (source_id, name),
            )
            c.execute("DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag_id FROM source_tags)")

    def delete_tag(self, name: str) -> None:
        with self._tx() as c:
            c.execute("DELETE FROM tags WHERE name = ?", (name,))

    def rename_tag(self, old: str, new: str) -> None:
        new = new.strip().lstrip("#").strip()
        if not new or new == old:
            return
        with self._tx() as c:
            target = c.execute("SELECT id FROM tags WHERE name = ?", (new,)).fetchone()
            source = c.execute("SELECT id FROM tags WHERE name = ?", (old,)).fetchone()
            if source is None:
                return
            if target and target[0] != source[0]:
                c.execute(
                    "INSERT OR IGNORE INTO source_tags(source_id, tag_id) SELECT source_id, ? FROM source_tags WHERE tag_id = ?",
                    (target[0], source[0]),
                )
                c.execute("DELETE FROM tags WHERE id = ?", (source[0],))
            else:
                c.execute("UPDATE tags SET name = ? WHERE id = ?", (new, source[0]))

    def tags_for_source(self, source_id: int) -> list[str]:
        rows = self._query(
            """SELECT t.name FROM tags t JOIN source_tags st ON st.tag_id = t.id
               WHERE st.source_id = ? ORDER BY t.name COLLATE NOCASE""",
            (source_id,),
        )
        return [r["name"] for r in rows]

    def _attach_tags(self, sources: list[Source]) -> None:
        if not sources:
            return
        by_id = {s.id: s for s in sources}
        rows = self._query(
            """SELECT st.source_id, t.name FROM source_tags st JOIN tags t ON t.id = st.tag_id
               ORDER BY t.name COLLATE NOCASE"""
        )
        for r in rows:
            src = by_id.get(r["source_id"])
            if src is not None:
                src.tags.append(r["name"])

    # ------------------------------------------------------------------ notes
    def list_notes(self, source_id: int | None = None, project_id: int | None = None) -> list[Note]:
        if source_id is not None:
            rows = self._query("SELECT * FROM notes WHERE source_id = ? ORDER BY updated_at DESC",
                               (source_id,))
        elif project_id is not None:
            rows = self._query(
                "SELECT * FROM notes WHERE project_id = ? AND source_id IS NULL ORDER BY updated_at DESC",
                (project_id,),
            )
        else:
            rows = self._query(
                "SELECT * FROM notes WHERE source_id IS NULL AND project_id IS NULL ORDER BY updated_at DESC"
            )
        return [self._note(r) for r in rows]

    def get_note(self, note_id: int) -> Note | None:
        rows = self._query("SELECT * FROM notes WHERE id = ?", (note_id,))
        return self._note(rows[0]) if rows else None

    def create_note(self, body: str = "", title: str = "", source_id: int | None = None,
                    project_id: int | None = None) -> Note:
        ts = now_iso()
        with self._tx() as c:
            cur = c.execute(
                "INSERT INTO notes(source_id, project_id, title, body, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                (source_id, project_id, title, body, ts, ts),
            )
        return self.get_note(cur.lastrowid)  # type: ignore[return-value]

    def update_note(self, note_id: int, body: str | None = None, title: str | None = None) -> None:
        note = self.get_note(note_id)
        if note is None:
            return
        with self._tx() as c:
            c.execute(
                "UPDATE notes SET title = ?, body = ?, updated_at = ? WHERE id = ?",
                (note.title if title is None else title, note.body if body is None else body,
                 now_iso(), note_id),
            )

    def delete_note(self, note_id: int) -> None:
        with self._tx() as c:
            c.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    def search_notes(self, query: str, limit: int = 20) -> list[Note]:
        q = fts_query(query)
        if not q:
            return []
        rows = self._query(
            """SELECT n.* FROM notes n JOIN notes_fts f ON f.rowid = n.id
               WHERE notes_fts MATCH ? ORDER BY f.rank LIMIT ?""",
            (q, limit),
        )
        return [self._note(r) for r in rows]

    # ------------------------------------------------------------------ cache
    def cache_get(self, key: str, max_age: float = 86400) -> str | None:
        rows = self._query("SELECT payload, created_at FROM search_cache WHERE key = ?", (key,))
        if rows and time.time() - rows[0]["created_at"] < max_age:
            return rows[0]["payload"]
        return None

    def cache_put(self, key: str, payload: str) -> None:
        with self._tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO search_cache(key, payload, created_at) VALUES (?,?,?)",
                (key, payload, time.time()),
            )
            c.execute("DELETE FROM search_cache WHERE created_at < ?", (time.time() - 7 * 86400,))

    # ---------------------------------------------------------------- mapping
    @staticmethod
    def _project(r: sqlite3.Row) -> Project:
        return Project(
            id=r["id"], name=r["name"], description=r["description"], color=r["color"],
            created_at=r["created_at"], updated_at=r["updated_at"],
            source_count=r["source_count"] if "source_count" in r.keys() else 0,  # noqa: SIM118 (sqlite3.Row `in` checks values)
        )

    @staticmethod
    def _note(r: sqlite3.Row) -> Note:
        return Note(
            id=r["id"], source_id=r["source_id"], project_id=r["project_id"], title=r["title"],
            body=r["body"], created_at=r["created_at"], updated_at=r["updated_at"],
        )

    @staticmethod
    def _source(r: sqlite3.Row, with_text: bool = True) -> Source:
        src = Source(
            id=r["id"],
            title=r["title"],
            authors=json.loads(r["authors_json"] or "[]"),
            year=r["year"],
            venue=r["venue"],
            abstract=r["abstract"],
            tldr=r["tldr"],
            doi=r["doi"],
            url=r["url"],
            pdf_url=r["pdf_url"],
            pdf_path=r["pdf_path"],
            source_type=r["source_type"],
            providers=json.loads(r["providers_json"] or "[]"),
            external_ids=json.loads(r["external_ids_json"] or "{}"),
            citation_count=r["citation_count"],
            is_open_access=bool(r["is_open_access"]),
            starred=bool(r["starred"]),
            read_status=r["read_status"],
            full_text=r["full_text"] if with_text else "",
            added_at=r["added_at"],
            updated_at=r["updated_at"],
        )
        return src
