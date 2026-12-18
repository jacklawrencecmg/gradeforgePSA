# GemGradeIQ evidence operations

## Recovery

The scheduled Verify Fly volume snapshots workflow checks all active gradeforge_data volumes daily. A manually triggered run can create a snapshot only when a completed snapshot less than 36 hours old is absent. Use the existing app-scoped Fly credential. The job never prints credentials, volume IDs or API responses. A Fly snapshot is provider-managed. It does not replace an independently encrypted, separately administered copy. Do not store customer backups in Git or GitHub artifacts.

For a recovery drill, create a separate private volume from the chosen snapshot, disable public access and outbound providers, and run SQLite integrity and foreign key checks. Verify ownership and asset counts on the restored volume and reconcile later writes before authorizing any switchover. Keep the original until verification and retention obligations are met. Preserve admin key and IP-salt custody separately. Rotate any credentials exposed through historical Git commits and revoke affected sessions following the operator's incident procedure.

For an application rollback, revert the release through a tested PR to the 0.8.0 code while retaining privacy protections. Earlier catalog rows are versioned. Never restore an older database over new submissions merely to revert code.

## Licensed sources

These imports run offline on trusted operator-provided files. Use a maintenance window and a private staging copy. Validate source licenses, variant labels and independent file hashes first. Test imports against a copy and keep backups. No public upload route imports commercial reference data.

Run `python -m gradeforge.intelligence.references DATABASE CSV IMAGES` against the catalog database. The CSV header is `variant_id,side,source_url,rights,file,sha256`. Use the exact current variant identifier, front or back, a stable HTTPS provenance URL without tokens, licensed rights, relative filename, and SHA-256 of the upright rectified reference image. Restart after a validated import to rebuild the in-memory index. Fingerprint similarity is supporting evidence only. Revalidate variant IDs when publishing new catalog versions.

Run `python -m gradeforge.intelligence.sales CATALOG SALES CSV PROVIDER SHA256` with a separate sales database named licensed_sales.sqlite3 in the private application data directory. The header is `transaction,variant_id,title,company,grade,sold_on,usd_cents,status`. Import licensed, completed, non-refunded sales with ISO dates and USD integer cents. For raw cards use raw and an empty grade. Use stable transaction identifiers and the exact current variant ID. Obtain the expected digest independently. The app retains a hashed transaction identifier, source digest and facts only. Use one authoritative feed per transaction and reconcile corrections offline. Active offers remain separate. The calculator accepts the median of up to 500 matching sales in 90 days by explicit user action. No confidence or expected return is inferred from a listing.

## Professional outcome validation

Run `python -m gradeforge.outcome_audit FILE.json`. Supply a JSON list of authorized outcome records with pseudonymous physical_card, photos (list of file hashes), partition (train, calibration or test), professionally_verified, frozen_before_submission, grader, actual, predicted (nullable), evidence_score, finish, era and card_type. Include all partitions for overlap checks. Validate provenance outside the script. Reported error rates are descriptive for measured examples only. Small groups are suppressed. Never treat the internal evidence score as an exact-grade probability.

## Photographs

The comprehensive flow retains the 13 required and 10 optional positions. The separate available-photos option requires a valid front and complete form details. It uses normal billing and validation. Registered geometry is reused only for the same guest, side, primary, rectified shape and exact close-up bytes within five minutes on the same worker. The cache is bounded to 256 entries. It contains no pixels. Slot checks, damage inspection, quality assessment and grading are repeated. Manual review of a suggested slot change is required before reanalysis.
