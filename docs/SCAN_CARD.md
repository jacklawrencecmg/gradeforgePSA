# Scan Card

Smart Capture sends the existing front file once to capture-check with scan=1. When a usable primary is available, the server inspects the rectified image from that request. The loop tries other reading directions on a copy when OCR lacks a known name, under a soft retry budget of 1.5 seconds. An individual Tesseract invocation can outlast that budget. The grading transforms and original photo do not change. Identity suggestions do not authorize a grade, a market price, or a credit reservation.

Smart check refines the initial candidates using the front, reverse and eligible close-ups. Candidate labels are checklist suggestions. The selected label is a hint. The final report retains independent identification checks and the existing history correction and economics flows. A material dispute requires confirmation. A visual-only match cannot authorize a price. The deployed image build includes English and Japanese OCR packages. Other configured languages require locally installed language packs. No external recognition API is called.

## Licensed references

Run python -m gradeforge.intelligence.references DATABASE CSV IMAGE_DIRECTORY offline and restart to reload the index. The CSV requires variant_id, side, source_url, rights, file and sha256. Use licensed only for authorized images. Matching alone cannot enable display. Only set the separate display_rights column to licensed with explicit permission for customer-facing thumbnails. No bundled references are approved for display. To withdraw display rights remove the corresponding thumbnail from ci_scan_thumbnails by variant and source. Preserve the provenance record.

The exact flat cosine index scans normalized 63-component DCT descriptors in blocks of 4096. It is a CPU baseline with linear memory and query time. A 0.90 retrieval cutoff and candidate tie-breaking are experimental. Neither establishes probability or replaces conflicting text. Perceptual hashes remain side-specific. This is not trained logo detection, CLIP or a calibrated sports-card model.

## Evaluation

Run python -m tests.benchmark_scan PATH/manifest.jsonl PATH/gradeforge.sqlite3 on a separate initialized evaluation copy. One JSON object per physical card contains physical_id, group, rights (licensed, consented or synthetic), variant_id (null for unknown), front and front_sha256, plus optional back and back_sha256. Paths are relative to the manifest. Keep rights records, physical identifiers and images outside source control. Use unique, independently verified physical cards disjoint from the index and deduplicate before evaluation.

Top one and top three use underlying checklist card IDs among all known cases. Exact printing counts automatic variant matches over all known cases. False identification counts errors among automatic identifications. Unknown abstention uses all unknowns and excludes runtime failures from successes. Empty denominators are null. Incremental reverse latency reuses front results and excludes upload time. Report each group and rights class separately. No authorized real-card benchmark is bundled.
