import os
import numpy as np
from gradeforge.cv.evidence import write_evidence
from gradeforge.storage_manager import StorageManager


def test_inspection_has_no_disk_side_effects(monkeypatch):
    def unexpected(*args):
        raise AssertionError("The analysis pipeline must not scan or reclaim storage")
    monkeypatch.setattr(os,"statvfs",unexpected,raising=False)
    pixels=np.zeros((80,100,3),np.uint8)
    assert write_evidence([],"front",pixels,pixels,np.eye(3),1,[],None,[],[])=={}


def test_only_expired_managed_crops_on_configured_volume(tmp_path,monkeypatch,capsys):
    monkeypatch.setenv("GRADEFORGE_DATA_DIR",str(tmp_path))
    manager=StorageManager()
    assert manager.data_dir==tmp_path
    root=tmp_path/"evidence"
    old=root/"a12345678abc"
    current=root/"b12345678abc"
    unrelated=root/"private"
    original=tmp_path/"originals"/old.name
    for directory in [old,current,unrelated,original]:
        directory.mkdir(parents=True)
        (directory/"photo").write_bytes(b"test")
        if directory!=current:
            os.utime(directory,(1,1))
    link=root/"c12345678abc"
    link.symlink_to(original,target_is_directory=True)
    monkeypatch.setattr(manager,"_get_disk_space",lambda:(5000,1))
    assert manager.cleanup_old_evidence()["removed"]==0
    monkeypatch.setattr(manager,"_get_disk_space",lambda:(100,1))
    assert manager.cleanup_old_evidence()["removed"]==1
    assert not old.exists() and current.exists() and unrelated.exists() and link.is_symlink()
    assert (original/"photo").read_bytes()==b"test"
    assert old.name not in capsys.readouterr().out
