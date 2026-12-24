"""census.rs = r1 census + counters for the r2 conditions. Text only. The r1 file is read, not changed."""
import hashlib
from pathlib import Path
H = Path(__file__).resolve().parent; P = H.parents[1] / 'r1/census/census.rs'
s = P.read_text(); assert hashlib.sha256(P.read_bytes()).hexdigest() == 'fe571466597cad1734df3fd6e06fee2ae727061d6896d4f788cd0a3d787c9377', 'r1 census changed'
def rep(a, b):
    global s
    assert s.count(a) == 1, (a, s.count(a)); s = s.replace(a, b)
rep('let mut c=[0u64;15];', 'let mut c=[0u64;25];')
rep('if ss(-0.04,0.06,r.y)==0.{c[1]+=1}', '''if ss(-0.04,0.06,r.y)==0.{c[1]+=1}else{if n.dot(day)<=0.{c[15]+=1}if n.dot(dusk)<=0.{c[16]+=1}}if fp>=0.57{c[17]+=1}''')
rep('if z||v.y<=0.&&v.dot(day)<=0.{c[12]+=1}', '''if v.y<=0.{c[18]+=1}let mut j=19;for s in [day,dusk]{let q=v.dot(s);if q<=0.{c[j]+=1}else if q<=0.8{c[j+1]+=1}else if q<=0.96{c[j+2]+=1}j+=3}
    if z||v.y<=0.&&v.dot(day)<=0.{c[12]+=1}''')
rep('wall_plain_day,wall_plain_dusk,terrain_core', 'wall_plain_day,wall_plain_dusk,terrain_core,sky_backlit_day,sky_backlit_dusk,joint_faded,wall_dome0,wall_sun0_day,wall_sun80_day,wall_sun96_day,wall_sun0_dusk,wall_sun80_dusk,wall_sun96_dusk')
(H / 'census.rs').write_text(s)
