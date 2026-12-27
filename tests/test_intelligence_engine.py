"""Publisher facts and controlled text fixtures, not labeled photo outcomes."""
from copy import deepcopy
import sqlite3

import pytest

from gradeforge.intelligence.catalog import Catalog, migrate, manifest
from gradeforge.intelligence.identify import rank
from gradeforge.intelligence.importer import coverage, rows
from gradeforge.intelligence.market import match_title, listings, TCGplayerOffers
from gradeforge.intelligence.profiles import apply_profiles
from gradeforge.intelligence.recognition import extract
from gradeforge.intelligence.service import Intelligence

BASE = "2024 Topps Chrome #1 Shohei Ohtani Base"


@pytest.fixture(scope="module")
def catalog(tmp_path_factory):
    db = tmp_path_factory.mktemp("engine") / "catalog.db"
    migrate(db)
    return Catalog(db)


def test_version_repeat_and_atomic_recovery(catalog):
    migrate(catalog.db)
    data = deepcopy(manifest())
    data["releases"].append(data["releases"][0])
    with pytest.raises(ValueError):
        migrate(catalog.db, data)
    data["version"] = "duplicate"
    with pytest.raises(sqlite3.IntegrityError):
        migrate(catalog.db, data)
    with sqlite3.connect(catalog.db) as c:
        assert c.execute("SELECT count(*) FROM ci_versions").fetchone()[0] == 1
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
    assert sum(r["count"] for r in coverage(catalog.db, catalog.version)) == catalog.counts["variants"]


def test_importer_detects_layout_changes():
    assert list(rows("BASE CARDS\n1 Name    Team®    Rookie", "tc24"))[0]["rookie"]
    with pytest.raises(ValueError):
        list(rows("BASE CARDS\n2 Broken", "tc24"))


@pytest.mark.parametrize("title,number,parallel", [
    (BASE, "1", "Base"),
    ("2024 Topps Chrome #300 Julio Rodriguez Base", "300", "Base"),
    ("2023 Panini Prizm Patrick Mahomes II #149 Silver Prizm","149","Silver Prizm"),
    ("2022 Panini Select Patrick Mahomes #20 Concourse Zebra Prizm","20","Zebra"),
    ("2022-23 Revolution Luka Doncic #36 Galactic","36","Galactic"),
    ("2023 Panini Mosaic #109 Patrick Mahomes Genesis","109","Genesis"),
    ("1952 Topps Mickey Mantle #311","311",None),
    ("2023 English Pokemon 151 Charizard ex 199/165 Special Illustration Rare Full Art","199/165",None),
    ("2023 Japanese Pokemon 151 Charizard ex 201/165 SAR","201/165",None),
    ("2025 Topps Inception Brooks Lee RESA-BL Auto","RESA-BL",None),
])
def test_known_identifier_text(catalog, title, number, parallel):
    result = rank(catalog, {"front":title})
    assert not result["confidence"]["calibrated"]
    assert result["identity"]["number"] == number
    assert result["identity"]["parallel"] == parallel


def test_no_fabricated_player_variants(catalog):
    result = rank(catalog, {"front":BASE.replace("Base","Gold Wave Refractor")})
    assert result["requires_confirmation"]
    assert result["identity"]["verification"] == "release_option_only"
    assert result["identity"]["variant_id"] is None
    assert rank(catalog, {"label":BASE})["requires_confirmation"]
    assert rank(catalog, {"front":"Shohei Ohtani"})["requires_confirmation"]
    assert rank(catalog, {"front":BASE,"back":"#300"})["requires_confirmation"]
    assert rank(catalog, {"front":"Unknown subject 1234"})["identity"] is None


def test_ocr_fraction_vs_run():
    assert extract("199/165", "Pokémon")["serial"] == []
    assert extract("07/199","Football")["serial"] == [[7,199]]
    assert extract("201/199","Football")["invalid_serial"]


