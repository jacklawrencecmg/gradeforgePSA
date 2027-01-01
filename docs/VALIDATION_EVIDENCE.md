# Validation evidence
Head 0709900; merge d5e4ca9. Targeted artifacts 17633500681 CSV pass, 17632756872 dent pass (reversal 0.8957215), 17632671981 albedo fail, 17632427473 model fail. Perimeter artifact 17634010118 independently parsed: 160 unique scenarios, zero FA/FR, 1970 coordinate samples, mean 0.0253099097 mm, P95 0.0578286164 mm, max 0.1036919653 mm, no accepted missing errors. Summary zero exceptions. Defect artifact 17633396308 summary 16 scenarios zero FP/FN/exceptions; synthetic only. Precision artifact 17632353747 23-photo run 2 baseline 9.1089s candidate 23.9505s; performance unresolved. Pillow artifact 17632512531 ZIP contains wheel and patch; runtime security not independently verified.

## PR 25 at 9402b63

GitHub commit API lists 06ba9a6 and 9402b63 as parents of 55a5aa79f77886c09aa49a83cea836956ba08145. All six core checkout files and candidate.sha match this merge. PR head and execution SHA differ by design.

Independently checked 42 available ZIPs from the two workflow batches and original dent diagnostic. SHA-256, size, ZIP CRC and JSONL parsing passed. Run python -m scripts.audit_ci_evidence with downloaded GitHub artifact list JSON paths and adjacent ID.zip files. JUnit counts below are test executions and may overlap between jobs.

- Tests 51494027628 — 1,041 cases, 1,039 passed, two failures, no errors or skips. See R1 and R2 in PLANS.md.
- Photo 51494027669 — 219 passing XML cases. Perimeter 160 unique, 112 positive, 48 negative, no exceptions, false accepts or false rejects. 1,970 coordinate samples, mean 0.02526 mm, p95 0.05724 mm, max 0.10369 mm. Synthetic fixtures only.
- Diagnostics 51494027641 — eight passing cases. Pillow workflow 51494027646 passed.
- Precision 51494027648 — three runs per count. 23-photo median/p95 33.848/33.921 s vs baseline 6732127 at 9.986/10.052 s. 13-photo 12.808/12.848 s vs 5.481/5.532 s. These small samples do not establish production tail latency.
- Single submissions took 0.842/29.356/31.350 s for 2/23/24 photos. Only 24 supplied directional reverse lighting and cleared the two unresolved back characteristics. No numerical grades. The 24-view clean control has equal ceilings of ten, which require a validated prediction for a numerical ten.

## Follow-up after 13abe8d

Six XML shards totaled 1,051 core executions with one failure. Photo upload XML showed 127/128 passed. The failing mobile calculator saw HTTP 200 at 5,013 ms from navigation but had not rendered the card. Dedicated diagnostics passed in isolation. Perimeter had 160/160 attempted, 0 false accepts, 0 false rejects, 0 exceptions, mean/p95/max 0.02526/0.05724/0.10369 mm. CI 23-photo timing was 45.04/45.23 s median/p95 across three trials before descriptor reuse.

Local corrective checks (overlapping selections, not cumulative totals): 52 registration and exposure checks, 52 precision/Smart controls, 18 Smart and privacy checks, one independent training lifecycle passed. A synthetic 23-photo run with a directional back close-up recovered both back signals, while unchanged illumination remained partial. No calibrated grade inferred. Two local comprehensive browser widths failed before final serialization changes, beginning with a 120-second analysis timeout. Retain original browser timeouts and require fresh CI.

## Correction after 50e4d70

Local Chromium 390 and 1440 saved-report journeys passed with the original assertions. Economics panel diagnostics ended at 1.45 and 1.82 seconds from navigation. Emulation only.

Run 51613886607 at merge ea02603 failed perimeter acceptance. Artifact 17779992483 recorded 112 false rejects and no coordinates. A strict proposal-feature lookup received a key intended for the optional landmark cache. The original summary missed 144 handled registration exceptions. The revised audit detects these in existing archives and the mandatory gate rejects even a negative control affected by a detector exception. No scenario or numerical tolerance changed. After separating the optional callback, 33 local low-contrast and landmark tests plus 14 perimeter gate tests passed. Fresh full CI is required.

## Smart lighting and evidence follow-up
Local synthetic pipeline controls from tests.test_smart_evidence_p0. One run per case, including fixture creation and concurrent browser workload on larger cases. These are not production latency percentiles. None established a point grade. The positive numerical browser control uses different, intentionally off-center artwork.

| Submitted | Verified | Assessed of 31 | Outcome | Seconds |
|---|---|---|---|---|
|2|2|18|partial|3.37|
|7 with two distinct directional close-ups|7|22|complete with limitations|14.87|
|7 with repeated extras|2|18|partial|4.01|
|13|13|20|partial|22.58|
|23|23|20|partial|63.74|
|24|24|22|complete with limitations|68.87|

