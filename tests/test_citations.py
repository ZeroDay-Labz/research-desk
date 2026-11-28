from research_desk.db.models import Source
from research_desk.export.citations import (
    citation_key,
    export,
    split_name,
    to_apa,
    to_bibtex,
    to_mla,
    to_ris,
)

SRC = Source(title="Deep learning for protein structure", authors=["John M. Jumper", "Ludwig van Beethoven", "Ana Silva"],
             year=2021, venue="Nature", doi="10.1038/s41586-021-03819-2")


def test_split_name():
    assert split_name("Jane Q. Doe") == ("Jane Q.", "Doe")
    assert split_name("Doe, Jane") == ("Jane", "Doe")
    assert split_name("Ludwig van Beethoven") == ("Ludwig", "van Beethoven")
    assert split_name("Plato") == ("", "Plato")


def test_formats():
    assert citation_key(SRC) == "jumper2021deep"
    bib = to_bibtex(SRC)
    assert bib.startswith("@article{jumper2021deep,")
    assert "author = {Jumper, John M. and van Beethoven, Ludwig and Silva, Ana}" in bib
    assert "journal = {Nature}" in bib
    apa = to_apa(SRC)
    assert apa.startswith("Jumper, J. M., van Beethoven, L., & Silva, A. (2021). Deep learning")
    assert "https://doi.org/10.1038/s41586-021-03819-2" in apa
    assert to_mla(SRC).startswith('Jumper, John M., et al. "Deep learning for protein structure."')
    ris = to_ris(SRC)
    assert "TY  - JOUR" in ris and ris.strip().endswith("ER  -")
    assert export([SRC, SRC], "bibtex").count("@article") == 2
