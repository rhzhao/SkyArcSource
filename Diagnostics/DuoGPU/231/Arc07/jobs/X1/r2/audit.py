"""CPU-only verifier for X1-R2 outputs. Never opens a Metal device or emits GPU-like files."""
import argparse
import csv
import io
import json
from pathlib import Path
import struct
import numpy as np
from prepare import ROOT,X,T,N,G,MAGIC,VERTEX,sha,checksum,f,x1
import extract

ARMS=('direct0','retain','record16','bc3','bc2','direct1')
PAIRS=(('direct1','direct0'),('retain','direct0'),('record16','retain'),
       ('record16','direct0'),('bc3','direct0'),('bc2','direct0'),('bc2','bc3'))
COLUMNS=('coverage','source','d32','rgb_or_bary','raw_bits','rounded','branch','frag_or_estimated_z')
F=np.float32
U=np.uint32
I=np.int32
H,W=f.H,f.W

def source_input():
    data=(ROOT/'source.bin').read_bytes()
    meta=json.loads((ROOT/'source.json').read_text())
    assert len(data)==2813384 and sha(data)==meta['sha256']=='4aa49b24335d55346c427129b9fc1f403388426d75973678bfe8bb13c63d7c4e'
    assert checksum(data)==meta['fnv1a64']=='58c15fb58eef29b1'
    assert struct.unpack_from('<8s6I',data)==(MAGIC,N,T,G,W,H,24)
    sections=meta['sections']
    def decode(section,dtype):
        sec=sections[section]
        start=sec['offset']
        raw=data[start:start+sec['length']]
        assert sha(raw)==sec['sha256']
        return np.frombuffer(raw,dtype)
    camera=decode('camera','<f4').reshape(6,4)
    draws=decode('ranges','<u4').reshape(G,4)
    verts=decode('vertices',VERTEX)
    indices=decode('indices','<u4').reshape(T,3)
    keys=decode('keys','<u4')
    assert len(verts)==N and indices.max()<N
    assert len(keys)==T and (np.diff(keys.astype(np.int64))>0).all()
    assert np.all((keys&0xffffff)!=0)
    refs=np.zeros(T,U)
    wrong=np.zeros(T,U)
    for d,(start,count,pg,draw) in zip(meta['draws'],draws):
        assert list(map(int,(start,count,pg,draw)))==[d[k] for k in ('base','count','page','draw')]
        primitive=np.arange(count,dtype=U)
        # Hardware primitive_id starts at zero for each compact indexed draw.
        refs[start+primitive]=keys[start+primitive]
        assert np.all(keys[start+primitive]>>24==pg)
        source_first=((keys[start+primitive]&0xffffff)-1)*3
        assert source_first.min()>=d['first_index'] and source_first.max()+3<=d['end_index']
        wrong[start+primitive]=keys[primitive]
    np.testing.assert_array_equal(refs,keys)
    assert np.any(wrong!=keys)
    v=verts[indices]
    xyz=v['xyz']-camera[0,:3]
    local=xyz-camera[1,:3]
    def axis(k):
        prod=local*camera[k,:3]
        return (prod[:,:,0]+prod[:,:,1])+prod[:,:,2]
    w=axis(4)
    clip_x=axis(2)*camera[5,0]
    clip_y=axis(3)*camera[5,1]
    xy=np.stack([(1.+clip_x/w)*768.-704.,(1.-clip_y/w)*540.5-640.],axis=2)
    paint=np.empty((T,3,4),F)
    paint[:,:,0]=v['u']
    paint[:,:,1:3]=v['vw'].astype(F)/1024.
    paint[:,:,3]=v['nt'][:,:,3]
    assert not v['nt'][:,:,:3].any() and (paint[:,:,3]==paint[:,0:1,3]).all()
    def pad(a):
        return np.concatenate((np.zeros_like(a[:1]),a))
    s=dict(page=pad((keys>>24).astype(I)),first=pad((((keys&0xffffff)-1)*3).astype(I)),
           crop=np.array([704,640],I),origin=camera[0,:3],eye=camera[1,:3],
           tag=pad(paint[:,0,3].astype(I)),xy=pad(xy),w=pad(w),paint=pad(paint),p=pad(xyz))
    s.update(extract.raster(s))
    canonical=f.load()
    assert x1.frozen_input(canonical)
    for key,a in s.items():
        assert a.dtype==canonical[key].dtype and a.tobytes()==canonical[key].tobytes(),key
    return s,keys

