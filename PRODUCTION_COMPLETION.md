# Production completion
Branch fix/p0-smart-scan-continuity, PR 32. Starting revision
a70a7dda1e3357cfa835bf539caa3ab2f8f3914e. Main and live baseline
025616fd86d5392dfde43fa8bba3edfc8158e3ed. Use git rev-parse HEAD
for the current checkout and the release workflow for its deployed SHA.

## Inspection
PR 32 repairs dynamic slot bindings, anchor reset and bounded rejection
retries. Remaining defects include a stalled playback promise or frozen
video clock without recovery, and missing comparison with the front during
reverse preflight. The missing-back branch bypasses front recommendations.
Target shared camera and scan controller tests before release. Keep
manual uploads and the same grading endpoint. No release approval based
on the earlier PR's tests.

## Implementation checkpoint
21a7520 fixes grade limitation explanations. Three defects reproduced, 18
focused checks passed. 5f5d427 compares uploaded originals using existing
duplicate checks plus bounded rectified artwork agreement. Six synthetic
API calls cover identical, rotated, changed-pose, distinct panel, omitted
reference and invalid reference cases. 013243f shares reference selection,
draws the tracked quadrilateral on the preview only and releases stalled
streams. Four new browser controls initially failed on stalled playback,
frozen clocks, missing reverse reference and a similar reverse panel.
After correction eight tracking/continuity cases passed, including three
existing overlay cases with added geometry checks. Thirteen camera checks
and three progression cases also passed during development. Counts overlap.

Front-first recommendations use the existing preview only with candidate
or product cues. Unknown cards can proceed directly to the reverse.
No user confirmation is inferred. Preserve manual finish and require
current whole-session readiness for automatic submission. One flip is
not guaranteed. No production dependencies, routes or reports were removed.
Shared reference resolution replaces the duplicate slot mapping.

Next verify PR checks, then the exact merged tree. Audit JUnit, perimeter,
defect and completion artifacts from PR 32 and Deploy GemGradeIQ to Fly.io.
Check /api/health and compare live assets. Roll back through a reviewed
merge revert and the gated deployment workflow. Do not revert data.

## Open validation
Independent 300-card evaluation, exact licensed artwork and original Adams
photos remain unavailable. Identity and grade accuracy, physical precision,
retakes and completion time in real use have not been established.
Test rear cameras on iPhone Safari and Android Chrome with a flat card.
Hold for automatic capture, follow lighting cues, present the same face
once then the reverse. Interrupt and resume, confirm retained photos,
one final request, correct report and one entitlement at most. Repeat
with a reflective card and stand. Never count simulated streams as hardware.

## Registration recovery checkpoint
At c027b73 a synthetic 24-photo submission verified 24 originals on the
first pass and seven on repeat. Seventeen close-ups hit KeyError because
the transform cache discarded independent landmark validation. Revision
8609042 preserves that metadata, rejects failed witnesses from reuse and
reruns local perimeter checks. Three targeted tests passed in 15.96 seconds
(tests/test_macro_witness_reuse.py and the scoped alignment test in
tests/test_photo_recovery.py). No thresholds changed. Next verify all
seven multipart sizes and repeated 24-photo recovery, then inspect the
new PR artifacts before release. Physical device and labeled card
validation remain outstanding.

## Deployed checkpoint 96b7c352606b615ceadf8cecfcea641863417bd3
PR 32 head d93e42f5407696fc9231709c5bebd79286ac20a5 and merge tree matched.
Workflow 53312504317 reported both machines healthy. Production health
matched revision, six assets matched, simulated automatic capture worked
on /app and /calculator. Synthetic guest analysis recovered the identical
partial report (18 characteristics). No live paid or hardware verification.

|Control|Baseline|Target|Measured|Status|
|---|---|---|---|---|
|Repeated synthetic 24 photos|7 verified on repeat|24|24 twice|Pass|
|Saved results, seven synthetic sizes|17 close-up errors on repeat|Identical recovery|7/7, all originals verified|Pass|
|Coverage and numerical grade|11/31 reported physical case|85% Smart coverage|18–22/31 synthetic, zero projections across seven|Physical case unvalidated|
|Comprehensive time|30 s target|30 s median|52.08 s cold, 23.61 s repeat|Cold over target|
|Perimeter|160 required|Existing thresholds|160, zero false decisions or exceptions, mean/p95/max 0.0253/0.0572/0.1037 mm|Pass|
|JUnit|All required|Zero failures|1548 PR and 1540 release executions|Pass|
|Physical camera, identification, defect accuracy and grade calibration|Originals unavailable|300 labeled physical cards and device trials|0 independently evaluated here|Blocked|

Diff adds 498 and removes 40 lines across 16 files. No dependency or route
retirement. Next profile the cold 24-photo case and trace remaining
unassessed characteristics. Roll back via a reviewed revert through the
same gated workflow if needed. Audit files accompany the workspace release.

## Comprehensive analysis follow-up

Based on deployed main 96b7c35. The wall-clock front-side profile of the
24-photo control spent 15.8 seconds in nearest-neighbor descriptor matching,
8.3 seconds extracting descriptors and 4.3 seconds in direct descriptor
matching. Fixed-transform validation and refinement requested identical
SIFT correspondences for the same image pair. The pipeline now computes them
once per pair and enhancement mode within the current operation. Each proposed
transform still gets its own geometric verification. Refinement retains its
disjoint holdout and local perimeter checks. No matches survive the operation.

The baseline 24-photo control assessed 22/31 characteristics. Both faces
still required review for gloss, staining, print defects and print lines.
Eye appeal requires grader judgment. The grading decision had sufficient
evidence for a ceiling of 10 and abstained without a validated outcome model.
Physical camera testing, authorized card validation and live billing verification
remain open. The issue tracker and the workflow artifacts are the release record.
