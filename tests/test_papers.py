"""papers: the local research store (tags, links, index, fetching from
Crossref and arXiv, full texts). Network and pdftotext are faked; tests that
write use a store in tmp_path, never research/."""
import io
import json
import subprocess
from pathlib import Path

import pytest

from ates_model import papers


def store(root: Path) -> Path:
    """A two-paper store: b2021 extends a2020."""
    (root / "papers").mkdir(parents=True)
    (root / "tags.toml").write_text('[tags]\nates = "the scale"\nforest = "trees"\n')
    (root / "papers" / "a2020.toml").write_text(
        'key = "a2020"\ntitle = "First"\nauthors = ["Ash, A", "Birch, B", "Cedar, C"]\nyear = 2020\n'
        'venue = "J"\ndoi = "10.1/a"\ntags = ["ates"]\nsummary = "why a"\nfindings = ["f1"]\nused_in = ["README.md"]\n'
        'abstract = "abs a"\n')
    (root / "papers" / "b2021.toml").write_text(
        'key = "b2021"\ntitle = "Second"\nauthors = ["Doe, D", "Elm, E"]\nyear = 2021\n'
        'url = "https://x/b"\ntags = ["ates", "forest"]\nsummary = "why b"\n'
        '\n[[links]]\nto = "a2020"\nrel = "extends"\nnote = "builds on"\n')
    return root


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_research_store_is_valid():
    assert papers.check() == []


def test_research_index_is_current():
    assert (papers.ROOT / "INDEX.md").read_text() == papers.index(), "run: python -m ates_model.papers index"


def test_research_check_catches_bad_tags_and_links(tmp_path):
    (tmp_path / "papers").mkdir()
    (tmp_path / "tags.toml").write_text('[tags]\nates = "x"\n')
    (tmp_path / "papers" / "a2020.toml").write_text(
        'key = "a2020"\ntitle = "T"\nauthors = ["A, B"]\nyear = 2020\ntags = ["ates", "nope"]\nsummary = "s"\n'
        '\n[[links]]\nto = "missing"\nrel = "likes"\n')
    problems = papers.check(tmp_path)
    assert any("unknown tag 'nope'" in p for p in problems)
    assert any("unknown paper 'missing'" in p for p in problems)
    assert any("unknown relation 'likes'" in p for p in problems)


def test_research_text_licence_routing(tmp_path):
    assert papers.text_path("k", "https://creativecommons.org/licenses/by/4.0/", tmp_path).parent.name == "fulltext"
    assert papers.text_path("k", "http://arxiv.org/licenses/nonexclusive-distrib/1.0/", tmp_path).parent.name == "fulltext-private"
    assert papers.text_path("k", "", tmp_path).parent.name == "fulltext-private"


def test_research_clean_marks_headings_and_drops_noise():
    raw = ("Header\n\n2\n\n2.1\n\nInput data\n\nThe DEM is con-\nverted here.\n\nHeader\n\n"
           "3 Results\n\nHeader\n\nHeader\n\n1 Dept of Geography, SFU, Canada\n")
    out = papers.clean(raw)
    assert "## 2.1 Input data" in out and "## 3 Results" in out
    assert "converted here." in out and "Header" not in out
    assert "## 1 Dept" not in out


def test_research_private_text_is_ignored_by_git():
    import subprocess
    r = subprocess.run(["git", "check-ignore", "-q", "research/fulltext-private/x.md"], cwd=Path(__file__).parent.parent)
    assert r.returncode == 0


def test_research_fetch_tells_arxiv_from_doi():
    assert papers.ARXIV.match("2603.06382").group(1) == "2603.06382"
    assert papers.ARXIV.match("arXiv:2304.07213v3").group(1) == "2304.07213"
    assert papers.ARXIV.match("10.5194/nhess-24-947-2024") is None


def test_cite_and_show_follow_links_both_ways(tmp_path):
    p = papers.load(store(tmp_path))
    assert papers.cite(p["a2020"]) == "Ash et al. (2020)"
    assert papers.cite(p["b2021"]) == "Doe and Elm (2021)"
    a = papers.show(p["a2020"], p, abstract=True)
    assert "<- b2021 extends" in a and "doi:10.1/a" in a and "used in: README.md" in a and "abstract: abs a" in a
    b = papers.show(p["b2021"], p)
    assert "-> extends a2020: builds on" in b and "https://x/b" in b and "abstract" not in b


def test_index_lists_papers_tags_and_links(tmp_path):
    out = papers.index(store(tmp_path))
    assert out.index("`b2021` | 2021") < out.index("`a2020` | 2020")  # newest first
    assert "- **forest** (trees): `b2021`" in out
    assert "- `b2021` extends `a2020`: builds on" in out
    assert "| abstract only |" in out


def test_check_flags_missing_fields_wrong_file_and_private_text(tmp_path):
    root = store(tmp_path)
    (root / "papers" / "c.toml").write_text('key = "c2022"\ntitle = "T"\ntags = []\n'
                                            'fulltext = "fulltext/c2022.md"\nfulltext_license = "arxiv"\n')
    problems = papers.check(root)
    assert "c2022: missing authors" in problems and "c2022: file is c.toml" in problems
    assert any("isn't Creative Commons" in p for p in problems)


def test_set_replaces_or_inserts_before_links():
    t = 'key = "k"\nfulltext = "old"\n\n[[links]]\nto = "x"\n'
    assert 'fulltext = "new"' in papers._set(t, "fulltext", "new") and "old" not in papers._set(t, "fulltext", "new")
    added = papers._set(t, "fulltext_source", "arXiv")
    assert added.index("fulltext_source") < added.index("[[links]]")
    assert papers._set('key = "k"\n', "a", "b").endswith('a = "b"\n')


