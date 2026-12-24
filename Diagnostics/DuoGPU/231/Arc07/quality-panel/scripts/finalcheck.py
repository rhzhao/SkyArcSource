"""Inspect the sealed, distributed deck against the actual archive and browser test outputs."""
from pathlib import Path
import os, re, zipfile, json, hashlib, base64, csv, zlib, collections, struct
q=Path(__file__).resolve().parents[1]
out=Path(os.environ.get('OUT','/Volumes/SkyArcStorage/Deliveries/Arc07-Quality-01'))
def rows(name):
    with (q/'private'/name).open(encoding='utf-8-sig') as fd: return list(csv.DictReader(fd))
def load(name):return json.loads((q/name).read_text())
def digest(f):
    h=hashlib.sha256()
    with Path(f).open('rb') as fd:
        while (piece:=fd.read(1024*1024)):h.update(piece)
    return h.hexdigest()
def arrhash(x):return hashlib.sha256(x).hexdigest()
sums={s[66:]:s[:64] for s in (out/'SHA256SUMS').read_text().splitlines()}
assert len(sums)==51 and all(digest(out/k)==sha for k,sha in sums.items())
html=(out/'index.html').read_text()
m=re.search(r'const DECK=(\[.+?\]), KEYTEXT="([A-Za-z0-9+/=]+)", ID="([0-9a-f]{10})";',html)
pub=json.loads(m[1])
private=json.loads(base64.b64decode(m[2]))
alias=private['info']
secret=private['deck']
key=m[3]
assert key==(q/'private/deck-id').read_text() and secret==load('private/meta.json')
assert len(alias)==10 and len(pub)==len(secret)==24
pairs=rows('pairing.csv'); orig=rows('manifest.csv'); fixed=load('private/allocation.json')
assert len(pairs)==len(orig)==48 and len(fixed)==24
pics=[]
identities=set()
sides=[]
versions=collections.Counter()
for i,(card,k,fixed_id) in enumerate(zip(pub,secret,fixed)):
    num='%02d'%(i+1)
    assert card['id']==k['id']==num==fixed_id['id']
    assert k['raw']==card['raw']==['photos/'+num+'-X.png','photos/'+num+'-Y.png']
    assert card['sha']==k['sha'] and k['kind']==fixed_id['kind']
    assert all(name in alias for name in k['groups'])
    if k['kind']=='case':
        assert k['target']==fixed_id['selected'] and k['target'] in 'XY'
        both=tuple(sorted(card['sha']))
        assert both not in identities;identities.add(both);versions.update(k['groups'])
    if k['kind']=='repeat':
        source=secret[int(k['origin'])-1]
        assert source['sha']==k['sha'][::-1] and source['target']!=k['target'] and source['groups']==k['groups']
    assert (k['kind']=='same')==(k['n']==0)==(k['xy'] is None)
    if k['xy']:assert 0<=k['xy'][0]<k['w'] and 0<=k['xy'][1]<k['h']
    for j,side in enumerate('XY'):
        rec=pairs[2*i+j];source=orig[2*i+j]
        assert rec['id']==num==source['id'] and rec['side']==side==source['side'] and rec['model']=='Arc07'
        assert rec['platform']==k['device'] and rec['period']==k['period'] and rec['region']==k['where']
        assert rec['mode']==k['mode'] and float(rec['cam_y'])==k['camera']
        assert round(float(rec['shot_s']),3)==k['sourceShot']
        path=card['raw'][j];pics.append(path)
        assert source['file']==path=='photos/'+fixed_id[side] and source['sha256']==card['sha'][j]==sums[path]
        assert digest(source['source'])==card['sha'][j] and digest(source['raw'])==source['raw_sha256']
        binary=(out/path).read_bytes()
        assert len(binary)==card['sizes'][j] and zlib.crc32(binary)==card['crc'][j]
        assert binary[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>2I',binary[16:24])==(card['w'],card['h'])==(k['w'],k['h'])
assert [(k['id'],k['camera']) for k in secret if k['camType']=='航迹与相机公式推算']==[('05',406.51),('11',272.32),('18',272.32)]
assert len(identities)==18
for i in range(3):
    g=collections.Counter(k['target'] for k in secret[i*8:(i+1)*8] if k['kind']=='case')
    assert g=={'X':3,'Y':3};sides.append(g)
byDevice=collections.Counter(k['device'] for k in secret if k['kind']=='case')
counts=collections.Counter(k["kind"] for k in secret)
assert byDevice=={'iPhone':11,'Mac':7} and counts=={'case':18,'same':2,'repeat':2,'noise':2}
assert versions==dict(F219=2,P1B=2,FB=3,FT=3,FH=3,GS=5,X2=2,TILE=2,D3=1,V=3)
assert list(sums)==['index.html','plan.html',*pics,'Arc07-24.zip']
with zipfile.ZipFile(out/'Arc07-24.zip') as z:
    assert z.namelist()==pics+['index.html','plan.html']
    for name in z.namelist():
        assert z.getinfo(name).compress_type==zipfile.ZIP_STORED and arrhash(z.read(name))==sums[name]
checks=[]
for name in ['desktop','mobile','pack','wk-desktop','wk-mobile']:
    if name.startswith('wk-'):
        log=(q/'qa'/('wk-final-'+name[3:]+'.log')).read_text()
        data=json.loads(next(line[6:] for line in log.splitlines() if line.startswith('pass: ')))
    else:
        data=load('qa/qa-final-'+name+'.json')
        assert data['errors']==[] and data['html']==sums['index.html']
    assert data['id']==key and data['archive']==(name=='pack')
    assert [r[:3] for r in data['before']]==[[c['id'],c['w'],c['h']] for c in pub]
    assert data['after']==[[c['id'],c['kind'],c['xy']] for c in secret]
    checks.append(dict(runtime=name,width=data['innerWidth'],complete=24,reviewed=24,via_zip=data['archive']))
integ=load('qa/integrity.json');dl=load('qa/downloads.json')
assert len(integ['tests'])==20 and dl['html']==integ['h']==sums['index.html'] and dl['errors']==[]
assert dl['heights']=='ok' and dl['csvRows']==24
assert all((Path(dl['dir'])/f).is_file() for f in dl['files'])
report=dict(deck=key,hashes={k:sums[k] for k in ['index.html','plan.html','Arc07-24.zip']},verified_items=len(sums),pngs_checked_to_sources=len(pics),zip_entries=50,distinct_cases=len(identities),types=counts,devices=byDevice,balance=sides,number_of_families=len(versions),camera_matches=48,first_and_second_view=checks,interaction_checks=len(integ['tests']),export_roundtrip=dl['files'],synthetic_only=True,personal_ratings_collected=0,new_phone_capture=False,technical_only=True)
(q/'qa/final-validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(report,ensure_ascii=False))
