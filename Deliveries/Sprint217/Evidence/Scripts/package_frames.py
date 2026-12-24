"""Copy unmodified A/B review frames, retaining the camera namespace and index."""
import csv,struct,json,sys
from package_evidence import A,add,save_csv,dest,digest
frames=[]
def include(folder,path,scope):
    source=path.relative_to(A)
    assert (folder/'ok').is_file() and not path.is_symlink()
    with path.open('rb') as f:head=f.read(24)
    assert head[:8]==b'\x89PNG\r\n\x1a\n'
    width,height=struct.unpack('>II',head[16:24])
    key='Frames/'+str(source)
    add(path,key)
    frames.append(dict(origin=str(source),file=key,scope=scope,width=width,height=height,bytes=path.stat().st_size,sha256=digest(path)))
for q in [1,2]:
    folder=A/'run'/('Checked-photo-%s-base'%q)
    rows=list(csv.DictReader((folder/'diff.csv').open()))
    spec=json.loads((folder/'inputs.json').read_text())
    ids=['%02d'%i for i in range(1,57)]
    assert [name.zfill(2) for name in spec['spec'].split(':')[3].split(',')]==ids
    assert [r['id'] for r in rows if r['pair']=='AB']==ids
    for letter in ['A','B']:
        shots=sorted((folder/letter).glob('*.png'))
        assert [p.stem for p in shots]==ids
        for p in shots:include(folder,p,'camera')
    for p in sorted(folder.glob('repeat*/*.png')):include(folder,p,'repeat')
for folder in sorted((A/'run').iterdir()):
    if not folder.is_dir() or not (folder/'ok').is_file():continue
    if folder.name.endswith(('-lang','-water24','-repeat12','-reverse12','-fp16','-fog','-glass3','-g1')) or folder.name in ['Checked-landing-1-base','Checked-weather-1-base']:
        for path in sorted(folder.glob('*/*.png')): include(folder,path,'module')
    if folder.name=='Checked-motion-2-base':
        with (folder/'diff.csv').open() as f: flags={(r['id'],int(r['ms'])) for r in csv.DictReader(f) if int(r['gt8'])}
        for path in sorted(folder.glob('*/*.png')):
            i,t,_=path.stem.split('-')
            if (i,int(t)) in flags:include(folder,path,'motion')
for folder in sorted((A/'nora').iterdir()):
    if folder.name.endswith(('-strip-check','-strip-roof','-strip-late','-strip-later','-strip-control','-strip-delta0','-strip-delta1','-strip-delta2')):
        for i in [264,429,458,472,488,504,549,556,557,558,559]:
            p=folder/('frame-%04d.png'%i)
            if p.exists():include(folder,p,'Nora')
    if folder.name.endswith(('-dark-sea','-photo-orig','-photo-candidate','-photo-lake')):
        for i in range(1,5):
            p=folder/('%02d.png'%i)
            if p.exists():include(folder,p,'Nora')
assert len({r['file'] for r in frames})==len(frames)
assert sum(r['scope']=='camera' for r in frames)==224
save_csv(dest/'Images.csv',frames)
print('Actual output PNG',len(frames),sum(r['bytes'] for r in frames))
