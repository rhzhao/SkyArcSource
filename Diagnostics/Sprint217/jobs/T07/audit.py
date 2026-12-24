"""Read-only Sprint217 Checked q2 evidence audit. Never launches a renderer."""
from pathlib import Path
import csv,hashlib,json,struct
D=Path(__file__).resolve().parents[2]
CLEAR='211 clear elided mirror'
def require(value,detail):
    if not value:raise ValueError(detail)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return list(csv.DictReader(p.read_text().splitlines()))
def events(log,expected):
    got=[]
    for line in log.splitlines():
        if 'clear elided' in line or line.startswith('SEA '):got.append(line)
        elif line.startswith('211 ') and ' serial=' in line:got.append(line.split(' serial=')[0]+' serial='+line.split(' serial=')[1].split()[0])
    require(len(got)==len(expected),('event count',len(got),len(expected)))
    for i,(a,b) in enumerate(zip(got,expected)):
        require(a==b,('event mismatch',i,a,b))
def audit(mode):
    p=D/'run'/f'Checked-{mode}-2-base'
    config=json.loads((p/'inputs.json').read_text())
    ids={'photo':list(range(1,57)),'motion':[27,20,21,28,9,10,23,24],'weather':[27,20,21,28,10,24]}[mode]
    require(config['spec']==f"Checked:{mode}:2:"+','.join('%02d'%i for i in ids)+':base',mode)
    require((config['base'],config['left_sea'],config['right_sea'])==('AA',0,1),mode)
    require(config['binary']=='c533b2285da6df50c042ad059c54c4c53334114f89471ac7d7ff0406876d2c56',mode)
    for key,path in [('sources','proof/M03stable'),('control','baseline')]:
        require(sha(D/path/'hardware.metal')==config[key]['hardware.metal'],key)
    log=(p/'log').read_text()
    require((p/'ok').exists() and all(t in log for t in ('test result: ok. 1 passed; 0 failed','2853x2007','hardware RT • 5038538 triangles')),mode)
    raw,diff=read(p/'raw.csv'),read(p/'diff.csv')
    expected=[];names={k:set() for k in ['A','B','repeatAA','repeatBB']}
    n=0
    for i in ids:
        id='%02d'%i
        sequence=[(0,0),(1,0),(2,0),(0,1),(0,2),(0,3),(0,0)] if mode=='weather' else [(0,0)]*((40 if i==28 else 16) if mode=='motion' else 1)
        for j,(w,v) in enumerate(sequence):
            ms=int(raw[n]['ms'])
            if mode=='photo':anchors[i]=ms
            want=round((234+j)*1000/30) if i==28 and mode=='motion' else anchors[i]+(round((j-8)*1000/30) if mode=='motion' else 0)
            require(ms==want,(id,ms,want))
            file=id+'.png' if mode=='photo' else f'{id}-{ms:05}-{j if mode=="weather" else 0}.png'
            for arm in 'AB':names[arm].add(file)
            hidden=i in (10,24,38,52) and v<2
            for s,arm in enumerate('ABBA'):
                r,d=raw[n],diff[n]
                for row in (r,d):
                    require([row[k] for k in 'id ms weather vis lib quality'.split()]==[id,str(ms),str(w),str(v),'hardware','2'],(mode,n,row))
                skip=hidden and arm=='B'
                require([r[k] for k in 'rep slot arm frame serial pending sea skip'.split()]==['0',str(s),arm,'0',str(n+1),'false',str(int(arm=='B')),str(int(skip))],(mode,n,r))
                if skip:expected.append(CLEAR)
                if arm=='B':expected.append(f'SEA {id} {ms} B {s} skip={str(skip).lower()}')
                pair=['AA','BB','AB','AB2'][s]
                require(d['pair']==pair,(n,pair))
                if s<2 and int(d['n']):names['repeat'+pair].add(file)
                n+=1
        expected.append(f'211 {id} serial={n}')
        if mode=='weather' and i in (10,24,27):
            for arm in 'AB':
                x,y=[sha(p/arm/f'{id}-{ms:05}-{j}.png') for j in (0,6)]
                print(id,arm,'clear-return',x,y,x==y)
                require(x==y,('endpoint changed',id,arm))
    require(len(raw)==len(diff)==n,n)
    events(log,expected)
    for folder,want in names.items():
        require({f.name for f in (p/folder).glob('*.png')}==want,(mode,folder))
        for f in want:
            with (p/folder/f).open('rb') as fp:
                require(fp.read(24)==b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR'+struct.pack('>II',2853,2007),f)
                fp.seek(-12,2)
                require(fp.read()==b'\0\0\0\0IEND\xaeB\x60\x82',f)
    print(mode,n,'raw rows',expected.count(CLEAR),'ordered clear events', {k:len(v) for k,v in names.items()})
    if mode=='weather':
        for fault,bad in [('missing',log.replace(CLEAR+'\n','',1)),('wrong slot',log.replace('B 1 skip=true','B 2 skip=true',1)),('moved same count',log.replace(CLEAR+'\n','',1).replace('SEA 27',CLEAR+'\nSEA 27',1))]:
            try:events(bad,expected)
            except ValueError as e:print('REJECT',fault,e)
            else:raise ValueError('missed '+fault)
anchors={}
for m in ('photo','weather','motion'):audit(m)
for p in sorted((D/'nora').glob('*/raw.csv')):
    rows=read(p)
    if not rows:continue
    print('Nora inventory only',p.parent.name,len(rows),'q',sorted({r['quality'] for r in rows}),'proof/skip/planar totals',*[sum(int(r[k]) for r in rows) for k in ('proof','skip','planar')])