def proxy(s):
    r=f.reference(s)
    visible=r['vis']>=0
    index=r['vis'][visible]
    direct=f.attrs(s,index)
    cap=x1.capture(s)
    assert cap.record[:,:,0].tobytes()==x1.source_ids(s)[r['id']].tobytes()
    d32=r['depth'].view(U)
    def model(attr,bary):
        record=np.zeros((H,W,4),U)
        detail=np.zeros_like(record)
        record[:,:,0]=cap.record[:,:,0]
        record[visible,1:]=attr['base'].view(U)
        detail[visible,0]=attr['raw'].view(U)
        detail[visible,1]=np.rint(attr['raw']).astype(U)
        detail[visible,2]=attr['branch'].view(U)
        estimate=(bary*(F(.55)/s['w'][attr['id']])).sum(1,dtype=F)
        detail[visible,3]=estimate.view(U)
        return dict(record=record,depth=d32,detail=detail)
    origin=model(direct,s['bc'][index])
    assert origin['detail'][:,:,3].tobytes()==d32.tobytes()
    data={'direct0':origin,'direct1':origin,
          'retain':dict(record=cap.record,detail=origin['detail'],depth=d32),
          'record16':dict(record=cap.record,depth=d32)}
    for name,kind in [('bc3','X1'),('bc2','bc2')]:
        _,attrs=x1.resolve(s,cap,kind)
        bary=cap.record[visible,1:].view(F).copy()
        if name=='bc2': bary[:,2]=(1.-bary[:,0])-bary[:,1]
        data[name]=model(attrs,bary)
    return data

def validate(name,data,keys):
    key=data['record'][:,:,0]
    z=data['depth'].view(F)
    live=key!=0
    assert live.any() and (~live).any()
    assert np.isin(key[live],keys).all(),name
    assert np.isfinite(z).all() and ((z[live]>0)&(z[live]<=1)).all()
    assert np.array_equal(z>0,live) and not data['depth'][~live].any()
    assert not data['record'][~live].any()
    assert np.isfinite(data['record'][live,1:].view(F)).all()
    assert ('detail' in data)==(name!='record16')
    if 'detail' in data:
        flds=data['detail']
        assert not flds[~live].any()
        raw=flds[live,0].view(F)
        assert np.isfinite(raw).all() and np.isfinite(flds[live,3].view(F)).all()
        # Independent from the MSL branch function. Round first only for the
        # material registry. The raw exact comparisons govern F wall/metal paths.
        np.testing.assert_array_equal(np.rint(raw).astype(U),flds[live,1])
        np.testing.assert_array_equal(f.branch(raw),flds[live,2].view(I))
    return int(live.sum())

def compare(a,b):
    left=a['record'];right=b['record']
    lk=left[:,:,0];rk=right[:,:,0]
    masks=[(lk!=0)!=(rk!=0),lk!=rk,a['depth']!=b['depth'],(left[:,:,1:]!=right[:,:,1:]).any(2)]
    if 'detail' in a and 'detail' in b:
        masks.extend((a['detail']!=b['detail']).transpose(2,0,1))
    return dict(zip(COLUMNS,masks))

def comparison_table(data):
    rows={}
    for one,two in PAIRS:
        masks=compare(data[one],data[two])
        if (one in ('record16','retain'))!=(two in ('record16','retain')):
            del masks['rgb_or_bary']
        rows[one+'-'+two]={k:int(m.sum()) for k,m in masks.items()}
    return rows

