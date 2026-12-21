# Smart Analysis pilot

Fly selects Smart Analysis on fresh visits by explicit release decision.
This changes the starting workflow only. Paired physical validation remains outstanding.
Set `GRADEFORGE_SMART_DEFAULT=0` and redeploy to restore Comprehensive as the
starting workflow. Local unpaid sessions expose an opt-in beta.
Fly and metered deployments using environment settings require explicit
`GRADEFORGE_SMART_CAPTURE=1`. Restrict testing to an isolated deployment and test
entitlements. Disable with `GRADEFORGE_SMART_CAPTURE=0` and restart. Refresh clients.
No migration. Existing history uses the same report format.

## Evidence and boundaries

The 23 inputs remain authoritative in both modes. Native video pixels go into the
existing still canvas, separate from the overlay. The pilot compares mean-centered
scene patches against the previous capture before every automatic shutter. A
change is a transition hint, never proof of side or identity. Manual review remains
available. Backgrounding stops video. Resume uses the current tab only.

Saving is optional. The save button sends a snapshot of the selected photos
to the current worker for at most 15 minutes. Each owner can replace one
snapshot, up to 64 MiB, with a 128 MiB worker-wide limit. The tab stores
a random reference and routing and retry metadata in session storage. Restore
requires that reference, the original browser cookie and the same authenticated
session if logged in. No image bytes go into browser storage or the report
database during temporary save. Multipart parsing may spool temporary files.
A restart, worker change or expired session can prevent restoration. Discard
and successful submission request deletion. The expiry timer is the fallback.
Selections after a save require another save to update the snapshot.
Card form fields are not saved. An ambiguous retry should use the exact
same selection and details. A conflicting retry is rejected by the server.

The transient check accepts named slots, requires their parent views and runs
existing per-side inspection without writing evidence files. Changed corner, edge and lighting
photos refresh their side. Changed foundations or full-card close-ups refresh
both sides and OCR. A registered full-card close-up may supply text if the
original side was usable. New or conflicting matches require confirmation. Preview advice
is disposable. Final submission rechecks the complete inventory, including
cross-side duplicates, using existing authenticated reuse scopes and grading rules.
A final request has its own retry key. Preview requests never reserve credits.
A final partial condition report can count under existing metering when both
sides have measured characteristics. Changed evidence is a new request after
submission. An ambiguous network failure should be retried unchanged.

Priorities are heuristics. Invalid outlines and unusable primaries come first,
then glare or difficult finishes, possible localized findings and remaining
inspection gaps. A suggested view is never marked verified just because supplied.
Smart can request one supplemental reverse lighting exposure using the existing
back_light channel. Switching modes retains a supplied exposure. The 23 original
positions and Comprehensive requirements remain unchanged.

Smart checks eleven regions per face plus primary usability and lighting.
Both sides require distinct registered lighting, adequate primary sharpness,
limited skew, measurable centering, full perimeter measurements, assessed
border and relief. Outline-only regions cannot clear the check. The confidence
coverage contribution is bounded by the weaker side's measured region fraction,
optical quality and strongest lighting agreement. The score remains uncalibrated.
The existing confidence threshold, independent core checks and final grade rules
remain in force. Even full evidence does not imply that a single grade exists.
Repeated optical candidates are anchored to the highest-quality verified view.
Ambiguous matches do not corroborate either candidate and never add deductions. Do not recommend this mode as a
replacement for comprehensive grading. Capture timing, real lens behavior,
optical false positives and paired grading performance remain unverified.

## Paired validation

Run `python -m tests.benchmark_smart` on the generated fixture. This isolates
photo processing without OCR, serialization, networking or human capture.
The selection loop stops on a required retake or unavailable view. A local synthetic run selected front, back and a lighting exposure for each side.
The standard 23-view case lacks reverse lighting. A third arm includes the same
supplemental reverse exposure for comparison. Timings are illustrative CPU
observations under variable load. No human speed or accuracy can be inferred.
A separate browser regression exercises an intentionally offset synthetic design
with five exposures. Its centering ceilings coincide at 6. This tests deterministic
rule application and provides no professional label.

