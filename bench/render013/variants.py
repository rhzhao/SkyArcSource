"""Generate single-factor diagnostic variants from the exact A1 Metal source."""
import argparse
from pathlib import Path
import hashlib

def replace(s, old, new):
    if s.count(old) != 1:
        raise ValueError(f"Expected one {old!r}, got {s.count(old)}")
    return s.replace(old, new)

def panes(s, fn):
    start = s.index('        metal::float2 aa_1 = metal::clamp(metal::float2(0.55 * fp_6)')
    end = s.index('        metal::float4 _e460 = g.origin;', start)
    old = s[start:end]
    assert 'float mask_1 = metal::mix(band_2.x * band_2.y' in old
    fade = next(line for line in old.splitlines() if 'float fade_1 =' in line)
    s = replace(s, old, fade+'\n        float mask_1 = pane_mask(panes, w, pitch_2, fp_6);\n')
    return replace(s, 'using metal::uint;', 'using metal::uint;\n'+fn)

def kovik(s, fn):
    s = replace(s, '    metal::float2 cover_1 = metal::float2(1.0) - metal::smoothstep(halfPane_1 - aa_3, halfPane_1 + aa_3, f_8);\n', '')
    s = replace(s, 'float mask_3 = metal::mix(cover_1.x * cover_1.y, avg, blur_1);',
                'float mask_3 = kovik_mask(f_8, halfPane_1, aa_3, avg, blur_1);')
    return replace(s, 'using metal::uint;', 'using metal::uint;\n'+fn)

def specialize(s, period, mode):
    for name, body in [('at_night', 'true' if period==3 else 'false'),
                       ('period_has', f'(bit & {31 if period==2 else 0}u) != 0u')]:
        start = s.index('{', s.index('bool '+name+'('))
        end = s.index('}',start)
        s = s[:start]+'{\n    return '+body+';\n'+s[end:]
    if mode == 'N':
        for name, value in [('sun.w', ['1.0f','.24f','.12f','0.f'][period]),
                            ('optics.x','1.f'),('optics.y','1.f')]:
            old = 'g.'+name+';'
            assert s.count(old) == {'sun.w':35,'optics.x':31,'optics.y':3}[name]
            s=s.replace(old,value+';')
    return s

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('--rust',type=Path,help='adapter wrapping the SPIRV-Cross fragment')
    parser.add_argument('--kovik',type=Path)
    args=parser.parse_args()
    root=args.folder
    src=(root/'A.metal').read_text()
    outputs={'C':panes(src,(Path(__file__).parent/'msl/pane.metal').read_text())}
    if args.rust:
        outputs['B']=panes(src,args.rust.read_text())
    if args.kovik:
        outputs['Y']=kovik(src,(Path(__file__).parent/'msl/kovik.metal').read_text())
        outputs['Z']=kovik(src,args.kovik.read_text())
    for label, key, count in [('X','optics.x',31), ('H','optics.y',3)]:
        token = 'g.'+key+';'
        assert src.count(token) == count
        outputs[label] = src.replace(token, '1.f;')
    for mode in ['N','T']:
        for p in range(4):
            outputs[mode+str(p)]=specialize(src,p,mode)
    for name,s in outputs.items():
        assert s!=src and s.count('tracer.intersect(')==5
        path = root/(name+'.metal')
        if not path.exists() or path.read_text()!=s:
            path.write_text(s)
    for name,s in [('A',src),*outputs.items()]:
        print(hashlib.sha256(s.encode()).hexdigest(),name+'.metal',sep='  ')

if __name__=='__main__':
    main()
