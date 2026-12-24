"""Small static counterexamples and selected columns of existing 219 logs only."""
from collections import Counter,defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import zlib

D=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02')
OLD=D/'jobs/05/R1/V1'
BASE=D/'baseline/src218/graphics'
CUT=D/'images/b219/cut219.csv'


def csv_rows(file):
    with file.open(newline='') as f:
        return list(csv.DictReader(f))


def pairs():
    rows=csv_rows(CUT)
    cases=[]
    for period in ('0','1'):
        arm=[r for r in rows if r['period']==period and r['q']=='1']
        x=[r for r in arm if r['arm']=='VS']
        assert len(x)==5 and len(set(r['run'] for r in x))==1
        data=Path(x[0]['path']).parent
        a=sorted(set(Path(r['path']).parent for r in arm if r['arm']=='A'))
        assert len(a)==5 and all(r['a_samples']=='5' for r in x)
        out=dict(period=period,run=x[0]['run'],beyond=sum(int(r['beyond']) for r in x),
                 changed=sum(int(r['changed']) for r in x),peak=max(int(r['peak']) for r in x),
                 over8=sum(int(r['over8']) for r in x))
        out['by_photo']=[(r['image'],r['a_hashes'],r['a_unstable'],r['beyond'],r['excess'],r['position']) for r in x]
        # Ignore time measurements. Only compare the frozen path and frame state.
        diffs={}
        for file,fields in [
            ('route218','serial library library_sha256 library_origin resources planar hidden_sea'),
            ('nora','serial id t cx cy cz agl gear shot aircraft throttle'),
            ('flight','id period scene city t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h status interrupted mist_test full_mirror weather')]:
            b=csv_rows(data/(file+'.csv'))
            assert len(b)==690
            if file=='route218':
                assert all(r['arm']=='VS' and r['candidates']==r['candidate_tris']=='0' for r in b)
                empty=[int(r['serial']) for r in b if r['batches']=='0']
                out['zero_batches']=dict(count=len(empty),first=empty[0],last=empty[-1])
                assert empty==list(range(652,691))
                out['vs_min_max_batches']=[min(int(r['batches']) for r in b),max(int(r['batches']) for r in b)]
            counts=Counter()
            for base in a:
                ref=csv_rows(base/(file+'.csv'))
                assert len(ref)==len(b)
                for r,s in zip(ref,b):
                    counts.update(k for k in fields.split() if r[k]!=s[k])
            diffs[file]=dict(counts)
        out['field_differences_5x690']=diffs
        cases.append(out)
    return cases


def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]


def split():
    # Replay only atlas150/01. Reproduce 218's sorted parent tags, first
    # corner bins and original source indices, never any draw or rendering.
    blob=(BASE/'assets/atlas150/01.z').read_bytes()
    raw=zlib.decompress(blob)
    assert raw[:8]==b'KOVIK005'
    faces,nv,ni=struct.unpack_from('<3I',raw,8)
    assert nv<1000000
    ptr,v=20,0
    tiles=defaultdict(list)
    for face in range(faces):
        n,detail,k=raw[ptr:ptr+3]
        x,y,z=struct.unpack_from('<3f',raw,ptr+6)
        ptr+=6+n*12+12*int(24<=k<=27)
        assert n in (3,4) and detail<=3 and k<128
        key=(detail,math.floor(f32(x/448)),math.floor(f32(z/448)))
        tiles[key].append((v,n,k,face))
        v+=n
    assert v==nv
    recorded=[r for r in csv_rows(OLD/'port.csv') if r['packet']=='01' and float(r['sample'])==5.]
    assert len(tiles)==39 and len(recorded)==129
    index=bytearray()
    spans=[]
    for tile,key in enumerate(sorted(tiles)):
        parent=len(index)//4
        markers={}
        for first,n,k,face in tiles[key]:
            markers[len(index)//4]=(face,k)
            index.extend(struct.pack('<III',first,first+1,first+2))
            if n==4:
                index.extend(struct.pack('<III',first,first+2,first+3))
        end=len(index)//4
        slots=[(int(r['first']),int(r['count'])) for r in recorded if int(r['tile'])==tile]
        cursor=parent
        slices=[]
        for first,count in slots:
            assert first==cursor and first in markers and count%3==0 and count>0
            cursor+=count
            slices.append(index[4*first:4*cursor])
        assert cursor==end and b''.join(slices)==index[parent*4:end*4]
        if tile==2:
            spans=dict(tile=tile,bin=key,reach=['infinite',2500,5000,10000][key[0]],A=[parent,end],
                VS=[[a,a+b] for a,b in slots],first_face_material=[markers[a] for a,_ in slots],
                digest=sha256(index[4*parent:4*end]).hexdigest(),
                material_faces=dict(Counter(k for _,_,k,_ in tiles[key])))
    assert len(index)==4*ni and spans
    assert spans["first_face_material"][1:]==[(20092,33),(34268,33)]
    return dict(packet=sha256(blob).hexdigest(),fixture_sha=sha256((OLD/'port.csv').read_bytes()).hexdigest(),
                forced_all_selected=True,parents=len(tiles),old_draws=len(recorded),indices=ni,
                full_index_sha256=sha256(index).hexdigest(),example=spans)


def material():
    # k=1, vertical face, default hardware RT, no veneer override, pane
    # distances (.41,0). The vertical band is 1 and fade is 0 here.
    for lib in ('hardware','daylight','clear_dusk'):
        m=(D/'baseline/A1'/(lib+'.metal')).read_text()
        vs=m.split('vertex facade_vsOutput facade_vs(',1)[1].split('\n}',1)[0]
        fs=m.split('fragment facade_fsOutput facade_fs(',1)[1].split('\n}',1)[0]
        assert '[[vertex_id]]' not in vs and '[[primitive_id]]' not in m
        inputs=m.split('struct facade_fsInput {',1)[1].split('};',1)[0]
        assert 'paint [[user(loc2), center_perspective]]' in inputs
        assert 'part [[user(loc4), flat]]' in inputs
        assert '.paint.w == 33.0' in m
        assert 'landscape(' in fs and '.part = 3.5;' in fs
        assert all(x in m for x in ['district_normal(', 'metal::dfdx(', 'metal::dfdy(', 'metal::fwidth(', ' > 0.025)', 'facade_glass('])
    def mask(fp):
        aa=.55*fp/2.45
        t=(.41-(.355-aa))/(2*aa)
        assert 0<t<1 and .005<aa<.45 and fp<.75
        return 1-t*t*(3-2*t)
    assert mask(.301)<.025<mask(.302)
    up=struct.unpack('<f',struct.pack('<I',struct.unpack('<I',struct.pack('<f',33.))[0]+1))[0]
    assert round(up)==33 and up!=33.
    # A separate k=1 illustration. It does not identify the sampled pixel
    # or assert any interpolation changes on hardware.
    return dict(synthetic_only=True,k33_exact_branch=[(w,w==33.,round(w)) for w in (33.,up)],mask_material=1,panes=[.41,0],fp_mask_rt=[[fp,mask(fp),mask(fp)>.025] for fp in (.301,.302)])


if __name__=='__main__':
    print(json.dumps(dict(csv_sha256=sha256(CUT.read_bytes()).hexdigest(),
                          observed=pairs(),counterexample=split(),sensitivity=material()),indent=2))