@pytest.mark.parametrize("title", [
    BASE.replace("2024","2025"), BASE.replace("Chrome","Finest"), BASE.replace("#1","#2"),
    BASE.replace("Base","Gold Refractor"), BASE.replace("Ohtani","Judge"), BASE+" signed",
    BASE+" /99", BASE+" Reprint", BASE+" BGS 10", BASE+" custom", BASE+" Lot",
    BASE+" 2 cards", BASE+" PSA 9", BASE+" Aaron Judge", BASE+" memorabilia",
])
def test_market_conflicts(catalog,title):
    card = rank(catalog, {"front":BASE})["identity"]
    assert not match_title(card,title)["accepted"]


def test_grade_and_serial(catalog):
    card = rank(catalog, {"front":BASE})["identity"]
    assert match_title(card,BASE+" PSA 10","PSA",10)["accepted"]
    assert not match_title(card,BASE+" PSA 9","PSA",10)["accepted"]
    assert not match_title(card,BASE+" SGC 10","PSA",10)["accepted"]
    title = "2022 Panini One #1 Travon Walker RPA 7/199"
    card = rank(catalog, {"front":title})["identity"]
    assert match_title(card,title)["accepted"]
    assert not match_title(card,title.replace("7/199","7/99"))["accepted"]
    assert not match_title(card,title.replace("7/199","8/199"))["accepted"]


def test_offer_adapter_and_timeout(catalog):
    class Client:
        def offers(self, term, timeout):
            assert timeout == 5
            for title in (BASE, BASE+" lot"):
                yield dict(title=title, url="https://www.tcgplayer.com/product/1",
                           price=16, currency="USD", status="active")

    class Timeout:
        def search(self, term):
            raise TimeoutError()

    card = rank(catalog, {"front":BASE})["identity"]
    result = listings(card, provider=TCGplayerOffers(Client()))
    assert result["accepted"] == result["rejected"] == 1
    assert result["asking_range_usd"] == [16,16]
    assert result["valuation"] is result["verified_sales_count"] is None
    assert listings(card, provider=Timeout())["status"] == "unavailable"


def test_profile_keeps_real_defects_and_review():
    fs = [dict(id=i,category="surface_linear_mark",status=s) for i,s in enumerate(("new","confirmed","rejected"))]
    result = dict(front=dict(findings=fs), identification=dict(identity=dict(finish=["Chrome"]),status="confirmed"))
    apply_profiles(result)
    assert fs[0]["profile_review"] == ["Chrome"]
    assert all("profile_review" not in f for f in fs[1:])
    assert [f["status"] for f in fs] == ["new","confirmed","rejected"]


def test_edit_validation(catalog):
    service = Intelligence(catalog.db)
    rec = service.lookup(BASE)
    with pytest.raises(ValueError):
        service.corrected(rec,None,{"serial_number":100,"print_run":20,"subject":"Name"})
    edited = service.corrected(rec,None,{"subject":"Corrected subject"})
    assert not edited["identity"]["sources"]
    assert edited["identity"]["parallel"] is None


def test_profile_cannot_relax_independent_physical_evidence():
    from gradeforge.engine import finding_state
    defect = dict(id=1, category="surface_linear_mark", classification="physical_probable_albedo")
    result = dict(front=dict(findings=[defect]), identification=dict(identity=dict(finish=["Chrome"]),status="confirmed"))
    apply_profiles(result)
    assert defect["profile_review"] == ["Chrome"]
    assert finding_state(defect) == "candidate"


def test_op01_publisher_identity_coverage(catalog):
    from gradeforge.intelligence.importer import bandai_op01
    with pytest.raises(ValueError):
        list(bandai_op01("truncated page"))
    assert sum(v["count"] for v in coverage(catalog.db,catalog.version) if v["set"]=="Romance Dawn") == 121
    card = rank(catalog, {"front":"2022 One Piece Romance Dawn OP01-001 Roronoa Zoro"})["identity"]
    assert card["rarity"] == "Leader"


