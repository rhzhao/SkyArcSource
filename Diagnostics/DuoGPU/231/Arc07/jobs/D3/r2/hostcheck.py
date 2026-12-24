"""Read-only comparison of already captured Mac CSV and five numbered BGRA reads.
Does not run the app. Does not create, edit or display any image."""
from expect import A,D,J,rows,digest,save,table,phase_manifest
from collections import defaultdict
import json, struct, sys
import numpy as np
fixed=(211,325,490,565,610)
locked=tuple(int(x['serial']) for x in phase_manifest())
keys=['serial','page','first_index','end_index','index_bytes']
sha=digest(A/'bench219/F/daylight.metal')
W,H=1536,1081
def bits(x):return struct.pack('<f',float(x))
def arm_draws(arm,serials,rep):
    return [tuple(int(r[k]) for k in keys)+(rep,0) for r in rows(J/f'expected_{arm.lower()}.csv') if int(r['serial']) in serials]
def validate_draws(label,got,expected):
    if len(got)!=len(expected):raise ValueError((label,'length',len(got),len(expected)))
    for i,(actual,ref) in enumerate(zip(got,expected)):
        if actual!=ref:raise ValueError((label,'order or fields',i,actual,ref))
def trace(folder,arm,serials,rep,files):
    root=D/'maclab'/folder
    m=root/'platform.txt'
    meta=m.read_text().splitlines()
    assert meta[:2]==['Apple M5 Pro','Arc07']
    js=json.loads(meta[-1])
    assert js['requested']==js['actual']=='F' and js['partial']=='' and 'active=true' in js['rt']
    assert js['libs']['daylight']['sha256']==sha and js['libs']['daylight']['origin']=='F'
    files.extend([m,root/'routes.csv',root/'draws.csv',root/'observed.csv'])
    a=rows(root/'observed.csv')
    b=rows(root/'routes.csv')
    expected_keys=[(s,i,'read' if i==rep else 'warm') for s in serials for i in range(rep+1)]
    bykey=lambda r:(int(r['serial']),int(r['rep']),r['role'])
    assert list(map(bykey,a))==list(map(bykey,b))==expected_keys
    trace_rows=rows(root/'draws.csv')
    actual=[tuple(int(r[k]) for k in keys+['rep','alternate']) for r in trace_rows]
    validate_draws(folder,actual,arm_draws(arm,serials,rep))
    poses={int(r['serial']):r for r in rows(J/'replay1/poses.csv')}
    for o,r in zip(a,b):
        assert o['library']==r['library']=='2' and o['origin']=='F' and o['sha']==r['shader']==sha
        assert o['rt']==o['planar']=='true' and float(o['gpu_end'])>float(o['gpu_start'])>0
        assert r['mode']==arm and r['pages']=='22' and r['active_draws']==r['switches']=='0'
        p=poses[int(o['serial'])]
        assert all(bits(p[k])==bits(o[k]) for k in ['px','py','pz','eye_x','eye_y','eye_z'])
        assert abs(float(p['t'])-float(o['t']))<1.e-6
        if o['role']=='read' and rep==1:assert o['uploads']==o['charged']=='0'
    print(folder,len(serials),'points,',len(actual),'draws match all ordered page/range/width/rep/alternate fields')
    return a,actual
def negatives(known):
    failures=[]
    def reject(name,sample):
        try:validate_draws(name,sample,known)
        except ValueError as e:failures.append((name,str(e)));return
        raise ValueError('negative accepted '+name)
    reject('missing',known[:-1])
    reject('duplicate',known+[known[-1]])
    reject('order',[known[1],known[0]]+known[2:])
    for j,key in enumerate(keys+['rep','alternate']):
        q=known.copy()
        r=list(q[0]);r[j]+=1
        q[0]=tuple(r);reject('wrong_'+key,q)
    i=next(k for k,r in enumerate(known) if r[1]==3 and r[2]%2==1)
    q=known.copy();r=list(q[i]);r[2]-=1
    q[i]=tuple(r);reject('round_down_u16',q)
    reject('remerged',arm_draws('F',fixed,1))
    first=known[0]
    assert first[3]==known[1][2]
    q=known.copy();r0=list(q[0]);r1=list(q[1])
    r0[3]+=3;r1[2]+=3;q[:2]=[tuple(r0),tuple(r1)]
    reject('off_tile_preserve_triangles_order_and_draw_count',q)
    table('host_negative.csv','fault,first_rejection',failures)
    print('Rejected',len(failures),'receipt faults, including internally moved boundary with unchanged coverage')
