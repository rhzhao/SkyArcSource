"""Emit or independently verify the numbered CPU diagnostic evidence set."""
import argparse,csv,gzip,hashlib,io,json,struct,time,zlib
from pathlib import Path
import numpy as np
from PIL import Image
import fixture as f
import x1
import mixed
import wall_probe
import build_msl as m
from test_x1 import edited_results

ROOT=Path(__file__).resolve().parent
def sha(b): return hashlib.sha256(b).hexdigest()

def csv_bytes(records):
    st=io.StringIO(newline='')
    writer=csv.DictWriter(st,fieldnames=list(records[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)
    return st.getvalue().encode()

def jbytes(data):
    return (json.dumps(data,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode()

def png(data):
    h,w,c=data.shape
    assert (h,w,c)==(f.H,f.W,4) and data.dtype==np.uint8
    def chunk(tag,body):
        return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
    raw=b''.join(b'\x00'+r.tobytes() for r in data)
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(raw,9))+chunk(b'IEND',b''))

def surface_counts(s,r,passed):
    n=len(s['tag'])
    tids=s['tid']
    submitted=np.bincount(tids,minlength=n)
    early=np.bincount(tids[passed],minlength=n)
    visible=np.bincount(r['id'].ravel(),minlength=n)
    coverage=[]
    for page in sorted(set(s['page'][1:])):
        mask=s['page']==page
        coverage.append(dict(page=int(page),roi_primitive_candidates=int(mask.sum()),
                             sampled_primitives=int((mask&(submitted>0)).sum()),
                             covered_samples=int(submitted[mask].sum()),
                             ordered_depth_pass=int(early[mask].sum()),
                             visible_primitives=int((mask&(visible>0)).sum()),
                             final_visible=int(visible[mask].sum())))
    source=['tid,page,first,face,v0,v1,v2,tag,samples,depth_pass,visible']
    for i in range(1,n):
        v=s['vertex'][i]
        source.append(f"{i},{s['page'][i]},{s['first'][i]},{s['face'][i]},{v[0]},{v[1]},{v[2]},{s['tag'][i]},{submitted[i]},{early[i]},{visible[i]}")
    return coverage,gzip.compress(('\n'.join(source)+'\n').encode(),compresslevel=6,mtime=0)

def footprint(s,r,p):
    ids=r['id']
    ys,xs=np.where(ids!=0)
    t=ids[ys,xs]
    xids=ids[ys,xs^1]; yids=ids[ys^1,xs]
    pairs=np.column_stack((ys//2,xs//2,t))
    primitive_quads=len(np.unique(pairs,axis=0))
    zmax=r['depth'][s['y'],s['x']]
    final=np.count_nonzero(ids)
    multi=np.bincount(s['x']+s['y']*f.W,minlength=f.W*f.H)
    return dict(full_pixels=f.W*f.H,samples=len(s['tid']),submitted_in_06=int(sum(line['submitted'] for line in json.loads((ROOT/'source.json').read_text())['pages'])),
                ordered_depth_rejected=len(s['tid'])-len(p),ordered_depth_pass=len(p),
                ordered_pass_later_replaced=len(p)-final,visible=final,background=f.W*f.H-final,
                final_tie_replaced=int(np.count_nonzero(zmax==s['z'])-final),
                final_exact_coverage_edge=int((s['edge'][r['vis'][ids!=0]].min(1)==0).sum()),
                all_exact_coverage_edges=int((s['edge'].min(1)==0).sum()),
                maximum_overlap=int(multi.max()),pixels_with_multiple_cover=int((multi>1).sum()),
                lane_crosses_x=int((xids!=t).sum()),lane_crosses_y=int((yids!=t).sum()),
                lane_crosses_either=int(((xids!=t)|(yids!=t)).sum()),
                lane_touches_background=int(((xids==0)|(yids==0)).sum()),
                primitive_quad_pairs=primitive_quads,hypothetical_uncovered_lanes=4*primitive_quads-final,
                source_triangles=len(s['page'])-1,sampled_triangles=len(np.unique(s['tid'])),winning_triangles=len(np.unique(t)),
                area_near_uncertain=0)

def costs(P,V,S,K):
    # Logical payload sizes, not memory transactions. Separate domains must not be summed.
    U=1536*1081
    return [
      dict(stage='visibility_resident',formula='16*P',roi_bytes=16*P,full_internal_bytes=16*U,basis='one RGBA32Uint texture'),
      dict(stage='visibility_store_load',formula='32*P',roi_bytes=32*P,full_internal_bytes=32*U,basis='full materialization model'),
      dict(stage='scene_color_extra_store_load',formula='8*P',roi_bytes=8*P,full_internal_bytes=8*U,basis='BGRA8_sRGB pass split'),
      dict(stage='scene_depth_extra_store_load',formula='8*P',roi_bytes=8*P,full_internal_bytes=8*U,basis='D32Float pass split'),
      dict(stage='total_attachment_split',formula='48*P',roi_bytes=48*P,full_internal_bytes=48*U,basis='sum of three preceding store/load rows'),
      dict(stage='visibility_sequential_writes',formula='16*S',roi_bytes=16*S,full_internal_bytes='',basis='synthetic ordering only, no HSR or cache credit'),
      dict(stage='source_index_fetch',formula='12*V',roi_bytes=12*V,full_internal_bytes='',basis='three UInt32 raw operands per final sample'),
      dict(stage='source_vertex_fetch',formula='72*V',roi_bytes=72*V,full_internal_bytes='',basis='three 24B raw operands per final sample'),
      dict(stage='eligibility_mask',formula='4*sum(ceil(page_triangles/32))',roi_bytes=K,full_internal_bytes='',basis='four unchanged UInt32 source pages, one table'),
      dict(stage='hypothetical_mask_operand',formula='4*S',roi_bytes=4*S,full_internal_bytes='',basis='sequential pass sample count, source bit read only'),
      dict(stage='draw_constants',formula='16*36',roi_bytes=16*36,full_internal_bytes='',basis='36 old D1 draws, raw struct bytes without alignment'),
      dict(stage='bounds_and_status',formula='32+4',roi_bytes=36,full_internal_bytes='',basis='four page bounds and fault flag, no argument-buffer padding')]

def perf(s):
    results=[]
    for j,label in enumerate(['F_cpu','X1_cpu']+['F_cpu','X1_cpu','X1_cpu','F_cpu']*3):
        start=time.perf_counter_ns()
        if label=='F_cpu':
            result=f.reference(s)
            split=None
        else:
            record=x1.capture(s)
            split=time.perf_counter_ns()
            result,_=x1.resolve(s,record)
        end=time.perf_counter_ns()
        assert sha(result['rgba'].tobytes())=='00bb27afc64bf39f2740b3426563616b1fa84333b19ad21d9d6244d63dd9a9c7'
        if j>=2:
            results.append(dict(sequence=j-1,arm=label,cpu_total_ns=end-start,
                                capture_ns=(split-start) if split else '',resolve_ns=(end-split) if split else ''))
    return results

def changed_pixels(a,b):
    return int((a!=b).reshape(len(a),-1).any(1).sum())

def witness(s,ref,case,stats):
    d=case['rgba'].astype(np.int16)-ref['rgba'].astype(np.int16)
    dmax=np.abs(d).max(axis=2)
    quality=(case['branch']!=ref['branch']).astype(np.int32)*512+(case['id']!=ref['id'])*1024+dmax
    if not quality.any():
        v=ref['vis']>=0
        score=np.zeros_like(quality,dtype=np.float32)
        score[v]=stats
        quality=score
    y,x=np.unravel_index(np.argmax(quality),quality.shape)
    i=ref['id'][y,x]; k=case['id'][y,x]
    assert i>0 and k>0
    def raw_bits(raw): return f'{raw.view(np.uint32):08x}'
    return dict(x=int(s['crop'][0]+x),y=int(s['crop'][1]+y),tid=int(i),
                page=int(s['page'][i]),first=int(s['first'][i]),
                candidate_page=int(s['page'][k]),candidate_first=int(s['first'][k]),
                raw_F=raw_bits(ref['raw'][y,x]),raw_candidate=raw_bits(case['raw'][y,x]),
                branch_F=int(ref['branch'][y,x]),branch_candidate=int(case['branch'][y,x]),
                signed_rgba=' '.join(map(str,d[y,x].tolist())))

def prepare():
    s=f.load()
    assert x1.frozen_input(s)
    r=f.reference(s)
    v=r['vis']
    live=v>=0
    a=f.attrs(s,v[live])
    cap=x1.capture(s)
    ordered=f.depth_passes(s)
    tables={}
    meta=json.loads((ROOT/'metal/sources.json').read_text())
    pages,detail=surface_counts(s,r,ordered)
    tables['pages.csv']=csv_bytes(pages)
    tables['source-surfaces.csv.gz']=detail
    counts=footprint(s,r,ordered)
    byte_rows=costs(f.W*f.H,len(a['id']),len(ordered),sum(row['bytes'] for row in meta['masks'].values()))
    tables['cost.csv']=csv_bytes(byte_rows)
    tables['edits.csv']=csv_bytes(edited_results(s))
    key=x1.source_ids(s)
    lut=wall_probe.table()
    wallF=wall_probe.wall(a,lut)
    outcomes={}
    signed={}
    rows=[]; examples=[]; walls=[]
    for kind in x1.FORMATS:
        c=x1.capture(s,strict=True) if kind=='strict' else cap
        q,b=x1.resolve(s,c,kind)
        outcomes[kind]=q
        d=q['rgba'].astype(np.int16)-r['rgba'].astype(np.int16)
        signed[kind]=d
        evals={k+'_pixels':changed_pixels(a[k],b[k]) for k in a}
        grad=(np.abs(a['dx']-b['dx'])+np.abs(a['dy']-b['dy'])).sum(1)
        rows.append(dict(case=kind,rgba_diff_pixels=int(np.any(d,axis=2).sum()),max_abs_channel=int(np.abs(d).max()),
                     alpha_diff_pixels=int((d[:,:,3]!=0).sum()),coverage_diff_pixels=int(((q['id']!=0)^live).sum()),
                     source_identity_diff_pixels=int((key[q['id']]!=key[r['id']]).sum()),
                     gradient_diff_pixels=int((grad!=0).sum()),max_abs_fp=float(np.max(np.abs(a['fp']-b['fp']))),
                     **evals,sha256=sha(q['rgba'].tobytes())))
        if kind!='X1':
            examples.append(dict(case=kind,**witness(s,r,q,grad)))
        else:
            for name in a: assert a[name].tobytes()==b[name].tobytes(),name
            for name in q: assert r[name].tobytes()==q[name].tobytes(),name
        walls.append(dict(case=kind,**wall_probe.compare(wallF,wall_probe.wall(b,lut))))
    tables['comparisons.csv']=csv_bytes(rows)
    tables['witnesses.csv']=csv_bytes(examples)
    tables['wall.csv']=csv_bytes(walls)
    mapping=[]
    for line in (ROOT/'scope.md').read_text().splitlines():
        if '.png |' not in line: continue
        seq,name,meaning=[word.strip() for word in line.strip('|').split('|')]
        assert seq==f'{len(mapping)+1:02}' and name.startswith(seq+'-')
        mapping.append((seq,name,meaning))
    assert len(mapping)==8
    def diagnostic(kind):
        image=f.canvas()
        image[:,:,:3]=np.minimum(255,np.abs(signed[kind][:,:,:3])*16).astype(np.uint8)
        image[:,:,3]=255
        return image
    tie=f.canvas()
    tie[:,:,3]=255
    tie[outcomes['strict']['id']!=r['id'],:3]=[255,48,128]
    arrays=[r['rgba'],outcomes['X1']['rgba'],diagnostic('X1'),diagnostic('bc2'),diagnostic('half'),
            diagnostic('flat'),diagnostic('quad'),tie]
    manifest=[]
    for (seq,name,meaning),im in zip(mapping,arrays):
        tables[name]=png(im)
        # Independent decoder verifies the numbered PNG against the exact array.
        with Image.open(io.BytesIO(tables[name])) as pic:
            assert pic.mode=='RGBA' and np.array_equal(np.asarray(pic),im)
        manifest.append(dict(number=seq,path=name,description=meaning,decoded_sha256=sha(im.tobytes()),
                             png_sha256=sha(tables[name]),non_black_pixels=int((im[:,:,:3]!=0).any(2).sum())))
    tables['images.csv']=csv_bytes(manifest)
    archive=io.BytesIO()
    np.savez_compressed(archive,**signed,source_key=key[r['id']],depth=r['depth'],
                        raw=r['raw'],tag=r['tag'],branch=r['branch'],owner=r['vis'])
    tables['pixel-evidence.npz']=archive.getvalue()
    rawhist=[]
    for tag in np.unique(a['tag']):
        mask=a['tag']==tag
        for w in np.unique(a['raw'][mask]):
            j=(a['raw']==w)&mask
            rawhist.append(dict(tag=int(tag),hex=f'{w.view(np.uint32):08x}',value=float(w),pixels=int(j.sum()),branch=int(a['branch'][j][0])))
    tables['branch.csv']=csv_bytes(rawhist)
    diagnostic=dict(counts=counts,mixed_cpu=mixed.check(s),f230_noise_R_sha256=sha(lut.tobytes()),
                    rgba_sha256=sha(r['rgba'].tobytes()),hardware_runs=0,hardware_time_ms=None,
                    integer_helper_scalar_loop_steps=len(a['id'])*6*23,
                    per_frame_source_identity='(page,first_index) only',
                    source_sha256={file:m.digest(ROOT/file) for file in ('api.md','fixture.py','sample.npz','source.json')})
    tables['summary.json']=jbytes(diagnostic)
    return s,tables

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--emit',action='store_true',help='write a NEW evidence directory. Default verifies frozen evidence.')
    parser.add_argument('--name',default='evidence')
    args=parser.parse_args()
    folder=(ROOT/args.name).resolve()
    assert folder.parent==ROOT
    s,artifacts=prepare()
    if args.emit:
        folder.mkdir(exist_ok=False)
        for name,data in artifacts.items():
            (folder/name).write_bytes(data)
        (folder/'cpu-timing.csv').write_bytes(csv_bytes(perf(s)))
    for name,data in artifacts.items():
        check=(folder/name).read_bytes()
        if name.endswith('png'):
            with Image.open(io.BytesIO(check)) as pic, Image.open(io.BytesIO(data)) as expected:
                assert pic.tobytes()==expected.tobytes()
        assert check==data,name
    print('verified',len(artifacts),'deterministic evidence files and decoded PNG order')
