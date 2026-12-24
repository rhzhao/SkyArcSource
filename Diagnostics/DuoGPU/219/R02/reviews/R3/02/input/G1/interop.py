"""Read-only CPU checks against C03, I2, G3 and M5. No application or device APIs."""
import io
import json
import runpy
import sys
from unittest.mock import patch as mock

import verify as g1


def main():
    # Each author keeps an independent checker, importing modules by local name.
    for name in ('verify','patch','gc3_sources'):
        sys.modules.pop(name,None)
    sys.path.insert(0,str(g1.D/'jobs/MSL/R3/M5'))
    import gi_protocol as wire
    import audit
    from gc3_sources import validate_sources
    g3=g1.D/'jobs/02/R3/G3'
    extra=runpy.run_path(str(g3/'wire.py'))
    i2=runpy.run_path(str(g1.D/'jobs/01/R3/I2/duo-nora.py'))['generation']
    family=wire.family(g3=g3,variant='GC3')
    hashes=wire.prove(g1.D/'baseline/A1',family)
    inputs=set()
    count=0
    labs=[]
    for plane in wire.PLANES:
        p,m,line,tables,texts=g1.sample_meta(plane)
        b=p.parent.parent
        rows=[tables[b/name] for name in ('flight.csv','route218.csv','nora.csv')]
        with mock.object(wire,'read_json',side_effect=texts.__getitem__):
            x=wire.validate(p,m,hashes,rows,texts[b/'nora219.json'])
        g1.require(audit.g1_path(rows)==g1.decode.timeline(*rows,m),'path cross-check')
        extra['header'](line,texts[p.with_suffix('.gp219.json')],'GC3',plane,hashes)
        inputs.add(x['inputs_sha256'])
        print('M5/G3 synthetic Nora receipt',plane,x['status'],x['inputs_sha256'])
        for period,q,lib,mix in ((0,1,2,False),(1,1,3,False),(2,1,1,False),(3,1,4,False),
                              (3,1,1,True),(0,2,1,False),(1,2,1,False),(2,2,1,False),(3,2,1,False)):
            p,m,line,tables,texts=g1.sample_meta(plane,period,q,lib,True,mix)
            f,a=(tables[p.parent/name][0] for name in ('flight.csv','route218.csv'))
            receipt=texts[p.with_suffix('.gp219.json')]
            lab=receipt['lab']
            g1.require(i2(lab)==g1.decode.seal(lab)==wire.seal(lab)==receipt['seal'],'v2 seal drift')
            labs.append(json.dumps(dict(schema=1,requested='GP',**{k:v for k,v in lab.items() if k!='requested'}),
                                   separators=(',',':')))
            with mock.object(wire,'read_json',side_effect=texts.__getitem__):
                _,s,g=wire.check_receipt(p,m,f,a,hashes)
                wire.pass_evidence(s,g)
                validate_sources(s)
            with mock.object(type(p),'read_text',side_effect=[json.dumps(receipt)]):
                g1.decode.check_receipt(p,m,f,a)
            count+=1
    g1.require(len(inputs)==1,'cross-plane input mismatch')
    capture=io.StringIO()
    with mock.object(sys,'stdin',io.StringIO('\n'.join(labs))),mock.object(sys,'stdout',capture):
        runpy.run_path(str(g1.D/'jobs/01/R3/C03/tests/seal_ref.py'))
    g1.require(capture.getvalue().count('seal v2 reference ok')==count,'C03 field order')
    print('C03 v2 reference, I2 generation, G1 and M5 receipts:',count,
          'synthetic selections across four planes, five libraries, q1/q2 and four periods')


if __name__=='__main__':
    main()