@pytest.mark.parametrize("lines,number", [
    (("Shohei Ohtani", "2024 Topps Chrome", "#1 Base"), "1"),
    (("Mickey Mantle", "1952 Topps", "#311"), "311"),
    (("Patrick Mahomes II", "2023 Panini Prizm", "#149 Silver Prizm"), "149"),
])
def test_generated_ocr_labels(catalog, lines, number):
    import cv2
    import numpy as np
    from gradeforge.card_intelligence import languages, read_rect
    if "eng" not in languages():
        pytest.skip("English Tesseract runtime unavailable")
    image = np.full((1120,800,3), 248, np.uint8)
    for i, line in enumerate(lines):
        cv2.putText(image, line, (35,160+i*260), cv2.FONT_HERSHEY_SIMPLEX, 1.9, (10,10,10), 4, cv2.LINE_AA)
    result = rank(catalog, {"front":" ".join(read_rect(image)["recognized_lines"])})
    assert result["identity"]["number"] == number
    assert result["identity"]["subject"] == lines[0]


def test_shared_bowman_number_does_not_verify_image_variation(catalog):
    text = "2025 Bowman Chrome Elian Peña #BCP-155"
    ambiguous = rank(catalog, {"front":text})
    assert ambiguous["requires_confirmation"]
    assert "subset" in ambiguous["unresolved"]
    variant = rank(catalog, {"front":text+" Image Variation"})
    assert variant["identity"]["image_variation"] == "Image Variation"
    assert variant["requires_confirmation"]


def test_borderless_and_patterned_profile_is_advisory():
    from gradeforge.intelligence.profiles import select_profiles
    profiles = select_profiles({"artwork":"Borderless","pattern":["Wave"],"construction":["Metal"]})
    assert {"Borderless","Patterned stock","Specialty materials"} <= set(profiles)


def test_production_upgrade_snapshot(tmp_path):
    from gradeforge.intelligence.catalog import manifest, migrate
    db = tmp_path / "gradeforge.sqlite3"
    migrate(db, {**manifest(), "version": "prior"})
    with sqlite3.connect(db) as connection:
        connection.execute("CREATE TABLE customer_example(id TEXT)")
        connection.execute("INSERT INTO customer_example VALUES ('fixture')")
    migrate(db)
    migrate(db)
    snapshot, = (tmp_path / "backups").glob("*.sqlite3")
    assert snapshot.stat().st_mode & 0o077 == 0
    with sqlite3.connect(snapshot) as saved, sqlite3.connect(":memory:") as restored:
        saved.backup(restored)
        assert restored.execute("SELECT version FROM ci_versions").fetchall() == [("prior",)]
        assert restored.execute("SELECT id FROM customer_example").fetchone() == ("fixture",)


def test_active_median_keeps_outliers_without_counting_duplicates(catalog):
    class Offers:
        def search(self, term):
            offers = [dict(title=BASE, url=f"https://example.org/{i}", asking_price=p)
                      for i,p in enumerate([10,11,12,13,999])]
            return dict(status="evaluated", listings=offers + [offers[0], None])
    report = listings(rank(catalog, {"front":BASE})["identity"], provider=Offers())
    assert report["asking_median_usd"] == 12 and report["accepted"] == 5
    assert report["rejected"] == 2 and report["listings"][-1]["outlier"]
    assert report["valuation"] is None


def test_pinned_bandai_english_series():
    from gradeforge.intelligence.importer import BANDAI_COUNTS, bandai_op01
    data = manifest()
    packs = {r['id']:r for r in data['releases'] if r['id'] in BANDAI_COUNTS}
    assert len(packs) == 13
    for key,pack in packs.items():
        assert len(pack["sources"]) == 2
        assert all(data["sources"][s]["type"] == "publisher" for s in pack["sources"])
        assert {r["number"] for r in pack["entries"]} == {
            f"{key.upper()}-{n:03}" for n in range(1,BANDAI_COUNTS[key]+1)}
        assert all(e["subject"] and e["rarity"] and e["variants"] == [{}] for e in pack["entries"])
    with pytest.raises(ValueError,match="Incomplete"):
        list(bandai_op01("", "op02"))


