# AI Safety pilot

The [dashboard](../ai-safety.html) summarizes a curated selection. The sample does not estimate population risks, incident rates or worldwide publication trends. General science counts and reports use a separate corpus.

## Download and cite

[Source JSON](../data/ai-safety.json) · [CSV](../data/ai-safety.csv) · [JSON Schema](../schema/ai-safety.schema.json) · [API index](../api/v1/ai-safety/index.json) · [Full claim rows](../api/v1/ai-safety/claims.json).

The static API index lists root-relative paths, byte counts, SHA-256 digests and active totals. The snapshot identifier hashes the exact source JSON bytes. The CSV repeats parent fields, leaves null values blank and encodes related IDs as a JSON array. Include the snapshot identifier, claim ID and revision when citing a row. Cite the primary study for scientific results and credit AI Science Tracker with a link to the dashboard for the selection and classifications. CC BY 4.0 covers original catalog text. Source publications retain their own rights.

MCP clients can use `search_ai_safety` and pass a returned `claim_id` to `get_ai_safety_claim`. The tool response includes the source snapshot ID and a citation link for that revision in the current export. [Connection and examples](https://github.com/marcello-pichini/ai-science-tracker/blob/main/mcp/README.md).

## Reading the flat exports

Export version 1.1.0 adds three columns to the CSV and API claim rows. The nested source JSON keeps schema 1.0.0. For exact reproduction, save the file digest from the API index alongside the source snapshot ID.

- `value_kind` distinguishes an `estimate`, an `approximate_upper_bound` (at most about the stated value), an `exclusive_upper_bound` (strictly below it) and a `narrative` finding with no single encoded value. Narrative statements may report multiple group estimates, thresholds or test statistics. A blank numeric field never means zero.
- `unit_code` is one of `percent_correct`, `percentage_point_difference`, `relative_percent`, `adjusted_percentage_point_difference`, `normalized_score_difference`, `human_minutes` or `percent_of_cases`. It is null for narrative findings. The original `unit` remains available. A percentage correct describes accuracy in a condition. A percentage point difference compares conditions. An adjusted contrast can differ from the arithmetic difference between the two raw group means.
- `finding_url` links to the active finding on the dashboard. Inactive rows have no dashboard link.

For example, filter for `value_kind=estimate` before selecting point estimates. Check the comparison, outcome and experiment ID before comparing values. A relative change in time and a relative change in exam score measure different outcomes.

## Units and inclusion

Select primary empirical studies with a specific comparison or reference, an identifiable outcome and material implications for capability, human reliance or mitigation. Include null and adverse results. Restrict sensitive fields to non-operational evidence. Keep statements bounded by the cited version. Check the article or original preprint, table or section, comparator, direction, units, authorship and relevant corrections before admission. Reject duplicate results and unresolved discrepancies.

- A paper ID groups versions of the same work. Match DOI and preprint aliases, authors and title before creating an ID. The publication date refers to the cited version. A year alone indicates that the full date is unavailable. The version label can preserve a known month. The related URL identifies a correction or a follow-up. Becker links to the same team's later design update.
- An experiment ID groups outcomes sharing a design. The setting describes the evidence available, from a benchmark to controlled human use or field data. Editorial support is separate. A direct result appears in the cited source. A derived result needs an explicit calculation with the source values and denominator. Evaluator refers to the system or intervention under test. External evaluation alone does not establish replication.
- A claim ID identifies one result for one comparison and outcome. Percent changes are relative to the stated control. Percentage thresholds are bounds, not point estimates. Null values denote narrative results. The replication field records evidence documented in this collection. `not_established` leaves replication open. Link related claims explicitly and describe differences in the limitation.
- Keep IDs stable and increment revision on correction. Preserve dated source snapshots before updating them. Retain withdrawn or superseded rows with links to replacements in the export. Active totals omit them. Review the featured selection whenever a source changes. Bump the schema major version for incompatible changes.

## Reproduction and reports

Run `python3 scripts/ai_safety.py` from the repository root. The full site generator calls the same build. Use `python3 scripts/serve_site.py` for the navigable English preview. The English packaging step applies the same menu link across existing pages. The dashboard links to five research dossiers and a separate comparison of everyday decisions. Each dossier has a canonical URL. Open a study under any comparison to read the reported result, limitation and original source. Its finding link opens the relevant page of results even if the current filters exclude it.

Each finding has a stable fragment link on the dashboard. Its outcome, statement, limitation and primary source remain available without JavaScript. The dashboard loads the flat claim rows for filtering and study details. The first group of findings appears in full on the dashboard. Each remaining entry links to its result and source on the [static reference page](../ai-safety-evidence.html). When the export is unavailable, these links still work.

The charts count distinct experiments. Setting and topic shares use the experiments with the indicated finding type. The external evaluation chart divides external evaluations by all experiments of that type, including those with unknown evaluators. A shared experiment may appear under several types. The adverse outcome chart displays the six most frequent topics and uses all experiments with an adverse outcome as its denominator. The bars describe dataset coverage. They cannot estimate the incidence of harm or the effectiveness of a safeguard.

Select a chart row to open the corresponding results. Select it again to clear the filter. Choose a dossier to see its cited findings, then filter by topic or evaluator. The JSON download alongside the filters includes all matching rows across pages. Each row retains the source URL and claim ID. The full CSV and nested JSON remain available at the top of the dashboard.

The five dossiers cover [alignment](../ai-alignment-dossier.html), [deception and scheming](../ai-deception-dossier.html), [safeguards](../ai-safeguards-dossier.html), [interpretability and oversight](../ai-oversight-dossier.html) and [control and autonomy](../ai-control-dossier.html). The same finding can inform several questions. Count unique IDs across dossiers. A preprint date refers to the version linked in the row. Findings with an abstract as their source locator cover only comparisons described there.

Run `python3 scripts/ai_safety.py --period 2025-06` for monthly input. Use `2025-Q2` or `2025` for the quarter or year. Keep the source snapshot, digest and script revision with each edition. These windows use publication dates. Year-only dates contribute solely to annual results. Intake dates describe additions separately. Recompute each window from active IDs rather than summing smaller reports. Publish a synthesis only when distinct papers support it. Report late corrections against their original editions.

### Reading the Safety report

The [period table](../ai-safety.html#reports) uses the current dataset for both the current and preceding month, quarter and year. The cutoff is the earlier of the calendar end and the snapshot date. An earlier publication cohort can grow when older papers enter the dataset. These rows do not replace dated editions. The first publication date of the [everyday decisions dossier](../ai-safety-dossier.html) stays fixed. Its current selection also includes the training and feedback comparison, the no-reference group and the decision about what action to take.

The report compares active finding IDs and revision numbers with the [earlier release](https://github.com/marcello-pichini/ai-science-tracker/blob/5232f306ef1c8ee23b164a388642200b68be93d8/data/ai-safety.json). Two releases can share an intake date. A new ID counts as an addition even if its paper is older. An increase in the revision of an existing ID counts as a revision. The period command applies these comparisons within the selected publication cohort. The period cutoff describes calendar coverage, not the completeness of the literature. Neither count measures discoveries in the science catalog.
