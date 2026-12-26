# Dataset distribution

After a successful deployment of the current `main` snapshot, **Publish datasets** synchronizes the existing collections on Zenodo, Hugging Face and Kaggle:

- Scientific discoveries
- Model releases and progress
- Math Attack status metadata
- Open research questions
- AI Safety evidence
- Global vulnerabilities

Each destination uses the exact verified deployment commit. A failed or superseded deployment does not publish datasets. Payload checksums identify versions; unchanged payloads retain their existing versions. The workflow preserves existing collection identities and version history. Destination jobs run independently, so a failed upload remains visible without preventing other destinations from finishing.

The scientific catalog's GitHub archive also receives a new release when its data changes. Multiple changed snapshots on one day use a content suffix, allowing the existing Zenodo GitHub integration to archive each snapshot.

Global vulnerability files come from the `vuln-dataset-YYYY-MM-DD` release matching the site's overview date. The workflow verifies the release asset digests and retains the source notices and schema. Publishing that release also triggers synchronization, so files made available after the site deployment are picked up. An absent matching release is an error, rather than a reason to publish a different snapshot.

Zenodo drafts are checked before publication. Hugging Face files are verified at their resulting commit. Kaggle downloads are checked against the explicit ready version, because the default download can lag behind a new version. When Kaggle expands a gzip input, its downloaded contents must match the decompressed source bytes exactly; verification records that filename mapping. Existing licenses, source attribution and redistribution boundaries remain in force; independent benchmark components are not relabeled under the model dataset's license.

Manual destination workflows remain available for bounded recovery. `CATALOG_PUBLICATION_PAUSED=true` pauses publication; its normal value is `false`. The regular workflow follows deployments and does not depend on daily upload timers.
