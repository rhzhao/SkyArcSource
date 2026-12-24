"""Offline N10. Read archived DYN pairs + small BGRA samples. Writes JSON to stdout only."""
import os
for key in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OMP_NUM_THREADS'):
    os.environ[key]='1'
import argparse, csv, hashlib, json, re
from pathlib import Path
import numpy as np

D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
OUT=D/'jobs/DYN/out'
DEFAULT='q1-Ss2audit-obs-forward'
SHOTS='dome-dusk dome-day dome-dusk-relit dome-flip dome-dusk-unflip lake-dusk lake-day east-dusk east-day east-flip east-dusk-unflip dome-dusk-fresh'.split()

def require(test,why):
    if not test:
        raise ValueError(why)

def read(path):
    with path.open() as fh:
        return list(csv.DictReader(fh))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def measure(a,b):
    delta=b.astype(np.int16)-a
    peak=np.abs(delta).max(axis=2)
    y,x=np.nonzero(peak)
    vals=peak[y,x]
    def count(test):
        return int(np.count_nonzero(test))
    h,w=peak.shape
    # Independent edge proxy. Only A and its immediate four neighbours, no wrapping.
    contrast=np.zeros_like(peak)
    for axis in (0,1):
        contrast=contrast.swapaxes(0,axis)
        jump=np.abs(np.diff(a[:,:,:3].swapaxes(0,axis).astype(np.int16),axis=0)).max(axis=2)
        np.maximum(contrast[1:],jump,out=contrast[1:])
        np.maximum(contrast[:-1],jump,out=contrast[:-1])
        contrast=contrast.swapaxes(0,axis)
    edge=contrast>=16
    bins=(6,8)
    def grid(t):
        return np.histogram2d(y[t],x[t],bins=bins,range=((0,h),(0,w)))[0].astype(int).tolist()
    idx=int(vals.argmax()) if len(vals) else None
    high=vals>=16
    m=peak!=0
    # Number also changed within the same aligned pair, versus pair displaced by 1.
    def paired(axis,start):
        mat=m.swapaxes(0,axis)
        pairs=(len(mat)-start)//2
        block=mat[start:start+2*pairs]
        return 2*count(block[::2]&block[1::2])
    summary=dict(n=len(vals),bbox=[int(x.min()),int(y.min()),int(x.max()),int(y.max())] if len(vals) else [],
        one=count(vals==1),ge8=count(vals>=8),ge16=count(high),alpha=count(delta[:,:,3]),
        positive=(delta>0).sum((0,1)).tolist(),negative=(delta<0).sum((0,1)).tolist(),
        edge_base=count(edge),edge_n=count(edge[y,x]),edge_ge16=count(edge[y[high],x[high]]),
        paired_xy=[[paired(axis,start) for start in (0,1)] for axis in (1,0)],
        grid=grid(vals>0),grid_ge16=grid(high),max=int(peak.max()),
        raw_sha256=[digest(a),digest(b)],delta_sha256=digest(delta.astype('<i2',copy=False)))
    if idx is not None:
        i,j=int(y[idx]),int(x[idx])
        summary['first_peak']=[j,i,a[i,j].tolist(),b[i,j].tolist()]
    return summary,m

