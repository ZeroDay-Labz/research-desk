-- Research Desk schema, version 1

CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    color       TEXT NOT NULL DEFAULT '#7c6cf2',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    id                INTEGER PRIMARY KEY,
    title             TEXT NOT NULL,
    authors_json      TEXT NOT NULL DEFAULT '[]',
    authors_text      TEXT NOT NULL DEFAULT '',
    year              INTEGER,
    venue             TEXT NOT NULL DEFAULT '',
    abstract          TEXT NOT NULL DEFAULT '',
    tldr              TEXT NOT NULL DEFAULT '',
    doi               TEXT NOT NULL DEFAULT '',
    url               TEXT NOT NULL DEFAULT '',
    pdf_url           TEXT NOT NULL DEFAULT '',
    pdf_path          TEXT NOT NULL DEFAULT '',
    source_type       TEXT NOT NULL DEFAULT 'article',
    providers_json    TEXT NOT NULL DEFAULT '[]',
    external_ids_json TEXT NOT NULL DEFAULT '{}',
    citation_count    INTEGER,
    is_open_access    INTEGER NOT NULL DEFAULT 0,
    starred           INTEGER NOT NULL DEFAULT 0,
    read_status       TEXT NOT NULL DEFAULT 'unread',
    full_text         TEXT NOT NULL DEFAULT '',
    title_key         TEXT NOT NULL DEFAULT '',
    added_at          TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS sources_doi ON sources(doi) WHERE doi <> '';
CREATE INDEX IF NOT EXISTS sources_title_key ON sources(title_key, year);
CREATE INDEX IF NOT EXISTS sources_added ON sources(added_at);

CREATE TABLE IF NOT EXISTS project_sources (
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    source_id  INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    added_at   TEXT NOT NULL,
    PRIMARY KEY (project_id, source_id)
);

CREATE TABLE IF NOT EXISTS tags (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE,
    color TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS source_tags (
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    tag_id    INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (source_id, tag_id)
);

CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY,
    source_id  INTEGER REFERENCES sources(id) ON DELETE CASCADE,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    title      TEXT NOT NULL DEFAULT '',
    body       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS notes_source ON notes(source_id);
CREATE INDEX IF NOT EXISTS notes_project ON notes(project_id);

CREATE TABLE IF NOT EXISTS search_cache (
    key        TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    created_at REAL NOT NULL
);

-- Full-text search (external content tables kept in sync by triggers)
CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(
    title, authors_text, abstract, venue, full_text,
    content='sources', content_rowid='id', tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS sources_ai AFTER INSERT ON sources BEGIN
    INSERT INTO sources_fts(rowid, title, authors_text, abstract, venue, full_text)
    VALUES (new.id, new.title, new.authors_text, new.abstract, new.venue, new.full_text);
END;
CREATE TRIGGER IF NOT EXISTS sources_ad AFTER DELETE ON sources BEGIN
    INSERT INTO sources_fts(sources_fts, rowid, title, authors_text, abstract, venue, full_text)
    VALUES ('delete', old.id, old.title, old.authors_text, old.abstract, old.venue, old.full_text);
END;
CREATE TRIGGER IF NOT EXISTS sources_au AFTER UPDATE OF title, authors_text, abstract, venue, full_text ON sources BEGIN
    INSERT INTO sources_fts(sources_fts, rowid, title, authors_text, abstract, venue, full_text)
    VALUES ('delete', old.id, old.title, old.authors_text, old.abstract, old.venue, old.full_text);
    INSERT INTO sources_fts(rowid, title, authors_text, abstract, venue, full_text)
    VALUES (new.id, new.title, new.authors_text, new.abstract, new.venue, new.full_text);
END;

CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    title, body, content='notes', content_rowid='id', tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON notes BEGIN
    INSERT INTO notes_fts(rowid, title, body) VALUES (new.id, new.title, new.body);
END;
CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, body) VALUES ('delete', old.id, old.title, old.body);
END;
CREATE TRIGGER IF NOT EXISTS notes_au AFTER UPDATE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, body) VALUES ('delete', old.id, old.title, old.body);
    INSERT INTO notes_fts(rowid, title, body) VALUES (new.id, new.title, new.body);
END;
