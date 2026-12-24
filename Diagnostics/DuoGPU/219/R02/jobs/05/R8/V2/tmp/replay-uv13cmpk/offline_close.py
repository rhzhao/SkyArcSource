"""Offline observations for the V-B file gate. Never sends a signal or launches a process."""
from dataclasses import dataclass
from hashlib import sha256
import os
import stat

FILES=frozenset(('flight.csv','nora.csv','route218.csv','v1.frames.csv','nora219.json','stages.csv',
                 'v3.frames.csv','v3.pages.csv','v3.controls.csv','v3.rows.csv','v3.groups.csv',
                 'v3.vb.csv','v3.seal'))

@dataclass(frozen=True)
class ExitEvidence:
    # Observations at cleanup, after the tail and file checks. No inference from a signal.
    poll: object
    local_stop: bool
    waited: object
    timeout: bool
    killed: bool
    returncode: object

    def reason(self):
        if any(type(x) is not bool for x in (self.local_stop,self.timeout,self.killed)):
            return 'invalid'
        if self.timeout or self.killed:
            return 'timeout-or-kill'
        if self.local_stop:
            return 'local-cleanup'
        if self.waited is not None or type(self.poll) is not int or type(self.returncode) is not int:
            return 'unknown'
        if self.poll!=self.returncode:
            return 'conflict'
        if self.poll<0:
            return 'external-or-unattributed-signal'
        return 'observed-zero' if self.poll==0 else 'error-exit'

@dataclass(frozen=True)
class Snapshot:
    run: str
    rev: int
    period: int
    root: tuple
    log: bytes
    files: tuple

def identity(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_nlink)

def snapshot(raw,data,run,rev,period):
    if (type(raw) is not bytes or not raw or len(raw)>4194304 or not raw.endswith(b'\n')
        or type(run) is not str or not run or type(rev) is not int or rev not in (5,6)
        or type(period) is not int or period not in (0,1)):
        raise ValueError('missing snapshot identity')
    if data.resolve(strict=True)!=data or not data.is_dir():
        raise ValueError('not an isolated data directory')
    root=identity(data.lstat())
    if {p.name for p in data.iterdir()}!=FILES: raise ValueError('wrong VB file set')
    rows=[]
    for name in sorted(FILES):
        p=data/name
        st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size<=0:
            raise ValueError('not a unique nonempty regular file')
        h=sha256()
        with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            before=identity(st)
            if identity(os.fstat(f.fileno()))!=before: raise ValueError('file replaced before read')
            for chunk in iter(lambda:f.read(262144),b''): h.update(chunk)
            if identity(os.fstat(f.fileno()))!=before or identity(p.lstat())!=before:
                raise ValueError('unstable file')
        rows.append((name,before,h.digest()))
    if identity(data.lstat())!=root:
        raise ValueError('unstable data directory')
    return Snapshot(run,rev,period,root,raw,tuple(rows))

def require_closed(exit,prior,raw,data,run,rev,period):
    if type(exit) is not ExitEvidence or exit.reason()!='observed-zero':
        raise ValueError('no independently observed observed zero exit')
    if type(prior) is not Snapshot or type(raw) is not bytes or type(prior.log) is not bytes or not raw.startswith(prior.log):
        raise ValueError('missing pre-close snapshot or replaced console')
    now=snapshot(raw,data,run,rev,period)
    if Snapshot(run,rev,period,now.root,prior.log,now.files)!=prior:
        raise ValueError('different run, directory, revision or file bytes after close')
