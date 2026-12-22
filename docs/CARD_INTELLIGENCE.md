# GemGradeIQ card intelligence

The application installs the reviewed snapshot in gradeforge/intelligence/catalog.json into the configured SQLite store at startup. A release ID identifies an edition and a set. A checklist identity identifies the subject, number, subset and insert. An identity can have several documented printings. An empty printing detail means unknown. A vocabulary term, appearance or release-level option alone cannot establish an individual printing.

## Scope of 2026.12.18-3

The snapshot contains 1,103 identities across 22 releases and 17 brand/product combinations. Of these, 1,056 are linked to publisher checklists and 47 to secondary references. Among 1,128 variant rows, 49 have an explicit non-base parallel label. The 35 separate Topps Chrome odds entries cannot certify a player's printing. The recognition vocabulary is broader than checklist coverage. No reference fingerprints or licensed completed sales are bundled. The common-number Bowman image variations require review when evidence is ambiguous.

## Review and import

Use authorized local sources and Python with the repository requirements. For PDF extraction install Poppler's pdftotext. Source files are operator inputs, kept outside the application image. Rebuild a proposed manifest separately, for example

    python -m gradeforge.intelligence.importer gradeforge/intelligence/catalog.json --pdf-dir /path/to/reviewed/files --output /tmp/proposed.json > /tmp/catalog-report.json

Use the filenames listed by the manifest source keys. The adapter reads chrome.pdf, odds.pdf, bowman.pdf, inception.pdf, sw.pdf and the English Bandai HTML file onepiece. It checks the pinned SHA-256 before parsing. Review changes in layout, source rights, year, product, subset, player, number and printing evidence. Update the digest and date only after verifying the source. For a changed snapshot assign a new version before installation. Changes to the curated reference entries require manual review. Do not infer print runs from pack odds. Sources outside these adapters require manual mapping. The legacy Catalog API in catalog_ingest.py is a separate staging store and does not publish data automatically.

    python -m gradeforge.intelligence.importer /tmp/proposed.json --database /tmp/staging.sqlite > /tmp/coverage.json
    python -m pytest tests -q

Repeat the import on staging to check idempotence. Changed content under an existing version is rejected. Conflicts abort the transaction. Resolve conflicting rows against source evidence and rerun. Each changed snapshot installs under its own version, so budget for growth. Promote the reviewed file through a PR. Production selects the bundled version on process startup. GET /api/card/catalog reports the active dataset and provider status. POST /api/card/search accepts a JSON object containing text.

## Interpretation and operational safeguards

Local OCR uses up to two workers with a process-wide semaphore. Identification time in processing measures the remaining wait and ranking after side analysis. Errors and absent OCR remain distinguishable from negative evidence. Field scores are uncalibrated. The photo-quality measure uses the grading evidence breakdown. Profile prompts retain supported physical findings, with confirmed and rejected reviews taking priority. Collect independently labeled real examples before interpreting accuracy or changing grade thresholds.

Active eBay Browse results require operator credentials and explicit enablement. Browse requests use US fixed-price results. The range is the minimum and maximum matched asking price in USD, excluding shipping. Title filtering can miss legitimate listings and cannot independently authenticate a seller's description. No fair-value estimate follows from active offers. The optional TCGplayer adapter requires an authorized client with an offers method returning title, active status, URL, currency and price. No provider key is shipped.

Rotate potentially exposed credentials and setup material, audit previous access and arrange coordinated history remediation before wider release. Removing files from the branch does not remove their prior versions. With paywall disabled the existing history reads are shared. Editor capability cookies guard anonymous identity edits only. Resolve read-access policy before processing customer data. Avoid copying private databases, log contents or customer photos into evidence.

## Release and recovery

Back up each volume with a consistent SQLite backup and verify a test restore. Use the existing main deployment workflow after review and green checks. Verify health, catalog version, an ambiguous search, a synthetic report, a correction, its PDF and previous history. If the release fails, restore the prior application code through the same reviewed workflow while retaining the private-file exclusions and logging safeguards. The added tables can remain. Preserve customer writes since the backup. Use a separate restore and reconciliation if data repair is necessary.

### Catalog 2026.12.22-1

71 additional MTGJSON releases bring the totals to 32,950 identities, 55,750 variants, 144 releases and 163 sources. Paired faces require consistent printing metadata. The two names represent a single checklist identity. No additional sports coverage is implied. Search uses a lazy prefix index to narrow candidates before applying the existing filters. Rebuild from the versioned manifest using the existing catalog migration on startup.
