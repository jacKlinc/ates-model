# Research store

The papers this project leans on, as a small knowledge graph: one TOML file per
paper (a node), typed links between papers (edges), and a fixed tag vocabulary.
It exists so a question about the literature starts from a few hundred lines
of local text instead of a web search.

**Read [INDEX.md](INDEX.md) first.** Open a paper's file only for its findings
or abstract.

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

## Adding a paper

```bash
uv run python -m ates_model.papers fetch 10.5194/nhess-24-947-2024 sykes2024
# fill in tags, summary, findings, used_in, links
uv run python -m ates_model.papers check && uv run python -m ates_model.papers index
```

Write findings only from the abstract or the paper itself, and say which in
`findings_source`. If neither is to hand, leave `findings` empty.
