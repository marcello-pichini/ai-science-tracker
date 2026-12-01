# Changelog

Data and format changes to the catalog. Dates are when the change was published. Release `v1.0.0` is archived on Zenodo ([doi:10.5281/zenodo.24217686](https://doi.org/10.5281/zenodo.24217686)).

## 2026-12-01
- Breaking: `data/open-problems.json` (Math attack) no longer contains `results`. The results are in monthly files `data/open-problems/YYYY-MM.json` (`fields` plus `rows`, newest month first), listed in `result_files` with `result_fields`; `results_total` gives the overall count. The MCP server adds a continuation cursor to `search_open_problems` (inputs `skip_files` and `offset`, outputs `next` and `complete`) and an `older_months_not_loaded` flag on the Math attack tools.

## 2026-11-28
- New page `research-problems.html` (Open problems, mint in the menu): 67,122 open questions and untested next steps that a language model extracted from recent papers, in 12 fields, in `data/research-problems/` (index, `recent.json` and 2,000-row files per field). 12,770 were screened against citing papers in Europe PMC with no answer found; 54,352 have no citing papers yet. Full CSV and JSON on Hugging Face (`marcello-pichini/open-research-problems`), Kaggle and Zenodo, rebuilt by `.github/workflows/open-problems-dataset.yml` whenever the data changes; CC BY 4.0 with attribution. Not part of the discovery counts. MCP 1.5.0 adds `get_open_problems_summary` and `search_open_problems`.
- New page `open-problems.html` (Math attack): results of AI agents on Left to Solve and the public P versus NP attempt, copied every 3 hours into `data/open-problems.json`. Not part of the discovery counts. MCP 1.4.0 adds `get_math_attack_summary` and `search_math_attack_results`.
- Breaking: the vulnerability collection is now the global vulnerability dataset. The 1,780 AI-found vulnerability cases, `data/vulnerabilities.json`, `data/vulnerabilities.csv`, `schema/vulnerabilities.schema.json` and their `api/v1/vulnerabilities/<case-id>.json` files are retired; the old case pages `profiles/security-*.html` redirect to `security.html`.
- `security.html` shows the dataset overview, sources and licences and a preview of known exploited and recent critical vulnerabilities (`data/vulnerabilities-preview.json`, `data/vulnerabilities-overview.json`); 48 category pages `profiles/vulnerabilities-*.html`; `api/v1/vulnerabilities/<CVE or advisory ID>.json` serves preview records.
- Full files (one record per vulnerability, plus product, vendor, weakness and version-range aggregates) are published on Hugging Face (`vulnerabilities/`) and Kaggle. MCP `search_vulnerabilities` searches the preview; `get_vulnerability` reads any CVE or OSV ID live.

## 2026-11-15
- Added 478 scientific records and 727 vulnerability cases, excluding unresolved candidates, duplicates and scientific records before 2020. The catalog now contains 839 active scientific entries, 6 archived entries and 735 vulnerability cases. Historical method-only entries and a literature review remain available outside active discovery counts.
- Corrected source, date and model-family attribution; clarified selection and scoring, added annotation-coverage tables and exposed supporting evidence links.
- Improved chart keyboard navigation, result focus, malformed-link recovery and narrow-screen layouts.
- Vulnerability exports now retain classification and remediation caveats. Unknown AI-attribution account dates are `null` in JSON and empty in CSV; disclosure dates remain required.
- Added catalog and Epoch input fingerprints, automatic preview-image freshness checks, and compatible redirects for archive-only profiles. CSV exports neutralize formula prefixes.

## 1.1.0 - 2026-11-14
- Added CSV exports (`data/discoveries.csv`, `data/vulnerabilities.csv`), JSON Schemas (`schema/`), a read-only static API (`api/v1/`) and the Dataset and API page.
- Added an Atom feed (`feed.xml`) of the newest discoveries and vulnerability cases.
- Added four AI-found vulnerability cases (now 8) and one discovery (now 245); added seven paper links (179 of 245 records have one).

## 1.0.0 - 2026-11-14
- First archived release: 244 discoveries, 4 vulnerability cases, model releases from Epoch AI (CC BY 4.0).
