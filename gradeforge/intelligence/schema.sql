CREATE TABLE IF NOT EXISTS ci_versions (
 version TEXT PRIMARY KEY, digest TEXT NOT NULL, installed REAL NOT NULL, schema_revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ci_sources (
 id TEXT PRIMARY KEY, url TEXT NOT NULL, digest TEXT NOT NULL, source_type TEXT NOT NULL,
 verified_on TEXT NOT NULL, UNIQUE(url,digest));
CREATE TABLE IF NOT EXISTS ci_manufacturers (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS ci_brands (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS ci_domains (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS ci_ownership (
 brand TEXT REFERENCES ci_brands, owner TEXT REFERENCES ci_manufacturers,
 from_year INTEGER, through_year INTEGER, source TEXT REFERENCES ci_sources, PRIMARY KEY(brand,owner,from_year));
CREATE TABLE IF NOT EXISTS ci_products (
 id TEXT PRIMARY KEY, brand TEXT NOT NULL REFERENCES ci_brands, name TEXT NOT NULL, UNIQUE(brand,name));
CREATE TABLE IF NOT EXISTS ci_releases (
 id TEXT PRIMARY KEY, version TEXT NOT NULL REFERENCES ci_versions,
 manufacturer TEXT NOT NULL REFERENCES ci_manufacturers, product TEXT NOT NULL REFERENCES ci_products,
 domain TEXT NOT NULL REFERENCES ci_domains, year INTEGER, season TEXT, language TEXT);
CREATE INDEX IF NOT EXISTS ci_release_product ON ci_releases(product,domain,year);
CREATE TABLE IF NOT EXISTS ci_release_sources (
 release TEXT REFERENCES ci_releases, source TEXT REFERENCES ci_sources, PRIMARY KEY(release,source));
CREATE TABLE IF NOT EXISTS ci_sets (
 id TEXT PRIMARY KEY, release TEXT REFERENCES ci_releases, name TEXT NOT NULL, UNIQUE(release,name));
CREATE TABLE IF NOT EXISTS ci_subsets (
 id TEXT PRIMARY KEY, set_id TEXT REFERENCES ci_sets, name TEXT NOT NULL, UNIQUE(set_id,name));
CREATE TABLE IF NOT EXISTS ci_subjects (id TEXT PRIMARY KEY, name TEXT NOT NULL, domain TEXT REFERENCES ci_domains);
CREATE TABLE IF NOT EXISTS ci_identities (
 id TEXT PRIMARY KEY, subject TEXT REFERENCES ci_subjects, set_id TEXT REFERENCES ci_sets, subset_id TEXT REFERENCES ci_subsets,
 number TEXT, team TEXT, rookie INTEGER, prospect INTEGER, first_bowman INTEGER, insert_name TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS ci_identity_key ON ci_identities(set_id,ifnull(subset_id,''),ifnull(number,''),subject,ifnull(insert_name,''));
CREATE TABLE IF NOT EXISTS ci_checklist (
 identity TEXT REFERENCES ci_identities, source TEXT REFERENCES ci_sources, verification TEXT NOT NULL, PRIMARY KEY(identity,source));
CREATE TABLE IF NOT EXISTS ci_aliases (
 alias TEXT NOT NULL, identity TEXT REFERENCES ci_identities, PRIMARY KEY(alias,identity));
CREATE TABLE IF NOT EXISTS ci_terms (
 kind TEXT, scope TEXT, name TEXT, normalized TEXT NOT NULL, PRIMARY KEY(kind,scope,name));
CREATE INDEX IF NOT EXISTS ci_term_lookup ON ci_terms(normalized,kind);
CREATE TABLE IF NOT EXISTS ci_variants (
 id TEXT PRIMARY KEY, identity TEXT NOT NULL REFERENCES ci_identities, variant_key TEXT NOT NULL,
 print_run INTEGER CHECK(print_run>0), serial_number INTEGER CHECK(serial_number>0 AND serial_number<=print_run),
 thickness_pt REAL, width_mm REAL, height_mm REAL, document TEXT NOT NULL, UNIQUE(identity,variant_key));
CREATE TABLE IF NOT EXISTS ci_attributes (
 variant TEXT REFERENCES ci_variants, kind TEXT, scope TEXT, name TEXT, PRIMARY KEY(variant,kind,scope,name),
 FOREIGN KEY(kind,scope,name) REFERENCES ci_terms(kind,scope,name));
CREATE INDEX IF NOT EXISTS ci_attribute_lookup ON ci_attributes(kind,scope,name);
CREATE TABLE IF NOT EXISTS ci_references (
 variant TEXT REFERENCES ci_variants, source TEXT REFERENCES ci_sources, side TEXT, fingerprint TEXT,
 PRIMARY KEY(variant,source,side,fingerprint));
CREATE TABLE IF NOT EXISTS ci_profiles (name TEXT PRIMARY KEY, definition TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ci_identifications (
 analysis_id TEXT, revision INTEGER, version TEXT REFERENCES ci_versions,
 variant TEXT REFERENCES ci_variants, created REAL NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(analysis_id,revision));
CREATE TABLE IF NOT EXISTS ci_market_observations (
 id INTEGER PRIMARY KEY, analysis_id TEXT NOT NULL, revision INTEGER NOT NULL, provider TEXT NOT NULL, observed REAL NOT NULL,
 kind TEXT NOT NULL, accepted INTEGER NOT NULL, rejected INTEGER NOT NULL, latency_ms REAL NOT NULL,
 FOREIGN KEY(analysis_id,revision) REFERENCES ci_identifications(analysis_id,revision));
CREATE INDEX IF NOT EXISTS ci_observed ON ci_market_observations(analysis_id,revision);
CREATE TABLE IF NOT EXISTS ci_editors (
 analysis_id TEXT PRIMARY KEY, capability_digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ci_release_options (
 release_id TEXT NOT NULL REFERENCES ci_releases, subset TEXT NOT NULL,
 parallel TEXT NOT NULL, color TEXT, pattern TEXT, finish TEXT, source TEXT NOT NULL REFERENCES ci_sources,
 PRIMARY KEY(release_id,subset,parallel));
CREATE INDEX IF NOT EXISTS ci_variant_identity ON ci_variants(identity);
CREATE INDEX IF NOT EXISTS ci_release_number ON ci_identities(number,id);

-- Optional licensed references. No image payloads or customer vectors.
CREATE TABLE IF NOT EXISTS ci_visual_vectors (
 variant TEXT NOT NULL REFERENCES ci_variants(id),
 side TEXT NOT NULL CHECK(side IN ('front','back')),
 source TEXT NOT NULL REFERENCES ci_sources,
 method TEXT NOT NULL, vector BLOB NOT NULL,
 width INTEGER NOT NULL, height INTEGER NOT NULL,
 rights TEXT NOT NULL, usage TEXT NOT NULL, lighting TEXT,
 PRIMARY KEY(variant,side,source,method));

-- Matching rights alone never grant permission to display an image.
CREATE TABLE IF NOT EXISTS ci_scan_thumbnails (
 variant TEXT NOT NULL REFERENCES ci_variants(id),
 source TEXT NOT NULL REFERENCES ci_sources(id),
 jpeg BLOB NOT NULL,
 PRIMARY KEY(variant,source));
