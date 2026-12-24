# Release readiness

HOLD for PR 25. Starting head 9402b63 failed two core cases. See PLANS.md and VALIDATION_EVIDENCE.md. Corrective commits require new GitHub checks and independent artifact review. Synthetic controls cannot establish physical grading accuracy.

The main-only Fly workflow requires both reusable suites before deployment and checks out github.sha. Confirm the main revision, volume backup and restore compatibility before release. Retain the previous image and volume snapshot. If a release regresses, revert the change through a tested PR and verify the deployed SHA and health. Never overwrite customer data as part of routine rollback.