Before any default change, collect consented independent physical card pairs,
randomize order within device and lighting conditions, and freeze engine versions.
Stratify separately by paper, Chrome, refractor, Prizm, holographic, textured,
vintage, borderless and specialty stock. Record attempts, interactions, elapsed
capture and processing, requests for more photos and technical failures.
Count abstentions as misses for exact and within-one accuracy among all verified
numeric outcomes. Also report paired numeric coverage and agreement, grade
direction and false tens among predicted tens. Use blinded localized defect
labels for recall and precision. Exclude unverified labels from accuracy.
Require one-sided 95% paired lower confidence bounds (resampling physical
cards within each stratum) above minus two percentage points for exact accuracy,
within-one accuracy, coverage and significant-defect recall. Require the upper
bound on increased false tens below one point. Missing denominators, inadequate
power or any stratum failing a gate block rollout. Investigate every lost photo,
unsupported projection or duplicate charge. No probability calibration claim
is possible from internal evidence scores.

## Pilot diagnostics

When the selector is available, the client supplies optional integer counters
on final submission. These describe wall time from first tracked interaction
to submission (including idle time), trusted control clicks and prompts shown
(including repeats). Counters span mode switches until the photos are cleared.
Treat them as untrusted session proxies. They do not measure hand movements,
camera-only duration or abandonment. They have no effect on request identity,
billing or grading. No event contents or image metadata are included.

The earlier pilot's three-photo timings are superseded by the current
reverse-light assessment. Rerun the benchmark for current timing and coverage.

## Measurement reuse

The two primary checks can run concurrently within the two-worker preview
pool. Extra lighting and macro views retain their existing concurrency limits.
A per-process 32-entry cache can reuse complete corner or edge detector output
for 120 seconds. Keys include the browser and account session, side, original
digest, mask, rectified and aligned pixels, detector, border inputs, scale,
version and edge exclusions. Entries hold pre-review numeric observations
and detector findings. No crops, grades or customer corrections are reused.
Expired entries are inaccessible and evicted on the next lookup. Changed
geometry, light or source bytes invalidate affected results. Rebuild surface
inspection, identification, profile interpretation, evidence crops, integrity,
confidence and the grade for every final request. The execution ledger exposes
reuse. A detector cache hit is not independent corroboration.

## Running the physical holdout comparison

Run `python -m tests.paired_smart /private/path/pairs.json` outside production.
Supply a JSON array of independently reviewed pairs. Never include raw photos,
contact information, report identifiers or certificate numbers. The CLI cannot
verify consent, professional labels or physical identity on its own. Verify
these externally and use a unique opaque physical_id per card.

Each record requires authorized true, partition "holdout", synthetic false,
a material from MATERIALS in tests/paired_smart.py, and smart and comprehensive
objects. Provide actual and card_match_verified true only for independently
verified grades. Use blind_review true and significant_defects as a list of
localized review IDs only with a completed blind review. Each arm then needs
detected IDs from that same adjudication, including distinct false positives.
For each arm provide outcome, numeric grade or null, photos, clicks,
capture_seconds, processing_seconds and a boolean additional_requested.
Use identical recording conventions including wait time for checks.

The evaluator returns per-material denominators and 2,000 paired bootstrap
resamples. Undefined or degenerate bounds cannot pass. Agreement is conditioned
on both arms producing a grade. Misses include abstentions for exact and
within-one metrics. Prediction direction is counted over verified labels.
Review sample power and device-specific results separately. The tool never
enables production. No empirical grade probability calibration is inferred.

### Selective reanalysis boundaries

Measured centering can survive a lighting or close-up replacement when the same
session supplies identical rectified pixels on the same side. Differential
surface comparisons additionally depend on the ordered registered exposures,
validity masks, registration metadata, scale and border exclusion mask.
An interrupted detector or empty comparison inventory cannot seed reuse.
Only pre-review measurements use this short-lived worker cache. The pipeline
rebuilds evidence crops, cross-view assessment, grade support and confidence
for the current submission. A cold worker or expired entry reruns detection.
