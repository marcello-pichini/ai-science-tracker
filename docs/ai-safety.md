# AI Safety pilot

The [dashboard](../ai-safety.html) summarizes a curated selection. The sample does not estimate population risks, incident rates or worldwide publication trends. General science counts and reports use a separate corpus.

## Download and cite

[Source JSON](../data/ai-safety.json) · [CSV](../data/ai-safety.csv) · [JSON Schema](../schema/ai-safety.schema.json) · [API index](../api/v1/ai-safety/index.json) · [Full claim rows](../api/v1/ai-safety/claims.json).

The static API index lists root-relative paths, byte counts, SHA-256 digests and active totals. The snapshot identifier hashes the exact source JSON bytes. The CSV repeats parent fields, leaves null values blank and encodes related IDs as a JSON array. Include the snapshot identifier, claim ID and revision when citing a row. Cite the primary study for scientific results and credit AI Science Tracker with a link to the dashboard for the selection and classifications. CC BY 4.0 covers original catalog text. Source publications retain their own rights.

## Units and inclusion

Select primary empirical studies with a specific comparison or reference, an identifiable outcome and material implications for capability, human reliance or mitigation. Include null and adverse results. Restrict sensitive fields to non-operational evidence. Keep statements bounded by the cited version. Check the article or original preprint, table or section, comparator, direction, units, authorship and relevant corrections before admission. Reject duplicate results and unresolved discrepancies.

- A paper ID groups versions of the same work. Match DOI and preprint aliases, authors and title before creating an ID. The publication date refers to the cited version. A year alone indicates unknown month and day. The related URL identifies a correction or a follow-up. Becker links to the same team's later design update.
- An experiment ID groups outcomes sharing a design. The setting describes the evidence available, from a benchmark to controlled human use or field data. Editorial support is separate. A direct result appears in the cited source. A derived result needs an explicit calculation with the source values and denominator. Evaluator refers to the system or intervention under test. External evaluation alone does not establish replication.
- A claim ID identifies one result for one comparison and outcome. Percent changes are relative to the stated control. Percentage thresholds are bounds, not point estimates. Null values denote narrative results. The replication field records evidence documented in this collection. `not_established` leaves replication open. Link related claims explicitly and describe differences in the limitation.
- Keep IDs stable and increment revision on correction. Preserve dated source snapshots before updating them. Retain withdrawn or superseded rows with links to replacements in the export. Active totals omit them. Review the featured selection whenever a source changes. Bump the schema major version for incompatible changes.

## Reproduction and reports

Run `python3 scripts/ai_safety.py` from the repository root. The full site generator calls the same build. Use `python3 scripts/serve_site.py` for the navigable English preview. The English packaging step applies the same menu link across existing pages. The dataset dashboard and the evidence dossier have distinct canonical URLs.

Run `python3 scripts/ai_safety.py --period 2025-06` for monthly input. Use `2025-Q2` or `2025` for the quarter or year. Keep the source snapshot, digest and script revision with each edition. These windows use publication dates. Year-only dates contribute solely to annual results. Intake dates describe additions separately. Recompute each window from active IDs rather than summing smaller reports. Publish a synthesis only when distinct papers support it. Report late corrections against their original editions.
