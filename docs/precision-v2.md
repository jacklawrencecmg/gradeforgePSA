# Precision v2 release notes

The existing analysis and photo routes remain authoritative. GET /api/precision/v2/registry describes the diagnostic definitions. Saved reports retain the precision snapshot and evidence counts. Older reports may have no snapshot. Never reconstruct a past prediction with the current model.

1. Preflight decoded dimensions and format before full image processing. Keep the original bytes. Color conversion and EXIF orientation apply to the inspection copy. Geometry is projected in image space. No physical dimensions are inferred.
2. Examine texture and projected boundaries separately from grade deductions. Inspect the per-view ledger for inapplicable, failed or insufficient entries. Multiple views of one check do not increase the number of distinct checks.
3. Group registered signals on one side with matching shape and polarity and at least 0.4 overlap by intersection over union against the anchor. Review the original before interpreting a repeat. Artwork can recur in every view. No recurrence count proves damage. Independently usable unregistered views remain separate.
4. Treat profile advice as context. Restrict local visual lookup to authorized reference assets. Keep calibrated directional-light maps separate from ordinary photos. Neither a confidence index nor a heatmap implies PSA accuracy.

## Outcome handling

Owner-only GET and POST /api/history/{aid}/psa-feedback and POST to its /withdraw endpoint manage voluntary reports. Archive the prediction separately from the mutable identification. Require independent documentation, certificate and physical-card review before trusting a label. The admin review endpoint records attestations and cannot perform external authentication of a certificate. Do not submit customer images to third parties. Use /api/admin/precision for aggregate monitoring. Review duplicate warnings before computing metrics. Never infer population accuracy from volunteer data alone.

Keep ordinal experiments offline. Freeze physical-card groups before splitting training, calibration and independent evaluation. Reject synthetic labels for hosted models. Require separate review of licensing, segment coverage, calibration, errors and holdout improvements before promotion. Retain the previous approved model artifact and dataset manifest.

## Release and recovery

Run pytest, the photo browser regressions and dependency audit. Run python -m tests.benchmark_precision --repeat 3 on each revision using the same harness, dependency versions and CPU limits. This Linux fixture uses one synthetic card with full sides, corners, close-ups and detail at 13 views, plus angles and edges at 23. Time covers analyze_card, excluding HTTP, initialization, PDF and storage. Process CPU excludes subprocesses. RSS is cumulative high water. Small sample tails are descriptive only. Leave GRADEFORGE_PARALLEL_MACROS off unless memory and throughput are verified for the target machine.

Verify a recent volume snapshot before deployment. Startup adds outcome tables and catalog indexes. Preserve the database, uploads and SQLite journals together. Smoke test version, registry, access guards and saved report lifecycle. If unhealthy, revert the release through a tested PR and the existing deployment workflow. Keep additive tables intact. For suspected corruption stop writes, preserve current data, restore a snapshot to an isolated volume, run SQLite integrity checks and reconcile newer writes before any authorized cutover. Do not overwrite a live volume from a stale backup.

### Repeat inspection and outcome validation

Unchanged masked pixel measurements can be reused within the same session for up to 120 seconds (64 entries). Inputs include detector version, view, native and aligned pixels and valid mask. Photographs are not cached here. Registration and downstream scoring are recomputed so replacement evidence can change the result.

Run `python -m gradeforge.ordinal private.json` offline with authorized, verified outcomes split by physical card into disjoint training, calibration and test groups. Freeze engine versions before splitting. The split conformal interval uses calibration absolute errors and reports held-out coverage and width at a nominal 90% target. This assumes exchangeability. Inspect input shift, unsupported bins and abstentions before interpreting results. No automatic model promotion or customer probability changes occur.
