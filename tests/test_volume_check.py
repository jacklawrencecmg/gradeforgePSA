from datetime import datetime,timezone,timedelta
import pytest
from gradeforge.volume_check import verify


def test_snapshot_freshness_and_recovery():
    now=datetime.now(timezone.utc)
    state=[{"status":"created","created_at":(now-timedelta(days=2)).isoformat()}]
    writes=[]
    def api(path,method="GET"):
        if not path:
            return [{"id":"vol_abcd","name":"gradeforge_data","state":"created"}]
        assert path=="/vol_abcd/snapshots"
        if method=="POST":
            writes.append(path)
            state.append({"status":"created","created_at":now.isoformat()})
        return state
    with pytest.raises(RuntimeError):
        verify(api,now)
    assert not writes
    assert verify(api,now,True,lambda _:None)==1
    assert verify(api,now,True)==1
    assert len(writes)==1
    with pytest.raises(RuntimeError):
        verify(lambda path:[],now)
