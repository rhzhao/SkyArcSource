"""RC 217. Read-only CPU bridge for the parent integrator.
build("RA"/"RB"/"OFF", "B"/"T"/"B3", root=None, pin=None) -> {name: bytes}.
Pin = sha256 of sorted UTF-8 'sha256  basename.metal\n' for exactly 7 Metal texts.
B3 requires an independently frozen *regenerated* multi-airframe M03stable tree.
No I/O writes, no compile, no run. The host sets SEA for both arms separately.
"""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import re
import runpy

D = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217')
K = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render030')
B = D/'proof/M03stable'
T = D/'target/release/build/sky-arc/43fc1ceebe20abd7/out'
BASES = {
    'B': (B, '8df55abb29eae8b99e3c91da11409b897cbaa1483f2693c888a79ae049a8b562'),
    'T': (T, '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513'),
}
PATCHES = {
    'RA': '63d507062175e020da02c829fd4dcb7fda9b4c3072cca276cc3c9b0815905a44',
    'RB': 'dde461bc48f6273042c042ff110c9f4c6eb39cb115b51835a7fecdda5ee4d6ad',
}
ACTIVE = ('hardware.metal','daylight.metal','clear_dusk.metal','nocturnal.metal','night.metal')
ALL = tuple(sorted((*ACTIVE,'apple.metal','post.metal')))
def sha(b):
    return sha256(b).hexdigest()

def sums(data):
    return ''.join(f'{sha(data[n])}  {n}\n' for n in ALL).encode()

def check(ok, message):
    if not ok:
        raise ValueError(message)

# Hash exact function text, including SSA references and the three inlined helpers.
# The only two accepted sets were independently checked in RR2, one per generator.
WINDOWS = {
    'B': ('aa31c5162a612411ee293678105e2f6a018f0ed68384fa6354d37d1d934d2d94',
          '4eff7f76f476234c9d69ba276e33eba15259a07195351b7226d62205193d79c6'),
    'T': ('856aaa77587e58fb16d7f94c53b1fd49533afbafec571480af47773f0261a89b',
          'bd73cf345d332c619010dbd98a53855c11c4f875a07158f04590faf14912da4f'),
}
def windows(text, name, profile):
    parts=[fn(text,f)[0] for f in ('facade_glass','packet','swell','sat','sq','curb_line')]
    expected=WINDOWS['T' if profile=='T' else 'B'][name=='clear_dusk.metal']
    check(sha('\0'.join(parts).encode())==expected, f'{name}: exact window drift, re-review anchors')

def load(profile, root=None, pin=None):
    if profile == 'B3':
        check(root and pin and re.fullmatch('[0-9a-f]{64}',pin), 'B3 requires independent path and pin')
        root = Path(root)
    else:
        check(profile in BASES and root is None and pin is None, 'unknown profile or pin override')
        root,pin = BASES[profile]
    check(sorted(p.name for p in root.glob('*.metal')) == list(ALL), f'{root}: seven libraries required')
    data = {n:(root/n).read_bytes() for n in ALL}
    check(sha(sums(data)) == pin, f'{root}: input pin changed')
    verify(data,profile)
    for n in ACTIVE:
        windows(data[n].decode(),n,profile)
    return data

def fn(source, name):
    items = list(re.finditer(r'^(?:metal::float3|float) '+name+r'\(\n.*?\n\}',source,re.M|re.S))
    check(len(items)==1, f'{name} must be unique')
    return items[0]

def verify(data, profile):
    check(set(data)==set(ALL), 'library set changed')
    text = {n:b.decode() for n,b in data.items()}
    day = text['daylight.metal']
    for field,value,count in [('g.sun.w','0.24f',35),('g.climate.x','0.0f',40),('g.atmosphere.x','0.0f',7)]:
        check(day.count(field)==count, f'{field}: daylight count drift')
        day=day.replace(field,value)
    check(text['clear_dusk.metal']==day,'clear_dusk specialization diverged')
    for n in (*ACTIVE, 'apple.metal'):
        s = text[n]
        check(s.count('g.seat.z')==(0 if profile=='B' else 16), f'{n}: wrong fleet')
        check(s.count('terra_hills(')==(0 if profile=='T' else 4), f'{n}: wrong terrain')
        check(s.count('optional_skin')==4, f'{n}: aircraft paint mismatch')
        if n=='apple.metal':
            check('metal_raytracing' not in s and 'intersection_query<' not in s, f'{n}: RT in raster')
            continue
        for tok,count in (('tracer.intersect(',5),('opaque.intersect(',1),('intersection_query<triangle_data>',1),
                          ('accept_any_intersection(true)',2),('commit_triangle_intersection(',0)):
            check(s.count(tok)==count, f'{n}: {tok} count drift')
        for tok in ['forced_opacity::non_opaque','distance == closest && candidate < index','nativeScene','nativeRelief','nativeVehicle']:
            check(tok in s, f'{n}: missing {tok}')
        for name in ('at_night','period_has','no_direct_sun'):
            body = s.split('\nbool '+name+'(\n',1)[1].split(') {\n',1)[1].split('\n}',1)[0].strip()
            if n in ('daylight.metal','clear_dusk.metal'):
                check(body=='return false;',f'{n}: daylight {name}')
            if n=='nocturnal.metal' and name!='no_direct_sun':
                check(body==('return true;' if name=='at_night' else 'return false;'), f'{n}: nocturnal {name}')
            if n=='night.metal' and name=='at_night':
                check(body=='return true;', f'{n}: night')
            if n not in ('daylight.metal','clear_dusk.metal') and name=='no_direct_sun':
                check(body!='return false;', f'{n}: dynamic sun lost')