def inspect(label,shots):
    require(re.fullmatch('[A-Za-z0-9_-]+',label),label)
    path=OUT/label
    log=(OUT.parent/(label+'.log')).read_text()
    require((path/'failures.txt').is_file() and 'test result:' in log,'incomplete run')
    pairs=read(path/'pairs.csv')
    dims={r['kind']:(int(r['h']),int(r['w']),4) for r in read(path/'dims.csv')}
    require(dims=={'color':(1081,1536,4),'mirror':(541,768,4)},dims)
    cross=[r for r in pairs if r['check']=='A:cross']
    require([r['shot'] for r in cross]==SHOTS,'wrong shot order')
    failures=[r for r in pairs if r['expect']=='equal' and r['pass']!='true']
    misses=re.findall(r'^(mismatch-\d+) check=(\S+) shot=(\S+) bounds=(\S+)',log,re.M)
    require([(x[1],x[2],x[3]) for x in misses]==[(r['check'],r['shot'],r['bbox']) for r in failures],'log/pair disagreement')
    tags={(key,shot):tag for tag,key,shot,_ in misses}
    eq={}
    for kind in ('cross','same-orig','same-alt'):
        subset=[r for r in pairs if r['check'].endswith(':'+kind)]
        eq[kind]={'pairs':len(subset),'failed':sum(r['pass']!='true' for r in subset),
                  'color':sum(int(r['diff_px']) for r in subset),'mirror':sum(int(r['mirror_px']) for r in subset)}
    data=dict(label=label,eq=eq,equal_total=sum(r['expect']=='equal' for r in pairs),equal_failed=len(failures),
        same_noise=[r for r in failures if ':same-' in r['check']],samples={},
        snapshots=re.findall(r'^(?:SS07|DYN31) snapshot .*$',log,re.M),
        test_result=re.findall(r'^test result: .*$',log,re.M),
        cross_A={r['shot']:[int(r['diff_px']),int(r['mirror_px'])] for r in cross})
    counters=[]
    slots={}
    scenes=[r['check'].split(':')[0] for r in pairs if r['check'].endswith(':cross') and r['shot']==SHOTS[0]]
    for scene in scenes:
        for kind in eq:
            require([r['shot'] for r in pairs if r['check']==scene+':'+kind]==SHOTS,(scene,kind))
    for scene,slot,active,body in re.findall(r'^SS07 slot (\S+) (\d) (true|false)\n(.*?)(?=^SS07 (?:slot|extra)|\Z)',log,re.M|re.S):
        slots.setdefault(scene,[]).append((int(slot),active=='true'))
        rows=re.findall(r'^SS07 frame (\d+) (\S+) ([0-9 ]+)$',body,re.M)
        require([int(i) for i,lib,v in rows]==list(range(12)),(scene,slot))
        for i,lib,v in rows:
            vals=list(map(int,v.split()))
            require(len(vals)==8 and lib==('daylight' if int(i) in [1,6,8] else 'clear_dusk'),(i,lib,v))
            if active=='true':
                counters.append(vals)
            else:
                require(not any(vals),'unexpected control atomics')
    require(len(counters)==2*len([r for r in pairs if r['check'].endswith(':cross')]),'missing slots')
    require(set(slots)==set(scenes) and all(s in [list(enumerate([False,True,True,False])),list(enumerate([True,False,False,True]))] for s in slots.values()),slots)
    data['order']={k:''.join('B' if x else 'A' for _,x in v) for k,v in slots.items()}
    data['alt_counters']=np.array(counters,dtype=np.int64).sum(0).tolist()
    data['alt_nonzero_frames']=sum(bool(c[0]) for c in counters)
    masks={}
    quick=(path/'raw-0-orig.bgra').is_file()
    for scene,index in shots:
        shot=SHOTS[index]
        key=scene+':cross'
        r,=[r for r in pairs if (r['check'],r['shot'])==(key,shot)]
        if quick:
            require(scene=='A' and index<2,'quick stores only A shots 0 and 1')
            base=[f'raw-{index}-{s}' for s in ('orig','alt')]
        else:
            if (key,shot) not in tags:
                require(r['pass']=='true' and r['diff_px']==r['mirror_px']=='0','missing failure files')
                data.setdefault('no_raw',[]).append(key+'/'+shot)
                continue
            tag=tags[key,shot]
            base=[tag+'-'+s for s in 'AB']
        for kind,field in [('color','diff_px'),('mirror','mirror_px')]:
            ext=('-mirror' if kind=='mirror' else '')+'.bgra'
            files=[x+ext for x in base]
            a,b=[np.fromfile(path/x,np.uint8).reshape(dims[kind]) for x in files]
            rec,mask=measure(a,b)
            require(rec['n']==int(r[field]),files)
            if kind=='color':
                require((';'.join(map(str,rec['bbox'])) or '-')==r['bbox'],files)
            name='/'.join((scene,shot,kind))
            data['samples'][name]=dict(files=files,**rec)
            masks[name]=mask
    return data,masks

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('labels',nargs='*',help='q1 run names, first is mask reference')
    ap.add_argument('--sample',default='A:0,A:1',help='scene:shot-index, comma separated')
    args=ap.parse_args()
    shots=[(s,int(i)) for s,i in (x.split(':') for x in args.sample.split(','))]
    require(1<=len(shots)<=8 and all(0<=i<12 for s,i in shots),'limit to eight sample pairs')
    result=[]
    for label in args.labels or [DEFAULT]:
        row,masks=inspect(label,shots)
        if not result:
            reference=masks
        else:
            row['mask_intersection_with_first']={k:int((v&reference[k]).sum()) for k,v in masks.items() if k in reference}
        result.append(row)
    print(json.dumps(result,indent=2))

if __name__=='__main__':
    main()