Initial targeted Smart Capture, reverse exposure and calibration suites passed 45 cases. The duplicate control reproduces only the reported evidence count. No incident images or report JSON were available. The earlier a03c6c8 CI baseline had 1,286 passing cases and 160 perimeter scenarios with zero false accepts, rejects or exceptions. Repeat before release.

## Characteristic-level photo screening
Synthetic seven-view directional case on the follow-up to 8f660de produced 22 evaluated characteristics and nine separate review screens. Each side had an observed border stain detector count and independently registered comparisons for gloss variation, periodic bands and linear marks. These are limited signs. They cannot establish original gloss, rule out artwork staining or establish factory origin. Eye appeal uses the existing visible-finding summary. Human judgments are excluded from the completed count, confidence and grade inputs as before. No change to the point grade in this case.
Local targeted checks passed 15 distinct cases, including both Chromium viewport tests, seven-view positive and duplicate controls, and detector failure cases.
Centering follow-up. Retain one supported axis, check signed agreement before recovery and expose every available feature answer. Pipeline and Smart evidence tests passed 23 cases. The earlier pipeline and browser run passed 21 including both Smart viewports. Counts overlap.

Local lighting controls. Seven guided-camera, geometry and continuous capture tests passed. Four new controls passed for relative direction, insufficient overlap, global gain and offset, duplicate and distinct back lighting, and simulated browser hardware and regional illumination. No customer photographs used. These are synthetic and Chromium checks only.
The 44-case Smart, inspection and exposure suite passed. In the camera subset 12 passed and the simulated hardware test clicked during the new constraint timeout race. It passed after waiting for actual control re-enablement and preserving the hardware request assertions.

Front-only parity: 21 local centering and lifecycle checks passed. The first camera simulation stalled on patterned artwork. Dense interior contrast sampling retained the threshold and all seven camera, lighting and parity cases passed. Chromium simulated video and viewport sizes do not validate physical optics.

Alignment: 18 targeted Chromium and script tests passed. The initial oversized landscape case lost orientation guidance, now restored alongside distance feedback. The catalog test initially targeted a hidden tab and passed after opening Card Intelligence. Synthetic video is not physical validation.

Scan Card: 75 local identity and Smart Capture tests passed, 12 browser cases passed and three focused API/browser retests passed (two repeated). A synthetic front was identified at 2 of 4 rotations before and all 4 after. The independent synthetic runner rejected the wrong catalog version. On 2026.12.22-1 it ranked the three known text fixtures first and abstained on one unknown. These are software checks only.

## Engine 4 integration

Local runs reported 98 recovery, 71 recognition, 83 integrity and report, 25 capture and 3 speech, script and economics passes. Suites overlap. Two concurrent directional browser tests timed out. Require isolated rerun and fresh CI. See ENGINE_4.md for twelve synthetic measurements.

## Master 5.0

See [implementation register and execution journal](MASTER_5.md). Local controls through 7d8a5c2 do not authorize deployment. Production incident data, locked storage verification, independent physical validation and Fly credentials remain unavailable.

## Follow-up to merged PR 25, 2026-12-29

Production health and main matched 10a7896 (deploy run 52403124057) before this follow-up. The previous storage provisioning assessment is historical. Confirm retention via authorized operational checks. Follow-up CI and deployment remain unverified at this checkpoint. See docs/MASTER_5.md for scope and controls.

### P0 follow-up on c0f3bcd — centering and surface readiness

A partial border disagreement could disappear before the full-view decision. Keep every eligible signed interval and expose only consistent axes for review. Partial axes cannot support a full assessment. Malformed surface counts now flag interrupted processing without requesting a repeat exposure. Two centering and seven readiness controls failed before correction. Local runs passed 122 tests during development, 41 focused tests and a separate pipeline control with overlapping suites. See test_recovery_orientation and test_director_gaps. CI pending at submission. No additional physical-card accuracy, grade availability or production claim. The original incident remains unavailable.

### P0 report delivery follow-up to c0f3bcd

Diagnostics 52564075659 timed out three times. Run 52565107020 showed recovery on the same revision. A two-photo job logged 3.575 seconds of pipeline time and a saved partial report roughly nine minutes after progress started. Attribution to the reported request and the exact remote delay remain unconfirmed. Redundant rollout 52564608790 was cancelled.

