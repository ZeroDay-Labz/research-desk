from research_desk.db.models import Source
from research_desk.db.repository import fts_query


def make(title="CRISPR off-target detection", doi="10.1000/abc", **kw):
    return Source(title=title, authors=["Jane Doe", "Ali Khan"], year=2020, doi=doi,
                  abstract="Genome editing specificity in human cells.", **kw)


def test_add_and_get(repo):
    sid = repo.add_source(make())
    src = repo.get_source(sid)
    assert src.title.startswith("CRISPR")
    assert src.authors == ["Jane Doe", "Ali Khan"]
    assert src.read_status == "unread"


def test_dedupe_by_doi_and_title(repo):
    a = repo.add_source(make(doi="https://doi.org/10.1000/ABC"))
    b = repo.add_source(make(doi="10.1000/abc", venue="Nature"))
    assert a == b
    assert repo.get_source(a).venue == "Nature"  # merged
    c = repo.add_source(Source(title="CRISPR Off-Target   Detection!", year=2020))
    assert c == a
    d = repo.add_source(make(title="Something else", doi=""))
    assert d != a
    assert len(repo.list_sources()) == 2


def test_merge_keeps_full_text(repo):
    sid = repo.add_source(make())
    repo.set_pdf(sid, "/tmp/x.pdf", "full body text about nucleases")
    repo.add_source(make(venue="Cell"))
    assert repo.get_source(sid, with_text=True).full_text.startswith("full body")


def test_full_text_search_sources_notes_tags(repo):
    a = repo.add_source(make())
    b = repo.add_source(make(title="Protein folding with deep learning", doi="10.1/b"))
    repo.set_pdf(b, "/tmp/b.pdf", "alphafold transformer architecture")
    repo.create_note("Remember the zebrafish experiment", source_id=a)
    repo.add_tag(b, "machine-learning")
    assert [s.id for s in repo.list_sources(query="folding")] == [b]
    assert [s.id for s in repo.list_sources(query="alphaf")] == [b]  # prefix + PDF text
    assert [s.id for s in repo.list_sources(query="zebrafish")] == [a]  # via notes
    assert [s.id for s in repo.list_sources(query="machine")] == [b]  # via tags
    assert repo.list_sources(query='"; DROP TABLE sources; --') == []
    assert fts_query('a "b" c*') == '"a"* "b"* "c"*'


def test_projects_collections_and_counts(repo):
    p = repo.create_project("Gene therapy")
    a = repo.add_source(make(), project_id=p.id)
    b = repo.add_source(make(title="Other", doi="10.1/o"))
    repo.set_starred(b, True)
    repo.set_read_status(a, "read")
    assert [s.id for s in repo.list_sources(project_id=p.id)] == [a]
    assert [s.id for s in repo.list_sources(project_id=p.id, query="crispr")] == [a]
    assert [s.id for s in repo.list_sources(collection="starred")] == [b]
    assert [s.id for s in repo.list_sources(collection="unread")] == [b]
    counts = repo.collection_counts()
    assert counts["all"] == 2 and counts["starred"] == 1 and counts["unread"] == 1
    assert repo.list_projects()[0].source_count == 1
    repo.add_to_project(p.id, [b])
    assert repo.get_project(p.id).source_count == 2
    repo.delete_project(p.id)
    assert len(repo.list_sources()) == 2  # sources survive project deletion


def test_tags(repo):
    a = repo.add_source(make())
    repo.add_tag(a, "#review ")
    repo.add_tag(a, "Review")  # case-insensitive duplicate
    assert repo.tags_for_source(a) == ["review"]
    assert [s.id for s in repo.list_sources(tag="review")] == [a]
    repo.rename_tag("review", "lit-review")
    assert repo.tags_for_source(a) == ["lit-review"]
    repo.remove_tag(a, "lit-review")
    assert repo.list_tags() == []


def test_notes(repo):
    a = repo.add_source(make())
    n = repo.create_note("# Key finding\nCas9 variants", source_id=a)
    assert n.display_title == "Key finding"
    repo.update_note(n.id, body="updated")
    assert repo.get_note(n.id).body == "updated"
    assert repo.list_notes(source_id=a)[0].id == n.id
    p = repo.create_project("P")
    pn = repo.create_note("project-level", project_id=p.id)
    assert [x.id for x in repo.list_notes(project_id=p.id)] == [pn.id]
    repo.delete_sources([a])
    assert repo.get_note(n.id) is None  # cascade


def test_library_keys_and_cache(repo):
    repo.add_source(make())
    assert "doi:10.1000/abc" in repo.library_keys()
    repo.cache_put("k", "[1]")
    assert repo.cache_get("k") == "[1]"
    assert repo.cache_get("k", max_age=-1) is None
