# Execution status
2026-12-23: PR25 head 0709900 verified; merge SHA d5e4ca9cebf6796460cf3b238a97f066dbe8a731 matches four targeted artifacts. Dent and CSV pass. Model and albedo fail. Commits 52d067f (research test isolation) and a5b7e40 (bounded ECC recovery) pushed; not verified. Next: inspect latest CI, add recovery controls, verify registry lifecycle, audit all remaining requirements. No merge or deployment.

## PR 25 follow-up

Refreshed head 9402b63. Inspected six core JUnit shards and benchmark archives. See PLANS.md for open work and VALIDATION_EVIDENCE.md for measurements.
- 63d260d — optical metadata guards, witness routing test and Pillow L-mode byte reads. Local 25 optical/landmark cases and 13 identity cases passed.
- 5b0bd62 — reuse verified ECC pixels for directional back comparison, even after a same-light registration. Local 15 recovery cases passed. Preserve whole-outline requirements for perimeter evidence.
- Registry work separates synthetic rejection from isolated activation metadata contract checks. No fitted artifact or customer data is used in the positive activation fixture. Follow new CI before closing.
- 7fa62c3 — eight isolated activation and registry checks passed locally. Full training lifecycle running at checkpoint.

## Corrective pass after 13abe8d

The PR merge 06c4435 included head 13abe8d and base 06ba9a6. Core 51541242981 failed on permanent cohort reuse. Photo 51541242975 failed on mobile Card Economics rendering. Diagnostics, Pillow and baseline jobs passed.

- fba4cbe reused template descriptors within a single side. Independent moving-view and transform checks remain mandatory.
- eba6a32 isolated the second evaluation from permanently reserved cards. A repeated evaluation on the used cohort must fail.
- 8e5fa9b narrowed the economics response after authorization and historical publication checks and avoided redundant serialization.

50e4d70 failed perimeter validation. Corrective pass separates proposal and witness lookup and fails closed on handled registration exceptions. Do not deploy 50e4d70.

## Smart evidence follow-up from a03c6c8
Verified a mismatch between the label for primary photograph visibility and the combined surface measurement. Individual condition cells read a null score. Front close-ups were excluded from the full-frame reverse lighting fallback. Extended that fallback to both sides under the existing independent registration and lighting tests. Count each original once. Surface limitations and unmatched photographs now have separate feedback.

8f660de passed 21 GitHub checks with 1,289 reported test executions. Follow-up work preserves joint border readings on the reference view and links limited photo screens to the nine human-review questions. New revisions need fresh CI.

Centering c37952d retains individual axes and reports the available answers per characteristic. Lighting changes sample guide interiors, support capability-based camera controls, and compare illumination on unclipped registered pixels in the existing lighting stack. Relative brightness direction is an estimate in image coordinates. It is not a calibrated light-source position.

Extracted shared photo controls, styles and preview lifecycle. The calculator keeps manual border measurement and validates only the front. Fixed contrast sampling aliasing on regular artwork in the shared preview.

Added rectangular alignment markers and axis guides, robust scanline slope estimates, rotation and perspective feedback and orientation-aware camera and upload validation. Smart identity dimensions are returned only for unambiguous results.

Scan Card: traced missing single-front recognition to the two-photo scheduling requirement. Added front preflight recognition, direction retries, licensed candidate retrieval and a rights-aware evaluation runner.

## Engine 4 integration

Recovery, recognition, capture and reporting changes c3a9f0e through 4e3f6e2. See ENGINE_4.md.

## Master 5.0

See [implementation register and execution journal](MASTER_5.md). Local controls through 7d8a5c2 do not authorize deployment. Production incident data, locked storage verification, independent physical validation and Fly credentials remain unavailable.

## Follow-up to merged PR 25, 2026-12-29

Production health and main matched 10a7896 (deploy run 52403124057) before this follow-up. The previous storage provisioning assessment is historical. Confirm retention via authorized operational checks. Follow-up CI and deployment remain unverified at this checkpoint. See docs/MASTER_5.md for scope and controls.

### P0 follow-up on c0f3bcd — centering and surface readiness

A partial border disagreement could disappear before the full-view decision. Keep every eligible signed interval and expose only consistent axes for review. Partial axes cannot support a full assessment. Malformed surface counts now flag interrupted processing without requesting a repeat exposure. Two centering and seven readiness controls failed before correction. Local runs passed 122 tests during development, 41 focused tests and a separate pipeline control with overlapping suites. See test_recovery_orientation and test_director_gaps. CI pending at submission. No additional physical-card accuracy, grade availability or production claim. The original incident remains unavailable.

### P0 report delivery follow-up to c0f3bcd

Diagnostics 52564075659 timed out three times. Run 52565107020 showed recovery on the same revision. A two-photo job logged 3.575 seconds of pipeline time and a saved partial report roughly nine minutes after progress started. Attribution to the reported request and the exact remote delay remain unconfirmed. Redundant rollout 52564608790 was cancelled.

Local reproduction found synchronous storage on the event loop and 21 overlapping aborted preflights. Move persistence to workers, reuse separate role clients within an operation, preserve every object verification, bound concurrent capture checks and progress polling. Timed-out reports have an owner-checked read-only retrieval path. No change to grading criteria. Local focused run passed 5 tests including 390 and 1440 pixel gateway recovery. Integrated run passed 25 and failed 3. Repeat after preflight bound passed 6 and failed 3. Both 24-photo cases exceeded deadlines and the next browser context failed. One overlapping run measured 229.261 seconds in grading. Keep these failures visible pending exact-revision CI. Physical device, live transaction and actual remote storage latency remain unverified.
