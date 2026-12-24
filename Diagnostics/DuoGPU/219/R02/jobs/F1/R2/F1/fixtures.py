"""Supplement the release lamp/beacon streams with generated fixture IDs.

CPU only, no renderer. Positions identify the construction anchors, not
vertices after encoding. Terrain heights are kept symbolic where appropriate.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import math
import os
import re
import struct
import subprocess
import tempfile
from face_inventory import HERE, BASE, write


def main():
    pin = (BASE/'218.sha256').read_bytes()
    assert sha256(pin).hexdigest() == '82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6'
    manifest = {p:h for h,p in (r.split(None,1) for r in pin.decode().splitlines())}

    def read(path):
        b=(BASE/'src218'/path).read_bytes()
        assert sha256(b).hexdigest()==manifest[path]
        print(manifest[path],path)
        return b

    geo=read('crates/sky-world/src/lib.rs').decode()
    world='graphics/src/world/'
    air=read(world+'airfield.rs').decode()
    concourse=read(world+'airfield/concourse.rs').decode()
    lodge=read(world+'lodge.rs').decode()
    cable=read(world+'lodge/cable.rs').decode()
    fleet=read(world+'fleet.rs').decode()
    assert 'self.approaches();' in air and 'for i in -53..=53' in air
    assert 'const LIGHT: Paint = [1., 0.694, 0.36, 47.];' in concourse
    assert 'const BRASS: Tint = [1., 0.66, 0.23, 1.];' in lodge
    assert 'if k % 2 == 0 { 4. } else { 3. }' in lodge
    assert 'for &(s, y) in &ROUTE[1..ROUTE.len() - 1]' in cable
    assert 'v.part = 90.;' in fleet
    rows=[]
    def put(family,key,source,tag,x,y,z):
        rows.append([family,key,world+source,tag,round(x,5),round(y,5) if isinstance(y,float) else y,round(z,5)])

    def values(name):
        decl=fleet.split('const '+name+':',1)[1].split('= [',1)[1].split('];',1)[0]
        return [float(x) for x in re.findall(r'\d+\.',decl)]
    gates,bays=values('GATES'),values('BAYS')
    assert len(gates)==11 and len(bays)==5
    # Feed the frozen pavement predicate the original per-lane loop. Capture
    # only the block placement, never instantiate world/scene or GPU types.
    pre=geo[geo.index('pub const FIELD:'):geo.index('\n#[test]',geo.index('pub fn pavement('))]
    excerpt=air[air.index('        let [cx, cz, half, extent] = FIELD[0];',air.index('pub(super) fn airfield(')):].split('\n    }\n}',1)[0]
    start=excerpt.index('                        let p = Vec3::new(center + side * dx')
    end=excerpt.index('\n                    }',start)
    program=('mod sky_world {\n'+pre+'\n}\nuse sky_world::FIELD;\nfn main() {\n'
             'const AMBER:u8=1; const WHITE:u8=2; const BLUE:u8=3;\n'+excerpt[:start]+
             'println!("{} {} {} {} {} {}", center,side,i,tint,center+side*dx,cz+t);'+excerpt[end:]+'\n}')
    rust=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc')
    root=Path(tempfile.mkdtemp(dir=HERE/'tmp',prefix='light-source-'))
    env=dict(os.environ,TMPDIR=str(root),CLANG_MODULE_CACHE_PATH=str(root/'clang'))
    (root/'edge.rs').write_text(program)
    subprocess.run([rust,'--edition=2021','-Adead_code','edge.rs','-o','edge'],cwd=root,env=env,check=True)
    result=subprocess.check_output([root/'edge'],cwd=root,env=env,text=True)
    for row in result.splitlines():
        cx,side,i,tint,x,z=row.split()
        kind={'1':'amber','2':'white','3':'blue'}[tint]
        put('edge-'+kind,'/'.join([cx,side,i]),'airfield.rs:455-481','4/1',float(x),24.125,float(z))
    for cx in (1160,860):
        for sign in (-1,1):
            for i in range(1,13):
                span=10 if i==5 else 2 if i<=7 else 0
                for step in range(-span,span+1):
                    put('approach',f'{cx}/{sign}/{i}/{step}','airfield.rs:409-441','4/2',
                        cx+step,25.32,6200+sign*(1620+i*61+.19))
    for i,z in enumerate(bays):
        for j in range(-2,3):
            put('bay',f'{i}/{j}','airfield.rs:176-192','4/1',883.32,37.93,z+17+j*1.1)
    for z in (5048,7210):
        put('hall-strip',z,'airfield/concourse.rs:37','3.53/47',1479,29.62,z)
        for j in range(-8,9):
            put('hall',f'{z}/{j}','airfield/concourse.rs:54','3.53/47',1420,43.07,z+j*9)
    for i,z in enumerate(gates):
        for j in range(-2,3):
            put('stand',f'{i}/{j}','airfield/concourse.rs:268','3.52/47',1373.32,44.19,z-22+j*1.25)
    for i,(z,w,d) in enumerate([(-43.25,5,65.5),(-80,36,8),(-7,20,7)]):
        count=math.ceil(d/5)
        for k in range(0,count+1,2):
            for sign in (-1,1):
                put('landing',f'{i}/{k}/{sign}','lodge.rs:190-210','4/1',
                    -7936+sign*(w*.5-.32),739.97,4992+z+(d-.65)*(k/count-.5))
    for s in (-1,1):
        for i in range(4,41,5):
            x=(i+.5)*2*s
            put('shore',f'{s}/{i}','lodge.rs:232-245','4/1',-7936+x,'sill.top+1.9',4992+8+x*x*.0023-1.3)
    route=[(float(x),float(y)) for x,y in re.findall(r'\((\d+\.), (\d+\.)\)',cable.split('const ROUTE:')[1].split('];',1)[0])]
    assert len(route)==10
    for i,(s,h) in enumerate(route):
        x,z=-7968-.36*s,5088+.9329523*s
        if i in (0,9):
            for t in [-1,1]:
                for v in [-5,0,5]:
                    put('station',f'{i}/{t}/{v}','lodge/cable.rs:139-151','4/1',
                        x+.9329523*7.9*t-.36*v,h-2.3,z+.36*7.9*t+.9329523*v)
        else:
            put('tower',i,'lodge/cable.rs:86-111','4/1',x,h-1.43+.57,z)
    for i in range(3,44,7):
        t=(i+.5)/44
        put('path',i,'lodge/cable.rs:272-283','4/1',
            -7943-19.5*t-2.6*math.sin(t*math.tau)+1.18,'ground+1.63',5029+44.76*t)
    assert len({(r[0],r[1]) for r in rows})==len(rows)
    write('fixtures','family local_key code part_k x_anchor y_anchor z_anchor',rows)
    print('generated fixture placements',len(rows),dict(Counter(r[0] for r in rows)))
    # Keep parked-aircraft fixture vertices in local coordinates and join
    # to the exact instance transform. Never count vertices as lamps.
    instances=[('liner',1314.5,24.10,6425.,'-pi/2')]
    instances.extend(('liner',1348.,24.18,z,'-pi/2') for z in gates)
    instances.extend(('rescue' if i in (0,4) else 'liner',630.,24.10,z,'-pi/2') for i,z in enumerate(bays))
    instances.append(('rescue',660.,24.10,6070.,'0'))
    instances.extend(('rescue',638.,24.10,z,'-1.35') for z in (5135.,5163.))
    instances.extend(('wing',1331.,24.10,z,'pi/2') for z in (5451.,5489.))
    assert len(instances)==22
    write('parked_instances','instance_0 model x y z yaw',[[i,*x] for i,x in enumerate(instances)])
    keys=[]
    for model in ('liner','rescue','wing'):
        data=read('graphics/assets/fleet-'+model+'.mesh')
        magic,n=struct.unpack_from('<8sI',data)
        assert magic==b'ARC09M01'
        p=12
        for i in range(n):
            chunk,nv,ni=struct.unpack_from('<3I',data,p)
            assert i==chunk
            p+=12
            for j,(x,y,z,k) in enumerate(struct.iter_unpack('<3f24xf4x',data[p:p+nv*44])):
                if round(k)==4:
                    keys.append([model,i,j,k,x,y,z])
            p+=nv*44+ni*4
        assert len(data)==p
    write('parked_lights','model chunk_0 vertex_0 k x_local y_local z_local',keys)
    counts=Counter(k[0] for k in keys)
    print('parked instances',len(instances),'template k4 vertices',dict(counts),
          'placed k4 vertices',sum(counts[m] for m,*_ in instances))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    main()
