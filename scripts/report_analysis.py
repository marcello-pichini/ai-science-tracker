#!/usr/bin/env python3
"""Reproduce the aggregate tables in the AI Science Tracker reports.

Use the pinned files linked from the reports, not the rolling snapshot:

    python3 scripts/report_analysis.py medicine-biology NEW_SNAPSHOT.json
    python3 scripts/report_analysis.py publication-trends NEW_SNAPSHOT.json
    python3 scripts/report_analysis.py annual-2025 NEW_SNAPSHOT.json
    python3 scripts/report_analysis.py q3-2026 Q3_SNAPSHOT.json
    python3 scripts/report_analysis.py weekly-2026-12-05 NEW_SNAPSHOT.json

Only aggregates are emitted; no titles, summaries or individual records.
"""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

# data/discoveries.json at e894830f46, the commit the Q3 report links (was 59054eb8... before the rewrite).
Q3_SHA = "86bfdce1d90eae3034fcc73053a337b77a2354d599f4766de30dcdd1b8a9146e"
# Bytes of data/discoveries.json at 694f45962d, the commit these reports link
# (the 6 Dec 2026 history rewrite changed its bytes from a6ebd48b...; aggregates are identical).
LINKED_SHA = "4d2a32100cb69f86d901554613b7b673e416a4d8a018d2031d88bb928a0c790b"
EXPECTED_SHA = {"q3-2026": Q3_SHA, **dict.fromkeys(
    ("medicine-biology", "publication-trends", "annual-2025", "weekly-2026-12-05"), LINKED_SHA)}
PEER_REVIEWED = "Peer-reviewed paper"


def evidence(row, key):
    return row["evidence"][key]


def counts(rows, field):
    return dict(Counter(row[field] for row in rows))


def evidence_counts(rows, key):
    return dict(Counter(evidence(row, key) for row in rows))


def medicine_biology(rows):
    groups = {}
    for field in ("medicine", "biology"):
        field_rows = [row for row in rows if row["field"] == field]
        peer_reviewed = [row for row in field_rows if evidence(row, "publication_status") == PEER_REVIEWED]
        groups[field] = {
            "all_records": len(field_rows),
            "publication_status": evidence_counts(field_rows, "publication_status"),
            "test_type": evidence_counts(field_rows, "test_type"),
            "peer_reviewed_test_type": evidence_counts(peer_reviewed, "test_type"),
        }
    return groups


def publication_trends(rows):
    years = sorted({row["publication_date"][:4] for row in rows})
    by_publication_year = {}
    for year in years:
        year_rows = [row for row in rows if row["publication_date"].startswith(year)]
        by_publication_year[year] = {
            "records": len(year_rows),
            "publication_status": evidence_counts(year_rows, "publication_status"),
            "added_on_2026_11_22": sum(row["added_date"] == "2026-11-22" for row in year_rows),
        }
    return {
        "publication_years": by_publication_year,
        "publication_date_range": [min(row["publication_date"] for row in rows),
                                   max(row["publication_date"] for row in rows)],
        "intake_date_range": [min(row["added_date"] for row in rows), max(row["added_date"] for row in rows)],
        "top_intake_days": dict(Counter(row["added_date"] for row in rows).most_common(4)),
    }


def status_by_test(rows):
    return {
        status: evidence_counts(
            [row for row in rows if evidence(row, "publication_status") == status], "test_type")
        for status in sorted({evidence(row, "publication_status") for row in rows})
    }


def q3_2026(rows):
    quarter = [row for row in rows if "2026-07-01" <= row["publication_date"] <= "2026-09-30"]
    return {
        "records": len(quarter),
        "fields": counts(quarter, "field"),
        "publication_months": dict(Counter(row["publication_date"][:7] for row in quarter)),
        "publication_status": evidence_counts(quarter, "publication_status"),
        "test_type": evidence_counts(quarter, "test_type"),
        "publication_status_and_test_type": status_by_test(quarter),
        "intake_date_range": [min(row["added_date"] for row in quarter),
                              max(row["added_date"] for row in quarter)],
    }


def intake_report(rows, start, end):
    active = [row for row in rows if start <= row["added_date"] <= end]
    date_counts = counts(active, "added_date")
    return {
        "records": len(active),
        "fields": counts(active, "field"),
        "intake_days": date_counts,
        "source_days": counts(active, "publication_date"),
        "publication_status": evidence_counts(active, "publication_status"),
        "test_type": evidence_counts(active, "test_type"),
        "publication_status_and_test_type": status_by_test(active),
        "window": {"start": start, "end": end, "field": "added_date", "inclusive": True},
    }


def annual_2025(rows):
    years = {}
    for year in ("2024", "2025"):
        cohort = [row for row in rows if row["publication_date"].startswith(year + "-")]
        years[year] = {
            "records": len(cohort),
            "fields": counts(cohort, "field"),
            "publication_months": dict(Counter(row["publication_date"][:7] for row in cohort)),
            "publication_status": evidence_counts(cohort, "publication_status"),
            "test_type": evidence_counts(cohort, "test_type"),
            "publication_status_and_test_type": status_by_test(cohort),
            "intake_date_range": [min(row["added_date"] for row in cohort),
                                  max(row["added_date"] for row in cohort)],
            "added_on_2026_11_22": sum(row["added_date"] == "2026-11-22" for row in cohort),
        }
    return {"publication_years": years}


def main():
    analyze = {
        "medicine-biology": medicine_biology,
        "publication-trends": publication_trends,
        "q3-2026": q3_2026,
        "annual-2025": annual_2025,
        "weekly-2026-12-05": lambda rows: intake_report(rows, "2026-11-29", "2026-12-05"),
    }
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("report", choices=tuple(analyze))
    parser.add_argument("catalog", type=Path)
    args = parser.parse_args()
    raw = args.catalog.read_bytes()
    digest = sha256(raw).hexdigest()
    expected = EXPECTED_SHA[args.report]
    if digest != expected:
        parser.error(f"Wrong catalog snapshot: expected SHA-256 {expected}, found {digest}")
    rows = json.loads(raw)
    if len(rows) != len({row["id"] for row in rows}):
        parser.error("Catalog record IDs are not unique.")
    print(json.dumps({"snapshot_sha256": digest, "snapshot_records": len(rows),
                      "aggregate": analyze[args.report](rows)}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
