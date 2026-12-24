"""Verify the delivered reference, selected frozen inputs, and local links. Read-only."""
from pathlib import Path
import hashlib,re,sys
Q=Path(__file__).resolve().parent
R=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
assert __debug__ and sys.dont_write_bytecode and Q==R/'231/Arc07/jobs/D1/r4'
def sha(p):
    with p.open('rb')as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(2**20),b''):h.update(block)
    return h.hexdigest()
def listing(manifest,root,out):
    for row in manifest.read_text().splitlines():
        h,k=row.split('  ',1)
        p=root/k
        assert p.resolve()==p and p.is_file() and p.is_relative_to(root)and len(h)==64,k
        if p not in out:out[p]=sha(p)
        assert out[p]==h,k
def verify():
    official={}
    listing(Q/'handoff.sha256',Q,official)
    canonical=set((Q/'verified').glob('*'))
    assert len(canonical)==86 and canonical<=set(official)
    for p in (Q/'report.md',Q/'receipt.md',Q/'reproduction.md'):
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):assert (Q/link).is_file(),link
    print('PASS delivery files',len(official),'including',len(canonical),'reference files')
    if sys.argv[1:]==['--inputs']:
        inputs={}
        for p in sorted((Q/'verified').glob('*.sha256')):listing(p,R,inputs)
        print('PASS selected input files',len(inputs))
    else:assert len(sys.argv)==1
if __name__=='__main__':verify()
