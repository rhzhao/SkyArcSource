"""Only the V3 directory may receive manifests. Review/peer snapshots are read-only."""
from hashlib import sha256
from pathlib import Path
import sys
from static_check import J, D, REAL, PEER, OPS
from host_hooks import PINS

HERE=J/'V3'
ENGINE=Path('.')
MANUAL=Path('/Volumes/SkyArcStorage/SideChat/2026-12-20-Duo-GPU/SkyArc-Duo-A20Pro-9h.md')
def digest(p):return sha256(p.read_bytes()).hexdigest()
def files(parent,names):return [parent/n for n in names.split()]
def manifest(name,paths):
    path=HERE/name
    text=''.join(f'{digest(p)}  {p}\n' for p in sorted(set(paths)))
    if sys.argv[1:]==['--freeze']:
        with path.open('x') as stream:stream.write(text)
    if text!=path.read_text():
        raise ValueError('drift '+name+' '+str(sorted(set(text.splitlines())-set(path.read_text().splitlines()))))
    print(name,len(text.splitlines()),'pinned')

def read_list(p):
    return {n:h for h,n in (line.split(None,1) for line in p.read_text().splitlines())}

def check():
    if not __debug__ or not sys.dont_write_bytecode:
        raise SystemExit('Use python3 -B with assertions')
    review=PEER.parent
    originals=files(D/'jobs/05/R5','N05/report.md J05/report.md')
    inputs=originals+[review/'input.sha256',OPS.parent/'input.sha256',MANUAL]+files(D/'baseline','218.sha256 A1.sha256')
    assert list(map(digest,inputs))==[
        'd1e6e6fcb925478a5c393b23baf7bd1b43b8e5062de295a59ad2ad576b268dff',
        '26393c624de87d7795e4cfad50f4d44828269c6ee74f98c138ef000cf776e4f0',
        'c0a3cb9ddfce2aa13625fe55ba2db627fff36fb510462067daba7a86525344a8',
        '6e204c3a309c5292fed3a6daa3f993ddda326edd81e981184f1376497808388b',
        'a96c3ab48f0bf623e505c67e048fff59d921f4fda1ed9034c4a769d864e385cc',
        '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6',
        '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513']
    assert all(digest(p) in (review/'decision.md').read_text() for p in inputs[:3])
    inputs+=[review/'decision.md',OPS.parent/'decision.md']
    inputs+=files(ENGINE,'AGENTS.md Architecture/DevelopmentCycle.md Architecture/DynamicWorldCache.md bench/render032/CONTRACT.md')
    for folder,n in [(PEER,179),(OPS,154)]:
        index=read_list(folder.parent/'input.sha256')
        assert len(index)==n
        for name,h in index.items():
            assert digest(folder/name)==h,name
        print(folder,n,'original inputs checked')
    frozen=read_list(review/'input.sha256')
    peers=files(OPS,'I1/patch.py I2/patch.py I2/probe.rs I2/motion_patch.py I2/duo-nora.py I2/duo-meter-export.py I2/selftest.py I2/ledger_guard.py I2/ledger_patch.py C03/patch.py C03/src/lab218_tail.rs')
    peers+=list((OPS/'C03/src/edits').glob('*'))
    assert all(digest(OPS/'I2'/name)==sha for name,sha in PINS.items())
    peers+=files(D/'jobs/02/R3/G1','patch.py gp219.rs')
    peers+=files(REAL/'graphics/src','world/survey.rs apple/c04b219.rs')
    peers.append(REAL.parent/'valid.json')
    peers+=files(J,'V1/patch.py V1/v219.rs V1/c04b219.rs V1/mirror/mirror_parent.rs V1/mirror/c04mirror219.rs C04/src/c04b219.rs C04/src/c04mirror219.rs V2/interface.sha256')
    peers+=files(J/'V2','patch.py hiz219.rs hiz219.metal hiz_math.rs')
    for p in files(J,'V1/c04b219.rs C04/src/c04b219.rs'):
        assert digest(p)==frozen['V1/c04b219.rs']==frozen['C04/src/c04b219.rs']
    assert digest(J/'V1/mirror/c04mirror219.rs')==digest(J/'C04/src/c04mirror219.rs')==frozen['C04/src/c04mirror219.rs']
    assert digest(REAL/'graphics/src/apple/c04b219.rs')!=frozen['C04/src/c04b219.rs']
    for n,h in read_list(J/'V2/interface.sha256').items():
        assert digest(J/'V2'/n)==frozen['V2/'+n]==h
    baseline=read_list(D/'baseline/218.sha256')
    names='scene geometry render pipeline mod trial host lab218 inputs notes ui trace'
    for n in ['graphics/src/apple/'+x+'.rs' for x in names.split()]+['platform/Apple/duo-flight.py','platform/Apple/duo-nora.py']:
        path=D/'baseline/src218'/n
        assert digest(path)==baseline[n]
        peers.append(path)
    peers+=files(Path('/Volumes/SkyArcStorage/Diagnostics/Metal217/duo-now/runs/dSta11/data'),'flight.csv nora.csv route218.csv stages.csv')
    manifest('review-inputs.sha256',inputs)
    manifest('partners.sha256',peers)
    print('C04 main',frozen['C04/src/c04b219.rs'],'mirror',frozen['C04/src/c04mirror219.rs'])
if __name__=='__main__':check()
