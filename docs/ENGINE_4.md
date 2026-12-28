# Engine 4 integration register

PR 25 started this pass at bbf1f91. Main was 06ba9a6. The last successful main deployment workflow observed was 51113088588. Public health reported 0.12.1 without a revision. A workflow run cannot identify the active machine image. Future builds pass the checked SHA through Docker to health and compare it after deployment.

## Defects and implementation tracker

| Priority | Evidence and change | Status |
| --- | --- | --- |
| P0 | Original seven-photo incident lacks an authorized session report, originals and logs here. Synthetic repeats reproduce two verified exposures but different feature counts. | Production cause unresolved |
| P0 | Alternative centering and perimeter in a half-turned view could assign the opposite edge. c3a9f0e reconciles coordinates after independent registration. | Local rotation controls passed |
| P0 | Raw inspection advice outlived successful recovery. 984559a separates historical observations from the remaining action and distinguishes an unavailable model from missing photography. | Synthetic checks passed |
| P0 | Optical quality and geometry could appear strong while no surface defect measurement succeeded. Retain coverage separately and show reliability only for evaluated measurements. | Implemented, needs physical validation |
| P0 | Capture could request a good directional view again or multiple details before fixing a primary. cb7586c maps actual lighting roles and prioritizes unresolved evidence. | Control tests passed, browser gate required |
| P0 | Different recognition cues could disagree about a printing. d505f32 preserves ambiguity and attempts supported reference orientations. | Local controls passed, catalog coverage limited |
| P0 | No operational proof of locked evidence storage or physical accuracy signoff. | Hold release |
| P1 | Shared camera and centering preflight, structured reasons, temporary label restoration, finding evidence and optional speech, vibration and scenario expenses. | Implemented, hardware unverified |
| P1 | Full submissions exceed the 30 second target locally. | Profile representative hardware before capacity claims |
| P1 | Authorized reference images, mobile lighting observations, independently verified PSA returns and partitioned evaluation data are insufficient. | No production variation recognition, learned grade accuracy or holder classification claims |
| P2 | Quick and Precision profile rollout depends on validated Smart behavior. | Not enabled |

## Architecture and boundaries

Both pages use the guided camera. The free tool remains front only. The full-view decision checks the detected card width, perspective, glare and focus. Centering uses the existing 600 pixel minimum and additional side and perimeter checks. Analysis requires 900 pixels for fine detail. Neither preliminary acceptance nor a visible outline establishes independently registered relief evidence. The preview cache is scoped to the browser, account and session. Recompute final decisions. A temporary draft saves the customer's edited hint alongside original bytes under the same 15 minute owner restriction. Never use automatic matches as new OCR inputs.

The live director ranks rechecks by actionable slot. Its count is a current recommendation count, not a completion prediction. Full-view corrections come before dependent details. The report preserves raw checks, registration limits, verified roles and available evidence crops. A screening flag does not establish damage. Geometry does not establish internal structural integrity.

The local catalog audit found 55,750 entries including 52,002 Magic entries and no reference images. Checklist coverage is not visual verification. No licensed image corpus for comparing learned embedding models was supplied. No external sales data was verified in this pass.

Use the precision registry and per-report execution records for detector scope. In the seven-view synthetic exercise 22 of 31 characteristics were evaluated, with nine review-only characteristics. Human screens are not measured grades. Retain versioned standards and the existing gem numerical decision. A ceiling alone does not justify a projection. Neither measured reliability nor user-entered economics assumptions are calibrated probabilities. No model promotion, standards revision or accuracy threshold change is authorized by these controls.

## Release and rollback

Verify the exact merge parents, all mandatory jobs, artifact hashes, physical controls, approved immutable storage configuration and release approvals first. Verify Fly credentials, previous image digest and volume compatibility before deploying. On a regression hold traffic changes and redeploy the compatible previously verified image through the approved operational procedure. Verify health, revision, saved report access and upload flow. Never roll back evidence storage or delete locked data as a code rollback.

## Synthetic controls

One local run per cell via tests.test_smart_evidence_p0.submission with OpenCV set to one thread. Shared CPU during other tests. No physical or production inference. No numerical projection in these fixtures. Repeated two-view inputs are unchanged.

| Photos | Repeats | Verified | Assessed | Outcome | Next | Seconds |
|---|---|---|---|---|---|---|
| | 7 | False | 7 | 22 | complete_with_limitations | none | 14.89 | 
| | 7 | True | 2 | 18 | partial | angled_1 | 4.53 | 
| | 4 | False | 4 | 22 | complete_with_limitations | none | 11.534 | 
| | 4 | True | 2 | 18 | partial | angled_2 | 5.049 | 
| | 2 | False | 2 | 18 | partial | angled_1 | 3.232 | 
| | 2 | True | 2 | 18 | partial | angled_1 | 3.05 | 
| | 13 | False | 13 | 20 | partial | back_light_1 | 22.892 | 
| | 13 | True | 2 | 18 | partial | angled_2 | 5.349 | 
| | 23 | False | 23 | 20 | partial | back_light_1 | 60.721 | 
| | 23 | True | 2 | 18 | partial | angled_1 | 8.563 | 
| | 24 | False | 24 | 22 | complete_with_limitations | none | 45.86 | 
| | 24 | True | 2 | 18 | partial | angled_1 | 7.297 | 

Across this mixed set only, median 7.930 s, p95 52.547 s, maximum 60.721 s.
