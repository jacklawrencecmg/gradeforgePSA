# Release readiness

HOLD for PR 25. Starting head 9402b63 failed two core cases. See PLANS.md and VALIDATION_EVIDENCE.md. Corrective commits require new GitHub checks and independent artifact review. Synthetic controls cannot establish physical grading accuracy.

The main-only Fly workflow requires both reusable suites before deployment and checks out github.sha. Confirm the main revision, volume backup and restore compatibility before release. Retain the previous image and volume snapshot. If a release regresses, revert the change through a tested PR and verify the deployed SHA and health. Never overwrite customer data as part of routine rollback.

The earlier a03c6c8 candidate passed 21 checks. This does not certify subsequent changes. Hold for fresh checks, original-incident validation and confirmation of production immutable storage and access. The observed live identity.js matched main at 06ba9a6, which is insufficient to attest the running backend.

The previous f5889ce merge candidate passed all 21 checks. Revalidate the combined centering and lighting changes on the new merge revision. Existing Fly storage prerequisites and physical device sign-off remain open.

Front-only uploader change requires fresh merge checks. Production health returned 0.12.1 before push. No release attempted.

Alignment candidate needs fresh CI and physical camera validation. No backend measurement, evidence acceptance or deployment thresholds changed.

Scan Card needs fresh CI and representative real card validation. Do not infer launch readiness from text fixtures.

## Engine 4 integration

Hold for fresh CI, scientific approval, immutable evidence infrastructure and mobile hardware verification. See ENGINE_4.md.

## Master 5.0

See [implementation register and execution journal](MASTER_5.md). Local controls through 7d8a5c2 do not authorize deployment. Production incident data, locked storage verification, independent physical validation and Fly credentials remain unavailable.

## Follow-up to merged PR 25, 2026-12-29

Production health and main matched 10a7896 (deploy run 52403124057) before this follow-up. The previous storage provisioning assessment is historical. Confirm retention via authorized operational checks. Follow-up CI and deployment remain unverified at this checkpoint. See docs/MASTER_5.md for scope and controls.
