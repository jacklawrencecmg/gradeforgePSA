from gradeforge.validation import evaluate_dataset


def test_projection_population_includes_failed_inputs(tmp_path, monkeypatch):
    from gradeforge import analyze
    def assess(front, back):
        return {"assessment": {"prediction_status": "ceilings_only", "psa10_eligibility": {"status": "ruled_out"},
                               "conservative_ceiling": 8, "optimistic_ceiling": 9},
                "analysis_confidence": {"grade_available": front == b"issued"},
                "gem": {"most_likely": {"grade": 7}}}, None
    monkeypatch.setattr(analyze, "analyze_card", assess)
    for name in ("issued", "blocked", "back"):
        (tmp_path / name).write_bytes(name.encode())
    data = tmp_path / "cases.csv"
    data.write_text("card_id,front_image,back_image,psa_grade\n"
                    "a,issued,back,8\nb,blocked,back,8\nc,missing,back,8\nd,issued,back,14\n")
    result = evaluate_dataset(str(data))
    assert result["population"] == {"submitted": 4, "invalid_label": 1, "input_error": 1,
                                    "evaluated": 2, "processing_error": 0}
    assert result["projections"] == {"issued": 1, "availability_all": .25, "availability_evaluated": .5,
                                     "mae": 1., "within_one": 1., "exact": 0.}


def test_errors_do_not_imply_clean_or_accurate_predictions(tmp_path, monkeypatch):
    from gradeforge import analyze
    def fail(*args):
        raise ValueError("decode failed")
    monkeypatch.setattr(analyze, "analyze_card", fail)
    data = tmp_path / "cases.csv"
    data.write_text("card_id,front_image,back_image,psa_grade\na,cases.csv,cases.csv,8\n")
    result = evaluate_dataset(str(data))
    assert result["population"]["processing_error"] == 1
    assert result["projections"]["within_one"] is None
    assert result["projections"]["availability_all"] == 0
