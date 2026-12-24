"""Build 191. Generate single-variable arms against the frozen MSL."""
import hashlib,os,sys
from pathlib import Path
from msl import trees,pulse
from rgpu.slope import patch as slope
from rgpu.cloud import patch as cloud
dest=Path(os.environ['Y'])/'variants'
def body(src,sig,sub):
    marker='\n'+sig+'(\n'
    assert src.count(marker)==1,sig
    i=src.index(') {\n',src.index(marker))+4
    j=src.index('\n}\n',i)
    return src[:i]+'    return '+sub+';'+src[j:]
def generation(a):
    day=body(a,'bool at_night','false')
    d=body(day,'bool period_has','false')
    night=body(body(a,'bool at_night','true'),'bool period_has','false')
    twilight=body(day,'bool period_has','(bit & 23u) != 0u')
    assert d==(dest/'D.metal').read_text()
    return dict(A=a,D=d,Z=a, B=twilight,N=night, T=trees.apply(a),V=pulse.apply(a),
        R=cloud.rust(a),W=cloud.hand(a), U=slope.rust(a),I=slope.hand(a),
        O=body(a,'metal::float3 lamp_irradiance','metal::float3(0.0f)'),
        P=body(d,'bool no_direct_sun','false'),
        F=body(twilight,'bool no_direct_sun','true'),
        X=body(night,'bool no_direct_sun','true'),
        S=trees.apply(d), K=pulse.apply(d),
        **{'7':'// split_7\n'+day, '8':'// split_8\n'+body(a,'bool period_has','false')})
if __name__=='__main__':
    a=(dest/'A.metal').read_text()
    assert 'twilight_distance(' in a
    m=generation(a)
    for k in 'CGHJLMEQY': m[k]=a
    for k,t in m.items():
        for token in ('tracer.intersect(', '[[texture(', '[[buffer(', '[[sampler(', 'fragment ','vertex '):
            assert t.count(token)==a.count(token),(k,token)
        p=dest/(k+'.metal')
        assert not p.exists() or p.read_text()==t
        p.write_text(t)
        print(hashlib.sha256(t.encode()).hexdigest(),k+'.metal')
