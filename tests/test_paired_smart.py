"""Counter arithmetic only. These artificial records are not grading evidence."""
from copy import deepcopy
import json

import pytest

from .paired_smart import evaluate, summarize


def row():
    run = {"grade":10,"outcome":"complete","detected":["a","b"],"additional_requested":True,
           "photos":4,"clicks":2,"capture_seconds":12,"processing_seconds":8}
    return dict(smart=run, comprehensive=dict(run,grade=9,photos=23), material="paper",
                physical_id="test", card_match_verified=True, actual=9,
                blind_review=True, significant_defects=["a","c"])


def test_paired_denominators_and_abstentions():
    samples = [row(),row(),row()]
    samples[1]["smart"].update(outcome="partial",grade=None)
    samples[2].update(card_match_verified=False, actual=10, blind_review=False)
    report = summarize(samples)
    smart = report["smart"]
    assert smart["false_tens"]=={"count":1,"denominator":1,"rate":1}
    assert smart["exact"]["denominator"]==2 and smart["within_one"]["rate"]==.5
    assert report["agreement"]=={"same":0,"both_numeric":2}
    assert smart["recall"]["rate"]==smart["precision"]["rate"]==.5
    assert smart["missed_defects"]==2
    assert not report["paired_bounds"]["false_tens"]["passes"]
    json.dumps(report,allow_nan=False)


def test_paired_manifest_guards():
    item = row()
    with pytest.raises(ValueError):
        evaluate([item])
    item.update(authorized=True,partition="holdout",synthetic=True)
    with pytest.raises(ValueError):
        evaluate([item])
    item.update(synthetic=False)
    with pytest.raises(ValueError,match="duplicate"):
        evaluate([item,deepcopy(item)])
    item["smart"]["grade"]=None
    with pytest.raises(ValueError,match="completion"):
        evaluate([item])
    assert evaluate([])["missing"]