def test_licensed_sales_separation_and_transaction_rollback(tmp_path,catalog):
    from datetime import date
    import hashlib
    from gradeforge.intelligence.sales import FIELDS, ingest, summary
    db=tmp_path/"licensed_sales.sqlite3"
    card=rank(catalog,{"front":BASE})["identity"]
    def feed(*rows):
        csv=(",".join(FIELDS)+"\n"+"\n".join(rows)).encode()
        return ingest(db,catalog,csv,"Fixture",hashlib.sha256(csv).hexdigest())
    def sale(tx,price,title=BASE,status="completed"):
        return f"{tx},{card['variant_id']},{title},raw,,{date.today()},{price},{status}"
    assert feed(sale(1,1000),sale(2,1200),sale(3,99999,status="active"),sale(4,1300,BASE+" lot"))["added"]==2
    assert feed(sale(1,1000))["added"]==0
    assert summary(db,card,"PSA",9) is None
    with pytest.raises(ValueError):
        feed(sale(5,5000),sale(1,2300))
    values=summary(db,card,"raw",None)
    assert values["count"]==2 and values["median_usd"]==11
    assert values["valuation_confidence"] is None


def test_reference_image_import_index_and_rollback(tmp_path,catalog):
    import hashlib
    import cv2
    from .synth import textured_side
    from gradeforge.intelligence.references import load, fingerprint
    db=tmp_path/"ci.sqlite"
    migrate(db)
    key=rank(catalog,{"front":BASE})["identity"]["variant_id"]
    image,_=textured_side(122)
    payload=cv2.imencode(".png",image)[1].tobytes()
    (tmp_path/"a.png").write_bytes(payload)
    header="variant_id,side,source_url,rights,file,sha256\n"
    row=f"{key},front,https://source.example/a,licensed,a.png,{hashlib.sha256(payload).hexdigest()}\n"
    source=tmp_path/"list.csv"
    source.write_text(header+row+row.replace("a.png","../a.png"))
    with pytest.raises(ValueError):
        load(db,source,tmp_path)
    assert not Catalog(db).references
    source.write_text(header+row)
    assert load(db,source,tmp_path)==1 and load(db,source,tmp_path)==0
    index=Catalog(db)
    from gradeforge.intelligence.references import descriptor, compare
    vector=descriptor(image)
    assert compare(db,key,"front",vector)["max_cosine"] == 1
    assert compare(db,key,"back",vector) is None
    assert compare(db,"other","front",vector) is None
    value=int(fingerprint(image),16)
    assert index.reference_matches({"front":hex(value^31)})=={key}
    assert not index.reference_matches({"front":hex(value^63)})
    assert not index.reference_matches({"back":hex(value)})


def test_prefixed_publisher_number_is_one_identifier(catalog):
    from gradeforge.intelligence.recognition import extract
    assert extract("#OP02-001")["number"] == ["OP02-001"]
    result=rank(catalog,{"back":"#OP02-001"})
    options=[result["identity"]]+[row["identity"] for row in result["alternatives"]]
    assert result["requires_confirmation"]
    assert any(card and card["number"]=="OP02-001" for card in options)


def test_mtg_paper_printing_and_market_guards(catalog):
    title = "MTG 2001 Seventh Edition #1 English Angelic Page Common Non-Foil"
    result = rank(catalog, {"front": title})
    card = result["identity"]
    assert card["release_id"] == "7ed" and card["finish"] == ["Non-Foil"]
    assert "subject conflict" not in result["unresolved"]
    assert match_title(card, title)["accepted"]
    for other in ("", "Traditional Foil", "Etched Foil"):
        assert not match_title(card, title.replace("Non-Foil", other))["accepted"]
    assert rank(catalog, {"front": title.replace("Non-Foil", "")})["requires_confirmation"]
    assert all(not item["number"] for item in catalog.lookup("black lotus"))
    assert any(item["subject"] == "Foil" for item in catalog.find("MTG Prophecy Foil"))


