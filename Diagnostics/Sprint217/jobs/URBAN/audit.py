"""Read only q2 shader sections and completed calibration manifests, never launch the renderer."""
import csv, hashlib, json, re
from pathlib import Path
D = Path(__file__).resolve().parents[2]
def sha(b): return hashlib.sha256(b).hexdigest()
def body(s,n):
    start = [m.start() for m in re.finditer(r'^[^ \n][^\n]* '+n+r'\(\n',s,flags=re.M)]
    assert len(start)==1, (n,start)
    i, = start
    end = s.index('\n}',i)+2
    return s.count('\n',0,i)+1, s[i:end]
A=(D/'baseline/hardware.metal').read_bytes()
assert (D/'proof/AA/hardware.metal').read_bytes()==A
B=(D/'proof/M03stable/hardware.metal').read_bytes()
a,b=A.decode(),B.decode()
print('q2 hardware.metal A',sha(A),'M03stable',sha(B))
print('name,A_start,B_start,A_sha256,B_sha256,equal_text')
for name in ('noise','district_normal','curb_line','sky_from','land_radiance','reflectedHit','city_query','city_ray','building_light','scene_ray','city_reflection','building_eclipse','window_sky','facade_glass','district_paving','wall_finish','kovik_pane','kovik_rooms','kovik_surface','night_scene','landscape'):
    ai,bodyA=body(a,name)
    bi,bodyB=body(b,name)
    print(name,ai,bi,sha(bodyA.encode()),sha(bodyB.encode()),bodyA==bodyB,sep=',')
for key,control,trial,sl,sr in [('AA',A,A,0,0),('Checked',A,B,0,1)]:
    p=D/'run'/f'{key}-time-2-cal'
    assert (p/'ok').exists()
    inputs=json.loads((p/'inputs.json').read_text())
    assert inputs['control']['hardware.metal']==sha(control)
    assert inputs['sources']['hardware.metal']==sha(trial)
    assert (inputs['left_sea'],inputs['right_sea'])==(sl,sr)
    with (p/'raw.csv').open() as f: rows=list(csv.DictReader(f))
    assert all(r['quality']=='2' and r['lib']=='hardware' and int(r['sea'])==({'A':sl,'B':sr}[r['arm']]) for r in rows)
    print(key, 'binary',inputs['binary'], 'q2 hardware rows',len(rows), 'id@ms:weather:vis', sorted(set((r['id'],r['ms'],r['weather'],r['vis']) for r in rows)))
    for number in ('27','20','21','28'):
        group=[r for r in rows if r['id']==number]
        assert len(group)==128 and len(set(r['serial'] for r in group))==128
        print(key,number, 'rows',len(group),'SEA skips',sum(int(r['skip']) for r in group))
# Restrict edits to the observed WGSL->MSL local renamings. Do not assert equivalence of landscape as a whole.
names={
    'wall_finish': {'local_4':'local_5'},
    'district_paving': {'k_6':'k_9'},
    'kovik_surface': {'cover_2':'cover_3'},
    'kovik_rooms': {'cover_1':'cover_2'},
    'night_scene': {'p_59':'p_64','n_26':'n_28','k_8':'k_11','local_5':'local_6'}
}
for n,changes in names.items():
    old=body(a,n)[1]
    new=body(b,n)[1]
    for k,v in changes.items():
        assert not re.search(r'\b'+v+r'\b',old)
        old=re.sub(r'\b'+k+r'\b',v,old)
    assert old==new,n
    print(n,'matches after exact identifier substitutions',changes)
def metal_block(s):
    text=body(s,'landscape')[1]
    start=text.index('.paint.w == 33.0)')
    return text[text.rindex('    if ',0,start):text.index('\n                                    }\n',start)+38]
def renumber(m):
    name=m[0]
    if name.startswith('_e'): return '_e'+str(int(name[2:])+88)
    return {'s_22':'s_23','p_72':'p_77','n_27':'n_29'}.get(name,name)
src=metal_block(a)
assert 'return ' in src
assert re.sub(r'\b(?:_e\d+|s_22|p_72|n_27)\b',renumber,src)==metal_block(b)
print('landscape 33/34/35 block matches after s_22→23, p_72→77, n_27→29, _e identifiers +88')
print('S03a independent algebra under vis=0, g.sun.w=.24, ray.y=1, facing=1 (decimal ideal)')
print('rim', *(round(x*.046*.24,9) for x in (.38,.46,.52)))
print('w34',.78,'w35 noise=.5',.71+.48*.5,'w60 near center',.88+.23*.5+.1)
