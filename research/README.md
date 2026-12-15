# Research store

The papers this project leans on, as a small knowledge graph: one TOML file per
paper (a node), typed links between papers (edges), and a fixed tag vocabulary.
It exists so a question about the literature starts from a few hundred lines
of local text instead of a web search.

**Read [INDEX.md](INDEX.md) first.** Open a paper's file only for its findings
or abstract. For detail, list a paper's sections and read just the one you need:

```bash
uv run python -m ates_model.papers sections sykes2024   # headings with line numbers
# then read research/fulltext/sykes2024.md from that line
```

## Querying

```bash
uv run python -m ates_model.papers list --tag forest --tag validation   # papers with every tag
uv run python -m ates_model.papers show toft2024 [--abstract]
uv run python -m ates_model.papers links toft2024                       # edges both ways
uv run python -m ates_model.papers tags
```

## A paper file

| Field | Written by | Meaning |
|---|---|---|
| `key`, `title`, `authors`, `year`, `venue`, `doi`, `url`, `abstract` | `fetch`, from Crossref | Never typed by hand, so they can't be misremembered. |
| `verified` | `fetch` | The metadata came from Crossref by DOI. |
| `tags` | hand | From [tags.toml](tags.toml) only. |
| `summary` | hand | One line: why it matters to this project. |
| `findings` | hand | Short, quantitative, taken from the source named in `findings_source`. |
| `used_in` | hand | Files in this repo that rely on it. |
| `[[links]]` | hand | `to` another key, `rel` one of: extends, validates, compares, uses-method, uses-data, supersedes, contradicts. Optional `note`. |

## Full texts

`research/fulltext/<key>.md` holds text extracted from the PDF by `pdftotext`
(poppler), with paragraphs joined and section headings marked `##`. Tables,
equations and figure text come out garbled, and a few table cells get marked
as headings: check any number against the original before relying on it.

**Licences.** Text is committed only when its licence is Creative Commons.
Anything else goes to `research/fulltext-private/`, which is git-ignored, so
it stays on the machine that extracted it. The paper's file records the
licence and source either way (`fulltext_license`, `fulltext_source`), and
`check` fails if non-CC text is pointed at the public folder.

```bash
uv run python -m ates_model.papers text tolan2024 ~/Downloads/2304.07213v3.pdf \
    --license https://creativecommons.org/licenses/by/4.0/ --source arXiv:2304.07213v3
```

Use the published version where its licence allows. An arXiv preprint has
its own licence, which may not be Creative Commons even when the published
paper is (`meyer2021` is one).

Not yet extracted: `larsen2020` (CC BY, but Springer blocks automated
downloads; download it in a browser and run `text`).

## Adding a paper

```bash
uv run python -m ates_model.papers fetch 10.5194/nhess-24-947-2024 sykes2024   # a DOI (Crossref)
uv run python -m ates_model.papers fetch 2603.06382 brandt2026                  # or an arXiv id
# fill in tags, summary, findings, used_in, links
uv run python -m ates_model.papers check && uv run python -m ates_model.papers index
```

Write findings only from the abstract or the paper itself, and say which in
`findings_source`. If neither is to hand, leave `findings` empty.
