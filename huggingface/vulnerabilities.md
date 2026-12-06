---
pretty_name: Global Vulnerability Dataset
license: other
language:
- en
tags:
- cybersecurity
- vulnerabilities
- cve
configs:
- config_name: vulnerabilities
  default: true
  data_files:
  - split: train
    path: vulnerabilities_global.jsonl.gz
---

# Global Vulnerability Dataset

A dataset of public CVE records and security advisories maintained by
[AI Science Tracker](https://aisciencetracker.org/). The
[vulnerability dashboard](https://aisciencetracker.org/security.html)
shows an overview and a preview of the current snapshot.

The main JSON Lines file holds vulnerability records. Separate files contain
product, version, vendor, weakness and category indexes, lifecycle data and
malicious package advisories. See [build_report.json](build_report.json)
for counts, source dates and snapshot coverage.

Each source retains its own terms and attribution. AI Science Tracker's derived
fields are CC BY 4.0. See [source notices](https://huggingface.co/datasets/marcello-pichini/global-vulnerability-dataset/blob/main/SOURCE-NOTICES.md),
[reuse terms](https://github.com/marcello-pichini/ai-science-tracker/blob/main/docs/vulnerability-sources.md) and the [field reference](https://github.com/marcello-pichini/ai-science-tracker/blob/main/docs/vulnerability-global-schema.md).
This product uses NVD data and is not endorsed or certified by the NVD.
