"""Optional isolated CPU probe of the M5 GI protocol with a synthetic receipt."""
import sys
from unittest.mock import patch as mock
import verify as g1


def main():
    # M5 imports its own verify and patch by their unqualified names.
    for name in ('verify','patch'):
        sys.modules.pop(name,None)
    sys.path.insert(0,str(g1.D/'jobs/MSL/R2/M5'))
    import gi_protocol as wire
    family=wire.family(g3=g1.D/'jobs/02/R2/G3')
    hashes=wire.prove(g1.D/'baseline/A1',family)
    inputs=set()
    for plane in wire.PLANES:
        p,m,line,tables,texts=g1.sample_meta(plane,variant='GI')
        b=p.parent.parent
        with mock.object(wire,'read_json',side_effect=texts.__getitem__):
            x=wire.validate(p,m,hashes,[tables[b/name] for name in ('flight.csv','route218.csv','nora.csv')],texts[b/'nora219.json'])
        inputs.add(x['inputs_sha256'])
        print('M5 synthetic receipt',plane,x['status'],x['inputs_sha256'])
    if len(inputs)!=1:
        raise ValueError('cross-plane input mismatch')


if __name__=='__main__':
    main()
