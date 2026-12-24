"""FP16 experiment after M03 FP32. Only the bounded ridge grass base colour."""
from run import D,digest
import re
base=D/'proof/M03'
out=D/'proof/M03half'
assert all((D/'run'/x/'ok').exists() for x in ('M03-photo-2','M03-time-2'))
out.mkdir()
for p in sorted(base.glob('*.metal')):
    text=p.read_text()
    if p.stem!='post':
        key='metal::float3 grass = '
        assert text.count(key)==1
        left,rhs=text.split(key)
        value,post=rhs.split(';',1)
        assert 'terra_ridge(' in left and value.startswith('metal::mix(metal::float3(0.082, 0.123, 0.051), metal::float3(0.011, 0.056, 0.033),')
        # Keep interpolation in FP32. Quantize only the result, and restore
        # FP32 explicitly so the comparison isolates one value.
        text=left+key+'metal::float3(metal::half3('+value+'))'+';'+post
        assert text.count('metal::half3(')==p.read_text().count('metal::half3(')+1
    (out/p.name).write_text(text)
(out/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(out.glob('*.metal'))))