def inspect(data,keys,s):
    checked={name:validate(name,data[name],keys) for name in ARMS}
    rows=comparison_table(data)
    if any(rows['direct1-direct0'].values()): raise ValueError('Unstable direct pair')
    direct=data['direct0']
    origin=direct['record'][:,:,0]
    live=origin!=0
    def counts(a):
        return {str(int(k)):int(n) for k,n in zip(*np.unique(a,return_counts=True))}
    def owner(k):
        return dict(page=int(k)>>24,first=((int(k)&0xffffff)-1)*3) if k else None
    def point(frame,y,x):
        cells=data[frame]
        key=cells['record'][y,x,0]
        out=dict(source=owner(key),depth_bits=f"{cells['depth'][y,x]:08x}")
        if 'detail' in cells:
            d=cells['detail'][y,x]
            out.update(raw_bits=f'{d[0]:08x}',rounded=int(d[1]),branch=int(d[2].view(I)))
        return out
    witnesses={}; hist={}
    for name in ('direct0','retain','bc3','bc2'):
        arm=data[name]
        key=arm['record'][:,:,0]
        active=key!=0
        tag=s['tag'][np.searchsorted(keys,key[active])+1]
        raw=arm['detail'][active,0].view(F)
        branch=arm['detail'][active,2].view(I)
        zdelta=arm['detail'][:,:,3]!=arm['depth']
        twos=arm['detail'][:,:,3].astype(np.int64)-arm['depth'].astype(np.int64)
        hist[name]=dict(tags=counts(tag),branches=counts(branch),
            raw_not_exact_by_tag=counts(tag[raw!=tag]),rounded_not_tag=int((np.rint(raw)!=tag).sum()),
            z_field_different_from_preserved_d32=int(zdelta.sum()),
            max_abs_z_field_ulp_vs_d32=int(abs(twos).max()))
    for one,two in PAIRS:
        a,b=data[one],data[two]
        masks=compare(a,b)
        key=one+'-'+two
        examples={}
        for field in ('coverage','source','d32','raw_bits','branch','rgb_or_bary'):
            if field not in rows[key] or not rows[key][field]: continue
            y,x=np.argwhere(masks[field])[0]
            examples[field]=dict(x=int(x+704),y=int(y+640),candidate=point(one,y,x),reference=point(two,y,x))
        if examples: witnesses[key]=examples
    bc=data['record16']['record']
    w=bc[bc[:,:,0]!=0,1:].view(F)
    p=(F(1.)-w[:,0])-w[:,1]
    q=F(1.)-(w[:,0]+w[:,1])
    bary=dict(sum_max_deviation=float(np.abs(w.sum(1)-1).max()),
              outside_unit=int(((w<0)|(w>1)).any(1).sum()),
              third_diff_if_cpu_left_associative=int((p.view(U)!=w[:,2].view(U)).sum()),
              third_diff_if_cpu_right_associative=int((q.view(U)!=w[:,2].view(U)).sum()))
    transitions={}
    for one,two in (('bc3','direct0'),('bc2','direct0'),('bc2','bc3')):
        a,b=data[one],data[two]
        old=b['detail'][:,:,2].view(I);new=a['detail'][:,:,2].view(I)
        shared=(a['record'][:,:,0]==b['record'][:,:,0])&(b['record'][:,:,0]!=0)
        changed=shared&(old!=new)
        pairs=np.column_stack((old[changed],new[changed]))
        transitions[one+'-'+two]={f'{x}->{y}':int(n) for (x,y),n in zip(*np.unique(pairs,axis=0,return_counts=True))}
    return dict(covered=checked,comparisons=rows,by_arm=hist,barycentric=bary,
                branch_transitions_same_source=transitions,witnesses=witnesses,
                direct_winning_sources=int(np.unique(origin[live]).size))

def parse_hardware(folder,keys,s):
    folder=folder.resolve(strict=True)
    stamp=dict(line.split('=',1) for line in (folder/'complete.txt').read_text().splitlines())
    assert stamp['input_fnv1a64']==checksum((ROOT/'source.bin').read_bytes())
    assert stamp['metal_fnv1a64']==checksum((ROOT/'probe.metal').read_bytes())
    assert stamp['finish']=='readback_only' and stamp['direct_repeat_stable']=='true'
    assert stamp['viewport']=='1536x1081' and stamp['crop']=='704,640,128,96'
    runs=list(csv.DictReader(io.StringIO((folder/'runs.csv').read_text())))
    assert tuple(row['arm'] for row in runs)==ARMS
    data={}; digests={}
    for j,(name,row) in enumerate(zip(ARMS,runs)):
        assert int(row['step'])==j
        parsed={}
        for k in ('record','detail','depth'):
            file=f'{name}.{k}.raw'
            if name=='record16' and k=='detail':
                assert not row[k+'_fnv1a64'] and not (folder/file).exists()
                continue
            buf=(folder/file).read_bytes()
            assert checksum(buf)==row[k+'_fnv1a64'],file
            digests[file]=sha(buf)
            shape=(H,W) if k=='depth' else (H,W,4)
            parsed[k]=np.frombuffer(buf,'<u4').reshape(shape)
        assert int(row['covered'])==int((parsed['record'][:,:,0]!=0).sum())
        data[name]=parsed
    stats=inspect(data,keys,s)
    rows=list(csv.DictReader(io.StringIO((folder/'compare.csv').read_text())))
    assert [r['compare'] for r in rows]==list(stats['comparisons'])
    for r in rows:
        target=stats['comparisons'][r['compare']]
        assert {k:int(r[k]) for k in COLUMNS if r[k]!=''}==target,r
    control=proxy(s)['direct0']
    hypothesis={field:int(mask.sum()) for field,mask in compare(data['direct0'],control).items()}
    stats.update(role='controller_mac_hardware_readback',directory=str(folder),stamp=stamp,
                 hardware_direct_vs_cpu_proxy_diagnostic_only=hypothesis,raw_sha256=digests)
    return stats

