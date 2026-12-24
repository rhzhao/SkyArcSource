"""MSL glass, isolated early skip for the zero-weight below-horizon sky.
Only RT main view: mirror and preview must retain the three ridge lookups.
The RT query, its sky background and its off-screen contributors remain intact.
"""
from run import D,ROOT,digest
from pathlib import Path
import difflib,hashlib,re,json
assert D!=ROOT
base=D/'proof/M03stable'
assert digest(base/'SHA256SUMS')=='f5e8354e147647c4874cdb1325f52a67e3660409a91940034ed9836710b740df'
def edit(src):
    sig='metal::float3 facade_glass('
    assert src.count(sig)==1 and 'zeroSky217' not in src
    left,s=src.split(sig)
    fn,right=s.split('\n}',1)
    blend='    float blend_1 = metal::smoothstep(-0.04, 0.06, ray_9.y);\n'
    begin='    metal::float3 _e28 = window_sky('
    end='    metal::float3 _e165 = environment;'
    for anchor in [blend,begin,end,'if ((_e88 >= 0.0) && ((_e94 < 0.5) || (_e100 > 0.5))) {',
                   'environment = metal::mix(metal::float3(0.042, 0.097, 0.105), _e163, blend_1);',
                   'metal::float3 _e166 = city_reflection(']:
        assert fn.count(anchor)==1,anchor
    a=fn.index(begin);b=fn.index(end)
    body=fn[a:b].replace(blend,'')
    assert not re.search(r'\b(?:dfdx|dfdy|fwidth|city_reflection|intersect|discard_fragment)\(',body)
    branch=blend+'''    const bool zeroSky217 = g.optics.x > 0.5 && g.origin.w <= 0.5 && ray_9.y < 0.0 && blend_1 == 0.0;
    if (zeroSky217) {
        environment = metal::float3(0.042, 0.097, 0.105);
    } else {
'''+''.join('    '+line for line in body.splitlines(True))+'    }\n'
    return left+sig+fn[:a]+branch+fn[b:]+'\n}'+right
def make():
    path=D/'proof/MixBelow'
    files={}
    for line in (base/'SHA256SUMS').read_text().splitlines():
        h,n=line.split()
        assert digest(base/n)==h
        old=(base/n).read_text()
        val=old if n in ('post.metal','apple.metal') else edit(old)
        if old!=val:
            try:edit(val)
            except AssertionError:pass
            else:raise ValueError('duplicate')
            for k in ('intersect(', 'city_reflection(', 'window_sky(', 'discard_fragment(', 'texture(', 'buffer(', 'sampler('):
                assert old.count(k)==val.count(k)
        files[n]=val
    assert len(files)==7
    assert files['daylight.metal'].replace('g.sun.w','0.24f').replace('g.climate.x','0.0f').replace('g.atmosphere.x','0.0f')==files['clear_dusk.metal']
    path.mkdir()
    for k,v in files.items():(path/k).write_text(v)
    (path/'SHA256SUMS').write_text(''.join(f'{digest(path/k)}  {k}\n' for k in sorted(files)))
    (path/'source.json').write_text(json.dumps({'source':str(Path(__file__).absolute()),'sha':digest(Path(__file__)),'on':'zero-weight sky in RT main view only','release':False}))
if __name__=='__main__':make()
