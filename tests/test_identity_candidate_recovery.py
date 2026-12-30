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