def test_fractional_candidate_requires_photographed_subject(catalog):
    result = rank(catalog, {"front": "English Pokemon 3/165"})
    assert result["identity"]["number"] == "003/165"
    assert result["requires_confirmation"] and "subject" in result["unresolved"]


def test_publisher_entertainment_checklists(catalog):
    for title, subject, number in (
        ("Monikers M-1 Darth Vader", "Darth Vader", "M-1"),
        ("Characters Autograph CA-ADK Adam Driver", "Adam Driver", "CA-ADK"),
        ("First Appearances FA-1 Darth Vader SP", "Darth Vader", "FA-1"),
    ):
        result = rank(catalog, {"front": "2023 Topps Star Wars Chrome " + title})
        card = result["identity"]
        assert (card["subject"], card["number"]) == (subject, number)
        assert card["verification"] == "publisher_checklist"
        assert "product" not in result["unresolved"]


def test_search_catalog_records(client):
    path = "/api/card/catalog/search"
    for body in ({"offset": -1}, {"text": "x"*121}, {"variant": "x"*81}):
        assert client.post(path, json=body).status_code == 422
    assert client.post(path, json={"text": "  "}).json() == {"total":0,"items":[]}
    def search(**kw):
        response = client.post(path, json=kw)
        assert response.status_code == 200
        return response.json()
    result = search(text="2024 topps ohta #1")
    assert result["items"] and all(c["number"] == "1" for c in result["items"])
    assert search(text="pokemon #3/165")["items"][0]["subject"] == "Venusaur ex"
    assert search(text="OP02-001")["items"][0]["number"] == "OP02-001"
    items = search(variant="Zebra")["items"]
    assert items and all(c["parallel"] == "Zebra" for c in items)
    assert not search(text="Bulbasaur", variant="Zebra")["items"]
    first, second = search(text="Topps"), search(text="Topps", offset=10)
    assert first["total"] == second["total"] > 10
    assert len({c["variant_id"] for c in first["items"] + second["items"]}) == 20


def test_closeup_ocr_can_suggest_but_cannot_verify(catalog):
    from concurrent.futures import Future
    from gradeforge.intelligence.identify import identify
    primary, closeup = Future(), Future()
    primary.set_result(("", {"usable":True}))
    closeup.set_result(BASE)
    result = identify(catalog, {"front":primary, "front_closeup":closeup})
    assert result["identity"]["subject"] == "Shohei Ohtani"
    assert result["requires_confirmation"]
    assert "close-up identifiers" in result["unresolved"]
    assert result["evidence"]["supplemental_views"] == ["front_closeup"]
    primary = Future()
    primary.set_result((BASE, {"usable":True}))
    failed = Future()
    failed.set_exception(RuntimeError("OCR interrupted"))
    assert identify(catalog, {"front":primary,"front_closeup":failed})["identity"]["subject"]=="Shohei Ohtani"


def test_only_registered_whole_closeup_reaches_ocr():
    from tests.synth import comprehensive_photos
    from gradeforge.cv.pipeline import analyze_side
    photos = comprehensive_photos()
    seen = []
    analyze_side(photos["front_full"], "front", None,
                 [("whole", photos["front_closeup"], None),("corner",photos["front_corner_tl"],"corner_tl")],
                 on_closeup=lambda key, image: seen.append(key))
    assert seen==["front_closeup"]
    analyze_side(photos["front_full"], "front", None,[("duplicate",photos["front_full"],None)],
                 on_closeup=lambda key, image: seen.append(key))
    assert seen==["front_closeup"]


def test_printed_reverse_face_lookup_and_prefix_filter(catalog):
    from gradeforge.intelligence.search import ChecklistSearch
    ids = lambda name: {r["variant_id"] for r in catalog.lookup(name) if r["release_id"] == "isd"}
    assert len(ids("unholy fiend")) == 2
    assert ids("unholy fiend") == ids("cloistered youth")
    search = ChecklistSearch(catalog)
    result = search.search("Innistrad Unholy Fi #008", "traditional foil")
    assert result["total"] == 1
    assert result["items"][0]["subject"] == "Cloistered Youth // Unholy Fiend"
    assert not search.search("unholy fiend", "etched foil")["items"]


