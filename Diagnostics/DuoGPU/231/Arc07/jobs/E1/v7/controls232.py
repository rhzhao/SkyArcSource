"""Offline rejection and decision controls for the new collector. Never runs an app."""
from pathlib import Path
import json
import sys
from sample232 import anchor, HERE, B, c, digest, flight_fixture, load, opts, png_stream, put, verify, crc
import compare232 as d
import assemble232 as a

def mismatch(out, arm):
    root=flight_fixture(out,'TEST-DAY-ONE-PIXEL-'+arm,0,arm)
    # Manufacture a one-pixel binary test vector at the first frame of block two.
    # Update all fixture-layer checksums. The comparison must still catch it.
    data=root/'data'
    p=data/'capture232.jsonl'
    rows=[json.loads(line) for line in p.read_text().splitlines()]
    row=next(x for x in rows if x['index']==459)
    key=row['files'][0]
    assert key=='Motion/frame-0459.png'
    blob,row['rgba_crc32']=png_stream()(6000)
    (data/key).write_bytes(blob)
    p.write_text(''.join(json.dumps(x,separators=(',',':'))+'\n' for x in rows))
    marker=data/'nora219.json'
    meta=load(marker)
    for k in [key,p.name]:
        meta['files_crc32'][k]=crc((data/k).read_bytes())
        meta['files_sha256'][k]=digest(data/k)
    marker.write_text(json.dumps(meta,sort_keys=True,indent=2))
    anchor(root)
    verify(root)
    return root

def run(out):
    assert out.parent.samefile(HERE/'samples')
    tests=[]
    def reject(name,action):
        try:
            action()
        except ValueError as e:
            tests.append({'case':name,'rejected':True,'reason':str(e)})
        else:
            raise AssertionError(name+' accepted')
    for p,n in [(0,125),(1,5)]:
        raw=2853*2007*4*n
        expected=raw+raw//10+1024**3
        for low in [None,0,expected-1]:
            reject(f'period {p} unmeasured or low {low}',lambda:c.capacity(out,low,p))
        got=c.capacity(out,expected,p)
        assert got['suggested_reserve_bytes']==expected and got['raw_bytes_including_overlap']==raw
        tests.append(dict(case=f'period {p} synthetic threshold',
                          required_bytes=expected,raw_bytes=raw,phone_measured=False))
    for rel in a.PIN:
        source=(B/rel).read_text()
        reject('f230 source changed '+rel,lambda:a.patch(source+' ',rel))
        reject('patch repeated '+rel,lambda:a.patch(a.patch(source,rel),rel))
        reject('reuse old arm '+rel,lambda:a.patch(source,rel,'FW'))
        assert (out/Path(rel).name).read_text()==a.patch(source,rel,'FN')
    parser=(out/'duo-nora.py').read_text()
    assert not any(token in parser for token in ('subprocess','device_helpers','collect_existing','devicectl','duo-flight.py'))
    for inputs in [('ArcF232-F-1','nora','F',1), ('ArcF232-F-1','nora-photos','FN',0),
                   ('ArcF232-F-1','nora-photos','F',False), ('ArcF232-GP-x','nora-photos','GP',0)]:
        reject('argv '+repr(inputs),lambda:c.capture(*inputs))
    put(out/'preflight-controls.json',dict(synthetic=True,tests=tests,all_pass=True))
    print('Preflight',len(tests),flush=True)
    for arm in ('F','FN'):
        changed=mismatch(out,arm)
        roots=[out/'TEST-DAY',out/'TEST-DAY-FN',out/'TEST-DAY-F2']
        roots[2 if arm=='F' else 1]=changed
        report=d.compare(roots,**opts(out))
        assert report['synthetic'] and not report['grant_timing'] and not report['identity_verified']
        put(out/f'one-pixel-{arm}.json',report)
        if arm=='F':
            assert report['comparison']=='indeterminate, repeated F output changed'
            assert len(report['pairs'])==1 and not report['pairs'][0]['decoded_equal']
        else:
            assert report['comparison']=='different decoded RGBA'
            assert [p['decoded_equal'] for p in report['pairs']]==[True,False,False]
        for pair in report['pairs']:
            diffs=[(f['index'],f['nonzero_pixels']) for f in pair['frames'] if f['nonzero_pixels']]
            assert diffs==([] if pair['decoded_equal'] else [(459,1)])
        print(arm,report['comparison'],flush=True)
if __name__=='__main__':run(HERE/'samples'/sys.argv[1])