def compare():
    specs=[('r2b-f','F',fixed,1),('r2b-f2','F',fixed,1),('r2b-tile','TILE',fixed,1),('r2b-f3','F',fixed,1),('r2c-f','F',locked,0)]
    files=[D/'tools/metalhost/branch.rs',D/'tools/metalhost/branch.py',D/'tools/metalhost/test.rs',
           A/'review.rs',A/'pipeline.rs',J/'expected_f.csv',J/'expected_tile.csv',J/'replay1/poses.csv',J/'hostcheck.py']
    captures=[trace(*s,files) for s in specs]
    assert len({digest(D/'maclab'/name/'platform.txt') for name,*_ in specs})==1
    assert all(float(captures[i][0][-1]['gpu_end'])<float(captures[i+1][0][0]['gpu_start']) for i in range(3))
    for ref in (1,2,3):
        for a,b in zip(captures[0][0],captures[ref][0]):
            assert all(a[k]==b[k] for k in ('serial','rep','role','rt','planar','uploads','charged','t','eye_x','eye_y','eye_z','px','py','pz'))
    negatives(captures[2][1])
    assert 'BGRA8Unorm_sRGB' in (A/'pipeline.rs').read_text()
    assert '&targets.color,' in (A/'review.rs').read_text()
    ledger=[];diff=[];changed=[]
    for ordinal,s in enumerate(fixed,1):
        data=[]
        for name,arm,_,rep in specs:
            src=D/'maclab'/name/f'{s}-{rep:04}.bgra'
            files.append(src)
            assert src.stat().st_size==W*H*4
            data.append(np.fromfile(src,dtype='u1').reshape(H,W,4))
            ledger.append((f'{ordinal:02}',s,name,arm,src.name,digest(src)))
        a,f,t,b,extra=data
        assert np.array_equal(a,f) and np.array_equal(f,b),('F/F mismatch',s)
        assert np.array_equal(f,extra),('cross-profile F mismatch',s)
        delta=t.astype('i2')-f.astype('i2')
        peak=np.abs(delta).max(axis=2)
        yy,xx=np.nonzero(peak)
        n=len(xx)
        alpha=np.count_nonzero(delta[:,:,3])
        peak_xy=['',''] if not n else list(reversed(np.unravel_index(int(peak.argmax()),peak.shape)))
        first_xy=['',''] if not n else [xx[0],yy[0]]
        changed.append([f'{ordinal:02}',s,n,f'{100*n/(W*H):.8f}',int(peak.max()),*peak_xy,*first_xy,
                        np.count_nonzero(peak>2),np.count_nonzero(peak>8),alpha])
        for y,x in zip(yy,xx):
            diff.append((f'{ordinal:02}',s,x,y,*f[y,x],*t[y,x],*delta[y,x],peak[y,x]))
    table('host_readbacks.csv','fixed,serial,folder,arm,file,sha256',ledger)
    table('host_difference.csv','fixed,serial,pixels,percent,max_channel,peak_x,peak_y,first_x,first_y,over2,over8,alpha_changed',changed)
    table('host_signed.csv','fixed,serial,x,y,f_b,f_g,f_r,f_a,tile_b,tile_g,tile_r,tile_a,d_b,d_g,d_r,d_a,max_abs',diff)
    save('host_inputs.sha256',''.join(f'{digest(p)}  {p}\n' for p in files))
    print((J/'host_difference.csv').read_text())
    print('TILE same-image test:', 'REJECT' if diff else 'no counterexample in sampled images',len(diff),'changed pixels')
if __name__=='__main__':compare()