def test_scan_thumbnail_rights_and_vector_retrieval(tmp_path, catalog):
    from concurrent.futures import Future
    import cv2
    import hashlib
    from gradeforge.intelligence.identify import identify
    from gradeforge.intelligence.references import descriptor, load
    from gradeforge.smart_capture import scan_choices
    from tests.synth import textured_side

    db = tmp_path/"refs.sqlite"
    service = Intelligence(db)
    key = rank(catalog, {"front": BASE})["identity"]["variant_id"]
    image, _ = textured_side(122)
    data = cv2.imencode(".png",image)[1].tobytes()
    (tmp_path/"original.png").write_bytes(data)
    csv = tmp_path/"refs.csv"
    for rights in ("", "licensed"):
        csv.write_text("variant_id,side,source_url,rights,file,sha256,display_rights\n"
                       f"{key},front,https://source.example/a,licensed,original.png,{hashlib.sha256(data).hexdigest()},{rights}\n")
        load(db, csv, tmp_path)
        service.catalog = index = Catalog(db)
        v = descriptor(image)
        assert index.artwork.nearest("front",v)[key] > .99
        assert not index.artwork.nearest("back",v)
        assert not index.artwork.nearest("front",-v)
        job = Future()
        job.set_result(("", {"_descriptor":v, "usable":True}))
        result = identify(index, {"front":job})
        assert result["requires_confirmation"] and result["identity"] is None
        suggestions = scan_choices(result, service)
        assert "Shohei Ohtani" in suggestions["choices"][0]
        assert bool(suggestions["thumbnails"][0]) == bool(rights)
        assert not suggestions["identified"]


def test_scan_conflict_and_unseen(catalog):
    from gradeforge.smart_capture import scan_choices
    for texts in ({"front":"Unlisted XYZ"}, {"front":BASE, "back":"#300"}):
        scan = scan_choices(rank(catalog, texts), None)
        assert not scan["identified"]
        assert not scan["capture_card"]
    result = rank(catalog, {"front":BASE}, {"front":{"usable":True,"side_hint":"back"}})
    scan = scan_choices(result,None)
    assert scan["scan_status"] == "reverse" and not scan["choices"]


def test_scan_orientation_does_not_mutate_pixels(catalog, monkeypatch):
    import numpy as np
    from gradeforge.smart_capture import scan_front
    from gradeforge.intelligence import identify
    service = Intelligence.__new__(Intelligence)
    service.catalog = catalog
    image = np.zeros((660,480,3),np.uint8)
    image[:50] = 255
    def read(rect):
        return {"status":"evaluated","recognized_lines":[BASE] if rect[0,0,0] else []}
    monkeypatch.setattr(identify, "read_rect", read)
    for angle in range(4):
        view = np.rot90(image,angle)
        before = view.copy()
        scan = scan_front(service, view, {"sharpness_var":45}, {})
        assert "Shohei Ohtani" in scan["choices"][0]
        assert np.array_equal(view,before)
    assert not scan_front(service, image, {"sharpness_var":0}, {})["choices"]


def test_scan_metric_denominators():
    from tests.benchmark_scan import metrics
    rows = [
        dict(expected="one", card="a", cards=["a"], automatic="one", ms=100, error=False),
        dict(expected="two", card="b", cards=["a","b"], automatic=None, ms=200, error=False),
        dict(expected=None, card=None, cards=["x"], automatic="x", ms=500, error=False),
        dict(expected=None, card=None, cards=[], automatic=None, ms=10, error=True),
    ]
    report = metrics(rows)
    assert report["top_one"] == .5 and report["top_three"] == 1
    assert report["false_identification"] == .5 and report["exact_printing"] == .5
    assert report["errors"] == 1 and report["unknown_abstention"] == 0
    assert metrics(rows[:1])["unknown_abstention"] is None
