from gradeforge.card_intelligence import text_candidates

def test_mosaic_ocr_candidates_without_checklist():
    result = text_candidates("DAVANTE ADAMS\nMOSAIC\nPANINI")
    assert result["possible_products"] == ["Mosaic"]
    assert result["possible_manufacturers"] == ["Panini"]
    assert "DAVANTE ADAMS" in result["recognized_lines"]
    assert result["possible_years"] == []
    assert result["possible_card_numbers"] == []

def test_product_substrings_not_matched():
    result = text_candidates("selection optical chromed")
    assert result["possible_products"] == []
    assert result["possible_manufacturers"] == []

def test_ambiguous_product_tokens_remain_candidates():
    result = text_candidates("Topps Chrome Finest")
    assert set(result["possible_products"]) == {"Chrome", "Finest"}
    assert result["possible_manufacturers"] == ["Topps"]
    assert "Confirm" in result["note"]

def test_lower_region_recovers_missing_text(monkeypatch):
    import numpy as np
    from gradeforge import card_intelligence as ci
    rect = np.zeros((90, 60, 3), dtype=np.uint8)
    mask = np.ones((90, 60), dtype=np.uint8)
    monkeypatch.setattr(ci, "_card", lambda *args: (rect, mask))
    sizes = []
    def read(image, valid):
        sizes.append(image.shape[0])
        return {"status": "evaluated", **ci.text_candidates(
            "" if len(sizes) == 1 else "DAVANTE ADAMS\nMOSAIC")}
    monkeypatch.setattr(ci, "read_rect", read)
    result = ci.identify_card(b"fixture")
    assert sizes == [90, 30]
    assert result["possible_products"] == ["Mosaic"]
    assert "DAVANTE ADAMS" in result["recognized_lines"]

def test_product_read_avoids_extra_ocr(monkeypatch):
    import numpy as np
    from gradeforge import card_intelligence as ci
    monkeypatch.setattr(ci, "_card", lambda *args: (np.zeros((90,60,3)), None))
    calls = []
    def read(*args):
        calls.append(1)
        return {"status": "evaluated", **ci.text_candidates("Mosaic")}
    monkeypatch.setattr(ci, "read_rect", read)
    assert ci.identify_card(b"fixture")["possible_products"] == ["Mosaic"]
    assert len(calls) == 1


def test_ordinary_words_do_not_block_nameplate_lookup():
    import numpy as np
    from gradeforge.card_intelligence import read_identity_regions
    assert text_candidates("NOT NUMBERED\nNORTH")["possible_card_numbers"] == []
    assert text_candidates("No. 17\nNo22\n# A-1")["possible_card_numbers"] == ["17", "22", "A-1"]
    responses = iter([["NOT NUMBERED"] + [str(i) for i in range(24)], ["DAVANTE ADAMS", "MOSAIC"]])
    def read(image):
        return dict(status="evaluated", recognized_lines=next(responses))
    result = read_identity_regions(np.zeros((90, 60, 3)), reader=read)
    assert "DAVANTE ADAMS" in result["recognized_lines"]
    assert result["possible_products"] == ["Mosaic"]
    assert result["possible_card_numbers"] == []
