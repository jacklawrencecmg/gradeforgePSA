"""Local POSIX evidence object store; privileged filesystem writers are outside its trust boundary."""
from contextlib import contextmanager
import fcntl
import hashlib
import os
import re
import stat
import tempfile

def path(store,sha):
    if not isinstance(sha,str) or not re.fullmatch("[0-9a-f]{64}",sha):
        raise ValueError("Invalid evidence digest")
    root=store.dir/"evidence_objects"
    if root.is_symlink():raise ValueError("Invalid object directory")
    return root/sha

@contextmanager
def _publication_lock(directory, mode):
    # The hard-link publish and removal of the pending name must appear
    # indivisible to cooperating readers, including other worker processes.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, mode)
        yield fd
    finally:
        os.close(fd)


def verify(store,sha,size):
    p=path(store,sha)
    with _publication_lock(p.parent, fcntl.LOCK_SH):
        return _verify_file(p, sha, size)


def _verify_file(p, sha, size):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        a=os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode) or a.st_nlink!=1 or a.st_mode&0o222:
            raise ValueError("Object is not write-once")
        data=f.read()
        b=os.fstat(f.fileno())
        from .evidence_manifest import signature
        if signature(a)!=signature(b) or signature(b)!=signature(p.lstat()):
            raise ValueError("Object changed during verification")
        if len(data)!=size or hashlib.sha256(data).hexdigest()!=sha:
            raise ValueError("Evidence object digest mismatch")
    return p

def put(store,data):
    data=bytes(data)
    sha=hashlib.sha256(data).hexdigest()
    p=path(store,sha)
    p.parent.mkdir(mode=0o700,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=p.parent,prefix=".pending-")
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(),0o400)
            os.fsync(f.fileno())
        with _publication_lock(p.parent, fcntl.LOCK_EX) as directory:
            try:
                os.link(tmp, p, follow_symlinks=False)
            except FileExistsError:
                pass
            finally:
                os.unlink(tmp)
            os.fsync(directory)
        verify(store,sha,len(data))
        return {"sha256":sha,"bytes":len(data)}
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
