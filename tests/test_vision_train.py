import pytest
from gradeforge.vision_train import require_partition

def test_neural_data_gate_refuses_synthetic_and_small_datasets():
    def row(i,partition="train"):
        return {"card_uid":str(i),"psa_grade":10 if i%2 else 9,"partition":partition,"eligible":True,"synthetic":False}
    with pytest.raises(ValueError):
        require_partition([row(i) for i in range(20)],"train")
    rows=[row(i) for i in range(300)]
    assert sum(require_partition(rows,"train"))==150
    rows[0]["synthetic"]=True
    with pytest.raises(ValueError):
        require_partition(rows,"train")
    rows[0]["synthetic"]=False
    rows[0]["partition"]="test"
    with pytest.raises(ValueError):
        require_partition(rows,"train")
