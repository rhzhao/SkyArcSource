"""An independent FP32, binding-free cache trial for stable tower glazing.
All 256 storeys repeat in X because the 256x256 random table repeats.
Each entry stores coating RGB and the room level seed. No lighting is baked.
"""
from run import D,digest
import struct,re
ref=D/'frozen/graphics'
assert 'let mut rng = 723899_u32' in (ref/'src/vapour.rs').read_text()
assert 'RG8Unorm, 2, &noise()' in (ref/'src/apple/inputs.rs').read_text()
assert 'i+v*v*(3.-2.*v)+0.5' in (ref/'shaders/common.wgsl').read_text()
def fp(x):return struct.unpack('f',struct.pack('f',x))[0]
def mix(a,b,t):return fp(fp(a)+fp(fp(fp(b)-fp(a))*t))
table=[]
seed=723899
for _ in range(65536):
    seed=(1664525*seed+1013904223)&0xffffffff
    table.append(fp((seed>>24)/255))
data=[]
for k in range(1,6):
    t=fp(k*fp(7.14)); y=int(t); t=fp(t-y)
    weight=fp(fp(t*t)*fp(3-2*t))
    for x in range(256):
        v=mix(table[y*256+x],table[(y+1)*256+x],weight)
        c=[mix(a,b,fp(fp(.26)+fp(fp(.46)*v))) for a,b in zip((.025,.082,.113),(.052,.068,.072))]
        data.append('metal::float4('+','.join(format(f,'.9g')+'f' if f%1 else str(int(f))+'.0f' for f in c+[v])+')')
def apply(text):
    decl='metal::float3 district_paving('
    assert text.count(decl)==1 and 'towerLut' not in text
    text=text.replace(decl,'constant metal::float4 towerLut[1280]={\n'+',\n'.join(data)+'\n};\n'+decl)
    expr=r'float _e502 = noise\(metal::float2\(metal::floor\(cells_1.y\), (k_\d+) \* 7.14\), noise_tex, repeat_samp\);'
    text,n=re.subn(expr,r'metal::float4 towerValue = towerLut[(int(\1) - 1)*256 + (int(metal::floor(cells_1.y)) & 255)]; float _e502 = towerValue.w;',text)
    assert n==1
    text,n=re.subn(r'metal::float3 coating = metal::mix\(metal::float3\(0.025, [^;]*_e502\)\);','metal::float3 coating = towerValue.xyz;',text)
    assert n==1
    return text
if __name__=='__main__':
    out=D/'proof/Tint'
    out.mkdir()
    for p in sorted((D/'baseline').glob('*.metal')):
        t=p.read_text()
        (out/p.name).write_text(t if p.stem=='post' else apply(t))
    (out/'SHA256SUMS').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in sorted(out.glob('*.metal'))))
