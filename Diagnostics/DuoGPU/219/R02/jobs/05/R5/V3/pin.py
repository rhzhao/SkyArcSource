"""Read-only during review. Refuse drift in the approved peer set and original reviews."""
from pathlib import Path
from hashlib import sha256
from static_check import J, D, REAL, PEER
import sys

HERE=J/'V3'
R4=J.parent/'R4'
ops=D/'jobs/01/R3'
engine=Path('.')
manual=Path('/Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md')
def digest(p):return sha256(p.read_bytes()).hexdigest()
def files(parent,names):return [parent/n for n in names.split()]
def manifest(name,paths):
    path=HERE/name
    text=''.join(f'{digest(p)}  {p}\n' for p in sorted(set(paths)))
    if sys.argv[1:]==['--freeze']:
        with path.open('x') as stream: stream.write(text)
    if text!=path.read_text():
        raise ValueError('drift '+name+' '+str(sorted(set(text.splitlines())-set(path.read_text().splitlines()))))
    print(name,len(text.splitlines()),'pinned')
def check():
    review=PEER.parent
    review_files=files(R4,'N05/report.md J05/report.md')+files(review,'decision.md input.sha256')
    assert [digest(p) for p in (review_files[0],review_files[1],review_files[3],manual)]==[
        '4c3bfda03727aa2d48513fe8eac03e9250c393c4a7b7835aedf0ca712d22d422',
        '1008d8826536c1c1c08a7914b16077e7f1c5c200e5417df88556de6ce2f20e2a',
        '16d671a17930d69f496d478615f7c25c0344f050cedea7b8b539193e7075414b',
        'a96c3ab48f0bf623e505c67e048fff59d921f4fda1ed9034c4a769d864e385cc']
    for p in (review_files[0],review_files[1],review_files[3]):
        assert digest(p) in review_files[2].read_text()
    review_files+=files(engine,'AGENTS.md Architecture/DevelopmentCycle.md Architecture/DynamicWorldCache.md bench/render032/CONTRACT.md')
    review_files+=[manual]+files(D/'baseline','218.sha256 A1.sha256')
    manifest('review-inputs.sha256',review_files)
    frozen={n:h for h,n in (s.split(None,1) for s in (review/'input.sha256').read_text().splitlines())}
    for name,sha in frozen.items():
        if name.startswith('V3/') or name in ('C04/src/c04b219.rs','V1/c04b219.rs','V2/partners.sha256'):
            assert digest(PEER/name)==sha,name
    for name in ('v3_close.rs','minimal-vb.patch'):
        sha=frozen['V3/'+name]
        assert sha not in (PEER/'V2/partners.sha256').read_text()
        assert sha+'  jobs/05/R4/V3/'+name in (J/'V2/partners.sha256').read_text()
        assert digest(R4/'V3'/name)==sha
    peers=files(ops,'I1/patch.py I2/patch.py I2/motion_patch.py I2/duo-nora.py I2/duo-meter-export.py I2/selftest.py C03/patch.py')
    peers+=files(D/'jobs/02/R3/G1','patch.py gp219.rs')
    peers+=files(REAL/'platform/Apple','duo-flight.py duo-nora.py')
    peers+=files(REAL/'graphics/src','world/survey.rs apple/c04b219.rs')
    peers+=files(J,'V1/patch.py V1/v219.rs V1/c04b219.rs V1/mirror/mirror_parent.rs V1/mirror/c04mirror219.rs C04/src/c04b219.rs C04/src/c04mirror219.rs V2/interface.sha256 V2/partners.sha256')
    peers+=files(J/'V2','patch.py hiz219.rs hiz219.metal hiz_math.rs')
    for p in files(J,'V1/c04b219.rs C04/src/c04b219.rs'):
        assert digest(p)==frozen['V1/c04b219.rs']==frozen['C04/src/c04b219.rs']
    assert digest(J/'V1/mirror/c04mirror219.rs')==digest(J/'C04/src/c04mirror219.rs')
    assert digest(REAL/'graphics/src/apple/c04b219.rs')!=frozen['C04/src/c04b219.rs']
    for line in (J/'V2/interface.sha256').read_text().splitlines():
        h,n=line.split()
        assert digest(J/'V2'/n)==frozen['V2/'+n]==h
    peers+=files(Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/duo-now/runs/dSta11/data'),'flight.csv nora.csv route218.csv')
    manifest('partners.sha256',peers)
    print('R4 V2 stale pins identified, R5 V2 references the two correct R4 originals')
    print('C04 main R4/R5',frozen['C04/src/c04b219.rs'],'mirror R5',digest(J/'V1/mirror/c04mirror219.rs'))
if __name__=='__main__':check()
