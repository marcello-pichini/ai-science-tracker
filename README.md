# AI Science Tracker — Source code and data

Visit the official [AI Science Tracker](https://aisciencetracker.org/) website to search discoveries, compare evidence and follow links to the original studies.

This repository contains the catalog data, the code that builds the website and the tests that check each release.

## Manifest

AI is speeding up how science produces results. The pace will keep growing, and new findings will appear faster than any person, lab or journal can follow. We are entering the era of post-human-comprehensible AI. This tracker is built for that situation: a public, source-linked record of what AI helped discover, when, by whom and on what evidence, so that people can still see what has been found, check it against the original source and build on it.

Read the manifest: https://aisciencetracker.org/manifesto.html

## What this is

An English-language catalog of scientific results enabled by AI since 2020, with original sources, dates, evidence caveats and editorial relevance scores. A separate model catalog uses Epoch AI data and connects model families to discoveries by name. A family match does not establish which model version was used.

The project is an open, source-linked record of AI-enabled science, open research questions and public software vulnerabilities. Every record keeps its original source link and a stable ID, and all three collections are open data that an MCP server can query (discoveries and research questions as JSON and CSV, vulnerabilities as JSON Lines; discoveries and a vulnerability preview also through a static API), so researchers and AI agents can check a claim against its source. The discovery catalog is built with automated literature searches and AI-assisted review of each original source, and is not exhaustive, and figures are reported by the sources, not independently verified. Corrections and suggestions from researchers anywhere are welcome; accepted ones are credited.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24217686.svg)](https://doi.org/10.5281/zenodo.24217686) [![HOL Guard](https://img.shields.io/endpoint?url=https%3A%2F%2Fhol.org%2Fapi%2Fregistry%2Fbadges%2Fplugin%3Fslug%3Dmarcello-pichini%252Fai-science-tracker%26metric%3Drelease)](https://hol.org/registry/plugins/marcello-pichini%2Fai-science-tracker) [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/marcello-pichini/ai-science-tracker/badge)](https://scorecard.dev/viewer/?uri=github.com/marcello-pichini/ai-science-tracker)

<!-- key-numbers:start -->
**Key numbers as of 2026-12-26** (updated with every catalog release):

- 6,140 catalog entries about scientific results enabled by AI, in 12 fields, from 2,706 organizations
- 492,120 records in the global vulnerability dataset, joined from 21 public sources
- 456 notable AI models from Epoch AI (CC BY 4.0), grouped into 59 model families
<!-- key-numbers:end -->

[Browse the site](https://aisciencetracker.org/) · [Methodology](https://aisciencetracker.org/methodology.html)

## Run locally

```sh
python3 scripts/serve_site.py
```

Open http://127.0.0.1:8800. The pages fetch JSON, so opening HTML through `file://` will not work.

## Languages

English at the site root is the canonical edition. Italian, German, French, Spanish and Simplified Chinese are pre-generated under `/it/`, `/de/`, `/fr/`, `/es/` and `/zh/` by `python3 scripts/generate_share.py` (or `python3 scripts/i18n_site.py` alone). A first visit to the English home page, or to another editorial page at the site root, redirects to the matching edition. The browser language list is checked first; only Simplified Chinese tags (`zh`, `zh-CN`, `zh-SG`, `zh-Hans`) select `/zh/`. A timezone hint is used only when that list names neither English nor a supported language. Share pages and organization profiles stay in English. A manual choice is stored in `localStorage` (`ast-lang`), never in a cookie, and is never overwritten by detection. An automatic redirect is not stored. Search-engine crawlers are not redirected. The header language control is a compact menu (a globe and the current code) and keeps the current page, query and fragment. On narrow screens the section menu collapses behind a button so the wordmark stays on one row.

Interface and editorial copy live in `i18n/messages/<lang>.json`. English is the key. Strings may contain `{n}` for numbers and `⟦…⟧` for text that sits inside a link or other inline element; `⟦*⟧` marks a discovery title that must stay unchanged. `python3 scripts/i18n_site.py --check` fails when a locale is missing a key. Optional discovery summaries, keyed by entry id, live in `i18n/discoveries/<lang>.json` and fall back to English. To add a language, copy `i18n/messages/en.json` and `i18n/discoveries/it.json`, translate them, and add the code to `LOCALES` in `scripts/i18n_site.py`.

GitHub Pages cannot read a visitor’s country. If Cloudflare proxies the domain, a Worker could read `CF-IPCountry`, but country is not language (Switzerland is the obvious case), so the site does not depend on it.

## Structure

The frontend lives in `site/`, including the English pages, assets, translated pages and generated profiles. GitHub Pages publishes its contents at the public URL root alongside the shared `data/`, `api/` and `schema/` directories. The local preview serves the same page and dataset routes.

- `site/index.html`: discoveries, search, filters and charts.
- `site/models.html`: model releases and discovery links by family.
- `site/profile.html`: lab and model-family profiles (`?org=NAME`, `?family=ID`) with timeline, discoveries and releases.
- `site/methodology.html`: selection, verification and scoring criteria.
- `site/security.html`: the global vulnerability dataset (public CVE and advisory records joined from their original sources; built by `scripts/build_vuln_global.py`, fields in `docs/vulnerability-global-schema.md`, sources and terms in `docs/vulnerability-sources.md`). The site shows an overview, 48 category pages and a preview (`data/vulnerabilities-preview.json`, `data/vulnerabilities-overview.json`, written by `scripts/build_vuln_site.py`); the full files are on Hugging Face and Kaggle. Vulnerabilities are not included in the scientific-discovery count.
- `site/research-problems.html` (Open problems): open questions that a language model extracted from recent papers, by field, in `data/research-problems/` (`index.json`, `recent.json` and 2,000-row files per field). Add a reviewed batch with `python3 scripts/research_problems.py --import BATCH.csv`, regenerate and push: `.github/workflows/open-problems-dataset.yml` then rebuilds the full CSV/JSON and publishes them to Hugging Face and Kaggle. CC BY 4.0 with attribution; not part of the discovery count.
- `site/styles.css`: the single shared stylesheet, including the print version; fonts are hosted locally under `site/assets/fonts/`. Design rules: `docs/DESIGN.md`.
- `site/share/`, `site/profiles/`, `site/og/`, `site/sitemap.xml`, `site/robots.txt`, `site/llms.txt`: generated by `scripts/generate_share.py` (see below).
- `data/discoveries.json`: curated records, documented in `docs/discovery-schema.md`.
- `data/archived-discoveries.json`: excluded historical records with preserved share pages. Archived retractions also retain their individual API URLs. Active counts, profiles, feeds, CSV exports and API lists exclude archived records.
- `data/models.json`: generated model data; do not edit manually.
- `scripts/generate_models.py`: Epoch AI import and family linking.

Discovery IDs are stable identifiers: some retain historical Italian slugs so existing links continue to work. New links use `#discovery=ID`; legacy `#scoperta=ID` links remain supported. Model family links use `models.html#fam-ID`.

## Update the data

Add or correct discoveries in `data/discoveries.json`, preserving existing IDs, source links, documented date bases and evidence limitations. Verification means the source was checked; it does not mean the findings were independently replicated. After any title, technology or membership change, rerun `python3 scripts/generate_models.py` before `python3 scripts/generate_share.py` so family links and downstream outputs remain consistent. The tests check link completeness without requiring the raw Epoch CSV.

Download the Epoch AI notable models CSV to `work/epoch/notable_ai_models.csv`, then run:

```sh
python3 scripts/generate_models.py
python3 -m unittest discover -s tests
```

The CSV and research working files are excluded from Git. The generated source metadata includes the SHA-256 fingerprint of the input CSV; it does not establish a download date. Shared `styles.css` and `catalog-ui.js` asset URLs include the first 12 characters of each asset’s SHA-256 hash; update the corresponding root-page references when changing either asset; generated pages inherit the stylesheet hash. The design tests enforce matching versions, preventing cached JavaScript from breaking newly deployed pages. The pages let browsers cache the JSON files (GitHub Pages sends `max-age=600`), so a data update can take up to 10 minutes to show for a returning reader. Review generated family links before publishing; they are based on names, not independent attribution.

A GitHub Actions workflow (`.github/workflows/check.yml`, read-only permissions) runs the tests on every push and pull request, then reruns `python3 scripts/generate_share.py` and fails if generated outputs differ from what is committed. After changing data or the generator, rerun the generator and commit its output. The generator also builds [Daily Report](https://aisciencetracker.org/daily-report.html) from the active discoveries snapshot. It uses the latest recorded intake day and the six preceding calendar days, not the system date or a new research job. The report is deployed with the same catalog files when the push passes Check.

## Sharing, filters and printing

- Filters are kept in the query string: `index.html?q=&field=&org=&year=&family=&min=&sort=`. The "Copy filter link" button copies the current view; "Download selection" saves the listed entries as JSON or CSV, and each entry has "Copy link" and "Copy reference" buttons.
- "Copy link" on a discovery copies the canonical URL in the CSV field `catalog_entry_url`. The page at `share/SLUG.html` is readable without JavaScript and links to `index.html#discovery=ID`. The slug defaults to the stable record ID, with shorter names listed in [share paths](data/share-paths.json). API files and preview cards still use the ID.
- After changing discoveries or the design, run `python3 scripts/generate_share.py` (changed cards are detected using `og/card-hashes.json`; add `--force` to redraw every card. It needs Google Chrome, or set `CHROME=/path/to/chrome`) and commit the generated files.
- Printing or "Save as PDF" from `index.html` produces a light, control-free list with full summaries and source URLs.

## Source context, trends and contributions

Entry details distinguish source checking from independent scientific confirmation and expose the three editorial subscores without hover. The annual chart switches between catalog-entry counts and mean editorial relevance; source composition and addition dates describe the collection, not worldwide scientific activity or review freshness.

Methodology includes live annual tables for evidence-annotation coverage and primary source composition. Missing annotations do not mean missing scientific evidence. Counts describe catalog entries, which can bundle or overlap results; the 20–100 relevance scale is a coarse editorial aid with thirteen possible values, not a cross-field quality ranking. Timeline and model charts support keyboard selection and announce the selected record; dense date groups can be opened through an entry chooser.

Corrections and missing-result suggestions open public GitHub issue forms. They require GitHub sign-in, original sources and editorial review. They never change the catalog automatically. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to suggest, correct or review entries, and [Discussions](https://github.com/marcello-pichini/ai-science-tracker/discussions) for ideas.

The shared UI helper is `site/assets/catalog-ui.js`. The test command also exercises its metric, disclosure and correction-link behavior using Node.js (no package installation needed).

## Attribution and hosting

Model data: [Epoch AI, Data on AI models](https://epoch.ai/data/ai-models), used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The exported subset, field names and family associations are adapted for this catalog. Original model metrics and names are preserved.

Additional numerical benchmark evidence: [11 separately licensed source snapshots](docs/public-benchmarks.md), explored on the [model-progress page](https://aisciencetracker.org/model-progress.html#metrics-heading). Component downloads retain their own licenses, attribution, source revisions and change notices. CharXiv adapted numerical data is CC BY-SA 4.0; these benchmark files are excluded from the blanket catalog CC BY 4.0 grant and from the catalog Hugging Face export. The existing SWE-bench Verified selection remains CC BY-NC 4.0. METR public 50%/80% time horizons retain CC BY 4.0, versioned suites and 95% intervals; the daily check does not imply active upstream maintenance.

Font: Schibsted Grotesk, distributed under the SIL Open Font License in `site/assets/fonts/OFL.txt`.

A GitHub Actions workflow (`.github/workflows/check.yml`) runs the checks, assembles `site/` with `data/`, `api/` and `schema/`, and deploys the result to GitHub Pages. The site loads no external JavaScript libraries; the only third-party script is the Cloudflare Web Analytics beacon on public pages, described in the privacy notes on the About page. Published claims and editorial scores have the limitations described on the methodology page; coverage is incomplete.

## Use it from an AI assistant

**MCP server (any MCP client, no install, no token):** `https://mcp.aisciencetracker.org/mcp` (Streamable HTTP, read-only). Tools: `search_discoveries`, `get_discovery`, `list_fields`, `search_vulnerabilities`, `get_vulnerability`, `get_math_attack_summary`, `search_math_attack_results`, `get_open_problems_summary`, `search_open_problems`, `search_ai_safety`, `get_ai_safety_claim`. [Python client examples and SciLink configuration](mcp/examples/README.md). Listed in the official [MCP Registry](https://registry.modelcontextprotocol.io/) as `io.github.marcello-pichini/ai-science-tracker` and on [Glama](https://glama.ai/mcp/connectors/io.github.marcello-pichini/ai-science-tracker); Server Card at `https://mcp.aisciencetracker.org/mcp/server-card`. Source and search rules: [`mcp/`](mcp/README.md).

```sh
claude mcp add --transport http ai-science-tracker https://mcp.aisciencetracker.org/mcp
codex mcp add ai-science-tracker --url https://mcp.aisciencetracker.org/mcp
gemini extensions install https://github.com/marcello-pichini/ai-science-tracker
amp mcp add ai-science-tracker https://mcp.aisciencetracker.org/mcp
opencode mcp add ai-science-tracker --url https://mcp.aisciencetracker.org/mcp
```

In Claude, add it from the [Connectors Directory](https://claude.ai/directory/connectors/ai-science-tracker); in ChatGPT or other clients, add it as a custom connector with the same URL.

The repository ships a skill that answers "what's new in AI science?" from the catalog instead of a general web search. It is fast and cheap in tokens: the catalog data is many megabytes, but the skill filters it locally and returns a typical answer of 1-12 KB (roughly 300-3,000 tokens), so research that would need many searches and page reads becomes one short call.

- **Claude Code:** `/plugin marketplace add marcello-pichini/ai-science-tracker`, then `/plugin install ai-science-tracker@ai-science-tracker`. A second plugin, `ai-vulnerability-tracker`, covers known exploited and recent critical vulnerabilities from the global vulnerability dataset (`plugins/ai-vulnerability-tracker/`); its name predates the move from AI-found cases to the global dataset.
- **Other agents that read `SKILL.md` skills (for example Codex):** copy `plugins/ai-science-tracker/skills/ai-science-tracker/` into the agent's skills folder. It needs Python 3 and no packages.
- **ChatGPT, Gemini and other assistants without skills:** point them at https://aisciencetracker.org/llms.txt, the Atom feed `feed.xml` or the JSON API under `api/v1/`.

## Dataset and API

Download the open discovery catalog in `data/discoveries.json` and `data/discoveries.csv`. Model releases are in `data/models.json`. JSON Schemas are in `schema/`. A read-only static API lives under `api/v1/` (`index.json` plus one file per record), described for tools and agents by an OpenAPI 3.1 file at `api/v1/openapi.json`. CSV files and `api/` are generated by `python3 scripts/generate_share.py`; never edit them by hand. See the [Dataset and API page](https://aisciencetracker.org/dataset.html) and the [changelog](CHANGELOG.md).

The [catalog coverage comparison](https://aisciencetracker.org/profiles/catalog-evidence.html) provides reproducible year/field composition tables and `data/catalog-summary.csv`. The [global vulnerability dataset](https://aisciencetracker.org/security.html) brings together public CVEs and advisories, with links to the original sources and full dataset downloads. Vulnerabilities are counted separately from scientific discoveries. Generation and counting rules: [search discovery](docs/search-discovery.md).

## License and citation

Catalog content (`data/discoveries.json`, summaries, editorial scores, documentation) is licensed under [CC BY 4.0](LICENSE). Attribute it as "AI Science Tracker, https://aisciencetracker.org/". Epoch AI model data keeps its own CC BY 4.0 attribution, the font keeps the SIL OFL, and linked sources keep their own terms. The site code (HTML, CSS, JavaScript, Python scripts) is licensed under the [MIT License](LICENSE-CODE). GitHub's "Cite this repository" uses `CITATION.cff`; it cites the catalog, not the underlying scientific papers. Releases are archived on [Zenodo](https://doi.org/10.5281/zenodo.24217686). The global vulnerability dataset keeps each source's terms (`docs/vulnerability-sources.md`); its derived fields are CC BY 4.0.

After each successful main-site deployment, the `Publish datasets` workflow synchronizes deployed discoveries with the [Discoveries dataset](https://huggingface.co/datasets/marcello-pichini/ai-science-tracker). The [Global Vulnerability Dataset](https://huggingface.co/datasets/marcello-pichini/global-vulnerability-dataset) and [Open problems in science](https://huggingface.co/datasets/marcello-pichini/open-research-problems) have independent publication workflows. A [Kaggle copy](https://www.kaggle.com/datasets/marcellopichini/ai-science-tracker-ai-enabled-discoveries) of the discovery catalog is also available. The `Publish datasets` workflow also creates at most one dated GitHub release per UTC day when `data/` has changed; the connected Zenodo integration archives that release as a new version. Unchanged data do not create a release, and the Hugging Face card retains the catalog snapshot date. Manual runs select the latest successful site deployment. The workflow retains its historical `.github/workflows/weekly-release.yml` path.

The standalone dataset workflow checks for new **Models**, **Math attack** and
**Discoveries** snapshots daily. Models and Math attack publish to Hugging
Face, Kaggle and Zenodo. The Discoveries-only Zenodo deposit runs separately
from the repository archive. Open problems publishes after changes to its
research-question data. Vulnerabilities publishes when a new full dataset
release is available. All dataset cards point to https://aisciencetracker.org/.