def test_fetch_from_crossref(tmp_path, monkeypatch):
    root = store(tmp_path)
    msg = {"message": {"title": ["A <i>study</i>"], "author": [{"family": "Fir", "given": "F"}],
                       "published": {"date-parts": [[2024, 1]]}, "container-title": ["NHESS"], "DOI": "10.5194/x",
                       "abstract": "<jats:p>Abstract. Snow &amp; ice.</jats:p>"}}
    seen = []
    monkeypatch.setattr(papers.urllib.request, "urlopen",
                        lambda req, timeout: seen.append(req.full_url) or Response(json.dumps(msg).encode()))
    p = papers.fetch("10.5194/x", "fir2024", root)
    d = papers.load(root)["fir2024"]
    assert seen == ["https://api.crossref.org/works/10.5194/x"]
    assert d["title"] == "A study" and d["authors"] == ["Fir, F"] and d["year"] == 2024
    assert d["abstract"] == "Snow & ice." and d["url"] == "https://doi.org/10.5194/x" and d["tags"] == []
    with pytest.raises(SystemExit):
        papers.fetch("10.5194/x", "fir2024", root)
    assert p.exists()


ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>CHM  v2</title>
<author><name>John Brandt</name></author><author><name>Plato</name></author>
<published>2026-03-06T15:33:31Z</published><summary> Canopy
 heights. </summary></entry></feed>"""


def test_fetch_from_arxiv(tmp_path, monkeypatch):
    root = store(tmp_path)
    seen = []
    monkeypatch.setattr(papers.urllib.request, "urlopen",
                        lambda req, timeout: seen.append(req.full_url) or Response(ATOM.encode()))
    papers.fetch("arXiv:2603.06382v1", "brandt2026", root)
    d = papers.load(root)["brandt2026"]
    assert seen == ["https://export.arxiv.org/api/query?id_list=2603.06382"]
    assert d["title"] == "CHM v2" and d["authors"] == ["Brandt, John", "Plato"] and d["year"] == 2026
    assert d["doi"] == "10.48550/arXiv.2603.06382" and d["venue"] == "arXiv preprint" and d["abstract"] == "Canopy heights."
    monkeypatch.setattr(papers.urllib.request, "urlopen", lambda req, timeout: Response(b'<feed xmlns="http://www.w3.org/2005/Atom"/>'))
    with pytest.raises(SystemExit):
        papers.fetch("2601.00001", "none2026", root)


RAW = "1 Introduction\n\nSnow is co-\nld.\n\n2 Methods\n\nWe looked.\n"


@pytest.mark.parametrize("licence,folder", [("https://creativecommons.org/licenses/by/4.0/", "fulltext"),
                                            ("http://arxiv.org/licenses/nonexclusive-distrib/1.0/", "fulltext-private")])
def test_text_routes_by_licence_and_records_it(licence, folder, tmp_path, monkeypatch):
    root = store(tmp_path)
    monkeypatch.setattr(papers.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=RAW))
    out = papers.text("a2020", tmp_path / "a.pdf", licence, "publisher", root)
    assert out == root / folder / "a2020.md"
    body = out.read_text()
    assert body.startswith("# First") and "Licence: " + licence in body and "Snow is cold." in body
    d = papers.load(root)["a2020"]
    assert d["fulltext"] == f"{folder}/a2020.md" and d["fulltext_license"] == licence and d["fulltext_source"] == "publisher"
    assert papers.find_text("a2020", root) == out
    assert [h for _, h in papers.sections("a2020", root)] == ["1 Introduction", "2 Methods"]
    # Re-extracting under the other licence moves the text, never leaving a copy behind.
    other = "http://arxiv.org/licenses/nonexclusive-distrib/1.0/" if folder == "fulltext" else "https://creativecommons.org/licenses/by/4.0/"
    papers.text("a2020", tmp_path / "a.pdf", other, "publisher", root)
    assert not out.exists()
    assert papers.sections("b2021", root) == [] and papers.find_text("b2021", root) is None


def test_main_reads_the_real_store(capsys):
    papers.main(["list", "--tag", "canopy-height"])
    assert "tolan2024" in capsys.readouterr().out
    papers.main(["show", "toft2024"])
    assert "-> extends larsen2020" in capsys.readouterr().out
    papers.main(["links", "toft2024"])
    out = capsys.readouterr().out
    assert "-> extends" in out and "<- validates" in out
    papers.main(["tags"])
    assert "release-area" in capsys.readouterr().out
    papers.main(["sections", "sykes2024"])
    assert "Introduction" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        papers.main(["check"])
    assert e.value.code == 0 and "ok:" in capsys.readouterr().out


def test_main_index_fetch_and_text_dispatch(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(papers, "ROOT", tmp_path)
    papers.main(["index"])
    assert (tmp_path / "INDEX.md").read_text() == papers.index()  # index() still reads the real store
    calls = []
    monkeypatch.setattr(papers, "fetch", lambda ref, key: calls.append(("fetch", ref, key)) or "f")
    monkeypatch.setattr(papers, "text", lambda *a: calls.append(("text", *a)) or "t")
    papers.main(["fetch", "10.1/x", "x2020"])
    papers.main(["text", "x2020", "p.pdf", "--license", "L", "--source", "S"])
    assert calls == [("fetch", "10.1/x", "x2020"), ("text", "x2020", Path("p.pdf"), "L", "S")]