Local reproduction found synchronous storage on the event loop and 21 overlapping aborted preflights. Move persistence to workers, reuse separate role clients within an operation, preserve every object verification, bound concurrent capture checks and progress polling. Timed-out reports have an owner-checked read-only retrieval path. No change to grading criteria. Local focused run passed 5 tests including 390 and 1440 pixel gateway recovery. Integrated run passed 25 and failed 3. Repeat after preflight bound passed 6 and failed 3. Both 24-photo cases exceeded deadlines and the next browser context failed. One overlapping run measured 229.261 seconds in grading. Keep these failures visible pending exact-revision CI. Physical device, live transaction and actual remote storage latency remain unverified.

### Full-card guide follow-up to fd6f507

The shared Analysis and Centering camera starts at 87% of the limiting span and uses the detected perimeter to accommodate the earlier 80% fit. Keep all four edges visible. No digital zoom, exposure changes or new delay. An additional 800 by 1000 synthetic scene tests green automatic capture with a card 870 pixels tall. The 17 selected Chromium cases passed together. The native portrait case intermittently returned no preview box in standalone testing, then passed four runs with failure logging. Physical autofocus, customer capture time and real-device success remain unverified. This implementation uses the current dynamic geometry rather than introducing PR 26's extra closer timer.

### PR 30 P0 recovery
At b05d871 the archived pytest logs in run 52831086683, shards 0 and 5,
showed missing orientation and preflight OCR calls. The targeted reader had
bypassed the scan provider. Both cases passed locally after reconnecting it
(7 tests including identity controls). Ten OCR/card controls passed separately.
The original Adams images and saved report were unavailable. The Mosaic
text fixture is synthetic and proves no real recognition accuracy.

c1a1c94 records nominal sampling estimates and optical transitions in ten
segments per edge and the two adjoining flanks per corner. Three synthetic
controls passed. This is not a calibrated apex radius or proof of damage.
faf46dd preserves measured geometry and separates reverse centering limits
from multiple flaw limits. Ten focused tests passed. b735c03 exposes
partial measurements without asserting clean condition, checked at 390 and
1440 px in Chromium. No activation of new grading models or thresholds.

The CSV evaluation previously discarded invalid rows and only reported
ceiling-based diagnostics. The projections block now scores only grades
released by the integrity gate. Availability includes all submitted rows
and a separate evaluated denominator. Errors exit nonzero. This CSV tool
does not establish independent physical identity or authorize a model.
Use the dataset registry's group and image split audits before evaluation.
Six focused validation tests passed including both new population controls.

## Smart Scan release candidate after 27ef7b4

Retain the shared camera on both pages. The free tool remains front-only.
Retain the upload fallback and precision containers for restricted browsers
and deliberate close-ups. All modes enter the same analysis form and the
existing request recovery and billing paths. Only an explicit guided start
opts into automatic finish. Require the current full inventory, both sides,
no pending request or further suggestion, visible page and affirmative
server readiness. A partial check cannot certify the opposite side.

Consolidated the model path in analyze.py and gem.py. One observation
pass feeds the model provider. The former second characteristic assembly
and experimental diagnostics pass were redundant. Three controls reproduced
the duplication, then 36 targeted checks passed. Keep saved reports and
existing public APIs. No modules, routes, dependencies or data were deleted.
Static and runtime coverage is insufficient to certify other removals.
Keep original JPEG stills through review and retain the shutter frame
as fallback. Camera capability reports do not establish physical accuracy.
Twenty-one scan state tests passed. Known stand obstructions constrain
readiness. Recognition of arbitrary stand shapes from images is unverified.

Synthetic local comparison using tests.benchmark_completion.measure,
b05d871 versus 02275af, one submission per count and concurrent processes.
These are observations, not medians or validation of real cards.

| Photos | Before s | After s | Assessed on both | Follow-up |
|---|---|---|---|---|
|2|5.212|1.794|18|front angle|
|4|16.699|16.486|18|front angle|
|7|27.029|28.651|18|front angle|
|8|46.701|43.893|18|front angle|
|13|84.124|76.777|20|reverse lighting|
|23|157.596|160.627|20|reverse lighting|
|24|146.744|166.133|22|none|

All originals were verified on this fixture. Neither revision issued
a grade in any case. At 24 views a 10 ceiling cannot prove a 10.
These timings miss the Smart and comprehensive targets and predate
the single-pass change. Do not infer scan duration, customer retakes,
PSA accuracy or physical device compatibility. The Adams incident cannot
be reproduced from the summary alone.

## Post-30 evidence follow-up
Base 5c8804e. Focused suite of 24 passed locally including a 320 px
Chromium report with conflicting years, dual-face finding ID collisions,
clipping validation, outline-only measurements and lighting retake selection.
An older report without inspection_profile triggered an exception during
the new browser check. The renderer now omits missing profile details.
Unverified product hints cannot authorize a template, a grade or a valuation.
Mosaic coverage uses text controls only. Physical card accuracy remains unknown.
