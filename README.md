# Hard Negotiations

A book-writing repository. The manuscript and editorial records are the persistent source of truth across agents and conversations. No manuscript has been written yet.

## Architecture

| Path | Responsibility |
| --- | --- |
| `src/` | Actual literary text only, in Markdown. Currently empty apart from `.gitkeep`. |
| `web/` | Reading-site generator, stylesheet and local preview server. |
| `editorial/` | Authorial decisions, Correction Ledger, identities, schemas, SQL, validation, research and tests. |
| `.agents/skills/book-github/SKILL.md` | Agent workflow for reading, writing and validating the book. |
| `.github/workflows/pages.yml` | Validation, public-site build and opt-in GitHub Pages deployment. |

There is one copy of the manuscript: `src/`. Generated HTML is a disposable, ignored build artifact. Editorial data is never an input to the site build. Keep private research in `editorial/`; publishing only the built site does **not** hide files in a public Git repository.

## Quick start

Use Python 3.9 or later with SQLite JSON support (included in the tested Python installation). No package installation, JavaScript runtime or external fonts are required. Run commands from the repository root.

```sh
python3 editorial/tools/editorial.py validate
python3 editorial/tools/editorial.py build
python3 -m unittest discover -s editorial/tests -v
python3 web/build.py
python3 web/serve.py
```

Open [the local preview](http://127.0.0.1:8000). It binds only to your computer's loopback interface and serves `web/dist/`, never the repository root. Use `--port 8001` if needed. Stop it with Ctrl-C. After editing manuscript text, run `python3 web/build.py` again and refresh the browser. The empty-manuscript message is website interface text, not a placeholder chapter.

The generated database is `editorial/generated/editorial.sqlite`. Rebuild it after source changes; never edit or commit it. Queries below build a fresh in-memory database, so they do not require a prior `build`.

## Editorial queries

```sh
python3 editorial/tools/editorial.py query professions --at 2007-10-01
python3 editorial/tools/editorial.py query professions --at 2027-10-01
python3 editorial/tools/editorial.py query finances --at 2030-01-01
python3 editorial/tools/editorial.py query missing --at 2030-01-01
python3 editorial/tools/editorial.py query contradictions
python3 editorial/tools/editorial.py query impact --decision D003
```

Output is JSON, with stable IDs and decision references. Unknown professions and finances display as `UNDECIDED`; no character facts are invented. The default query date is `2030-01-01`, a convenience based on the **provisional** retreat year, not a commitment to its date. Supply `--at` for a different snapshot. Financial circumstances may use a JSON object to preserve dimensions such as income, assets, debt, ownership and provenance; these remain unspecified initially.

All queries require valid data. If committed decisions conflict, validation exits nonzero and prints their IDs instead of giving a misleading report. Reusable SQL lives in `editorial/queries/`; you can also query the generated database with any SQLite client. `impact` follows explicit `depends_on` edges transitively, including the selected decision. It cannot discover dependencies that have not been recorded. Pair it with a search of the manuscript and related subjects before changing a plot point.

The provisional sixteen-character roster and eight-couple development matrix are recorded as independent decisions, alongside confirmed group constraints. Run `python3 editorial/tools/editorial.py reports` to generate nine private JSON reports and `editorial/generated/character-matrices.md`. Use `query roster`, `couples`, `civilian`, `military`, `households`, `negotiations`, `relationships`, `unresolved` or `constraints` for one working report. These reports default to an undated working roster and label proposals explicitly; the existing canon queries remain committed-only. See the [character database conventions](editorial/README.md#character-development-conversation-2026-12-17) for statuses, temporal scope and open historical questions.

## Writing and extending the project

Read [AGENTS.md](AGENTS.md) and the [book-github skill](.agents/skills/book-github/SKILL.md) before editing. Read the [editorial guide](editorial/README.md) for the source schema, temporal semantics, ledger and author-approval workflow.

Add a chapter only when actual prose exists. Use lexically sortable Markdown paths such as `src/01-<author-chosen-title>.md`; path order determines the table of contents. The first `# Heading` supplies the chapter title; otherwise the file name is used. Subdirectories work, with the full relative path controlling order. Do not create stub chapters, duplicate prose into metadata, or put editorial notes in `src/`.

The dependency-free renderer supports paragraphs, ATX headings (`#` through `######`), `*emphasis*`, `**strong**`, `-` unordered lists, one-line `>` quotations, `---` scene breaks, and `[text](target)` links. Raw HTML is escaped. Links may target manuscript `.md` files, headings or `https`, `http` and `mailto` URLs. It rejects links to private files and unsafe schemes. Heading anchors lowercase the heading, remove punctuation and replace spaces with hyphens; repeated anchors get numeric suffixes. Images, tables, fenced code, ordered lists, footnotes and embedded HTML are not implemented as Markdown features. Extend the renderer and its tests deliberately when the manuscript needs more syntax.

The build reads only `src/**/*.md` and the stylesheet, writes a fresh `web/dist/`, and uses relative URLs so it works under a GitHub Pages repository subpath. Empty chapter files, missing source directories, symlinked chapters and unresolved local links fail the build. Add rendering or validation tests under `editorial/tests/` when extending those behaviors. Keep generated reports under `editorial/generated/`, not in `src/`.

## History and validation

The validator checks source shape against `editorial/schemas/editorial.schema.json`, references, dates, status/provenance, temporal canon conflicts, correction rules, selected cross-record constraints and dependency cycles. Missing development decisions are reported separately, not treated as errors. Proposed decisions stay outside canon.

After the first real commit, ordinary CLI validation automatically compares identity, decision and correction records with `HEAD` to reject edits or deletions. Use `--baseline <git-ref>` to compare with another revision. With no existing commit, this historical check cannot run; the tests exercise it in an isolated temporary Git fixture. The workflow also compares PRs with their base and later pushes with the previous push revision.

Run the full local check before review:

```sh
python3 editorial/tools/editorial.py validate
python3 editorial/tools/editorial.py build
python3 -m unittest discover -s editorial/tests -v
python3 web/build.py
```

Schema and rule checks do not understand arbitrary prose or establish research truth. Agents must inspect new material against the relevant author decisions and every applicable correction, report uncertainties, and seek author decisions when necessary.

## Future GitHub Pages setup

Nothing is published by local builds. No remote or hosting has been configured. The workflow validates PRs and pushes to `main`; it builds an artifact containing only `web/dist/`.

When the author explicitly requests publication, configure the intended repository and branch, choose GitHub Actions as the Pages source, review the public artifact, and set the repository Actions variable `PUBLISH_MANUSCRIPT` to `true`. Then a successful workflow on `main` can deploy. Leave that variable unset to keep deployment disabled. If the eventual default branch differs from `main`, update the workflow's trigger and deployment condition together. Repository creation, commits, pushes and publication require the author's explicit instruction.