def cpu_checks():
    s,keys=source_input()
    data=proxy(s)
    stats=inspect(data,keys,s)
    rows=stats['comparisons']
    assert not any(rows['bc3-direct0'].values())
    assert not any(rows['retain-direct0'].values())
    assert not any(rows['record16-retain'].values())
    assert rows['bc2-direct0']['branch']==682 and rows['bc2-direct0']['raw_bits']==690
    assert stats['covered']['direct0']==9781
    r=data['direct0']
    def clone(): return {k:v.copy() for k,v in r.items()}
    def reject(broken):
        try: validate('direct0',broken,keys)
        except (AssertionError,ValueError): return
        raise AssertionError('corruption accepted')
    y,x=np.argwhere(r['record'][:,:,0]!=0)[0]
    broken=clone();broken['record'][y,x,0]=0xffffffff;reject(broken)
    broken=clone();broken['detail'][y,x,0]=0x7fc00000;reject(broken)
    broken=clone();broken['detail'][y,x,1]^=U(1);reject(broken)
    broken=clone();broken['detail'][y,x,2]^=U(1);reject(broken)
    broken=clone();broken['depth'][y,x]=0;reject(broken)
    broken=clone();broken['record'][:]=0;reject(broken)
    # Same-page, same-material key alias. Valid range and tag do not authorize identity.
    alias=clone()
    sy,sx=717-640,710-704
    assert alias['record'][sy,sx,0]==(18<<24)|(609690//3+1)
    alias['record'][sy,sx,0]=(18<<24)|(607920//3+1)
    validate('direct0',alias,keys)
    masks=compare(alias,r)
    assert int(masks['source'].sum())==1 and not any(np.any(masks[k]) for k in masks if k!='source')
    d=dict(data,direct1=alias)
    try: inspect(d,keys,s)
    except ValueError as e: assert str(e)=='Unstable direct pair'
    else: raise AssertionError('unstable direct pair accepted')
    altered=clone();altered['depth'][y,x]^=U(1)
    assert compare(altered,r)['d32'].sum()==1
    stats.update(role='cpu_in_memory_selftest_only',triangle_count=T,vertex_count=N,
                 packed_depth_matches=50257,corruptions_rejected=6,alias_detected=True,
                 unstable_direct_rejected=True,d32_one_bit_detected=True)
    return stats

def main():
    cli=argparse.ArgumentParser()
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--cpu',action='store_true')
    mode.add_argument('--read',nargs='+',type=Path,help='read completed controller output directories only')
    args=cli.parse_args()
    if args.cpu:
        answer=cpu_checks()
    else:
        s,keys=source_input()
        runs=[parse_hardware(folder,keys,s) for folder in args.read]
        if len(runs)==1: answer=runs[0]
        else:
            assert len({r['directory'] for r in runs})==len(runs)
            first=runs[0]
            assert all(r['stamp']['device']==first['stamp']['device'] for r in runs)
            differences=[[name for name,h in first['raw_sha256'].items() if r['raw_sha256'][name]!=h] for r in runs[1:]]
            answer=dict(runs=runs,changed_raw_files_vs_first=differences,
                        repeatable=not any(differences))
    print(json.dumps(answer,indent=2,sort_keys=True,ensure_ascii=False))
if __name__=='__main__': main()