def protect(before,after,arm):
    # Entire outer text comparison also covers other functions, call sites and ABI.
    if arm == 'RA':
        orig = fn(before,'facade_glass')
        nxt = fn(after,'facade_glass')
        marker = '// render030 RA Rust-GPU facade_glass_tail'
        check(after.count(marker)==1 and after.index(marker)==orig.start(), 'RA marker')
        check(before[:orig.start()]==after[:orig.start()] and before[orig.end():]==after[nxt.end():],'RA outer change')
        old_head = orig[0].split(' = sat(metal::abs(metal::dot(eyeRay,',1)[0].rsplit('\n',1)[0]
        check(nxt[0].startswith(old_head+'\n'),'RA prelude change')
        win = after[orig.start():nxt.end()]
        check([win.count(t) for t in ('metal::fma(','metal::powr(','metal::fast::')]==[24,2,8],'RA math drift')
        check(' / _267)' in win and '_254 / _267.x' in win and '_254 / _267.y' in win,'RA pitch drift')
        check('half' not in win,'RA precision')
    else:
        def strip(text,added):
            for name in ('swell','packet'):
                m = fn(text,name)
                check(m[0].split(') {')[0]==fn(before,name)[0].split(') {')[0],f'RB {name} ABI')
                check('fma(' not in m[0] and 'half' not in m[0],f'RB {name} precision')
                start = m.start()
                if added:
                    start = text.rfind('// render030 RB Rust-GPU r217 '+name,0,start)
                    check(start>=0 and text[start:m.start()].count('\n')==1,f'RB {name} marker')
                text=text[:start]+'\0'+text[m.end():]
            return text
        check(strip(before,False)==strip(after,True),'RB outer change')
    for token in ['g.sun.w','g.climate.x','g.atmosphere.x','g.seat.z','g.flap.w','g.optics.x','g.sun;',
                  'city_reflection(','mass(','window_sky(','bed(','packet(','swell(','metal::fwidth(',
                  '.sample(','.read(','metal::dfdx(','metal::dfdy(']:
        check(before.count(token)==after.count(token), f'{token} count change')

def build(arm,profile='B',root=None,pin=None):
    src = load(profile,root,pin)
    if arm=='OFF':
        return src
    check(arm in PATCHES,'exactly one arm required')
    patch = K/arm/'patch.py'
    check(sha(patch.read_bytes())==PATCHES[arm], f'{arm}: patch changed, re-review')
    apply = runpy.run_path(str(patch))['apply']
    out = src.copy()
    for name in ACTIVE:
        old = src[name].decode()
        new = apply(old)
        check(new!=old, f'{arm}/{name} unchanged')
        protect(old,new,arm)
        try:
            apply(new)
        except ValueError:
            pass
        else:
            raise ValueError(f'{arm}/{name}: accepts duplicate')
        out[name] = new.encode()
    verify(out,profile)
    check({n for n in src if src[n]!=out[n]}==set(ACTIVE),'affected library set mismatch')
    return out

def inspect(profile,root=None,pin=None):
    result = {'profile':profile,'path':str(root or BASES[profile][0]),'pins':PATCHES,'arms':{}}
    for arm in ['OFF','RA','RB']:
        data=build(arm,profile,root,pin)
        if profile=='B' and arm!='OFF':
            other=D/'jobs'/('RA/selftest/patched' if arm=='RA' else 'RB/out/r217')
            check(all((other/n).read_bytes()==data[n] for n in ACTIVE),f'{arm}: authored output drift')
        result['arms'][arm]={'manifest_sha256':sha(sums(data)), 'libs':{n:sha(data[n]) for n in ALL}}
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',choices=['B','T','B3'])
    p.add_argument('--root',type=Path)
    p.add_argument('--pin')
    args=p.parse_args()
    print(json.dumps(inspect(**vars(args)),indent=2))
