"""Offline traffic and light reference. Pure extracted f230 arithmetic, no renderer or upload."""
from pathlib import Path
import json
import struct
import subprocess
import zlib
from cpu232 import A, B, HERE, TOOLS, extract, lib, digest

def reference(out):
    src=B/'graphics/src'
    world=src/'world'
    assets=B/'graphics/assets'
    t=(src/'traffic.rs').read_text().split('#[cfg(test)]')[0].replace('../assets/',str(assets)+'/')
    dist=(world/'district.rs').read_text()
    studio=(world/'district/studio06.rs').read_text()
    zone=(world/'kovik.rs').read_text()
    scene=(A/'scene.rs').read_text()
    # Extract the exact visibility condition and vertex nose expression.
    test=extract(scene,'                if crate::world::kovik::zone(pos.x, pos.z)','                let [r, g, b] = car.tint;')
    nose=extract(scene,'                    nose: m','                    v: buffer(d, m.vertices)').strip()[6:].rstrip(',')
    pre=(out/'camera_cpu.rs').read_text().split('fn main(){')[0]
    source=('#![allow(dead_code)]\nuse glam::Vec4;\n'+pre
        +'mod traffic {\n'+t+'\n}\nmod world {\nmod studio06 {\n'
        +extract(studio,'pub(in crate::world) const DOWNTOWN:','];')+'];\n}\n'
        +extract(dist,'fn inside(poly:', 'pub(super) fn island(')
        +'pub mod kovik {\n'+extract(zone,'fn atlas_cell(','#[test]').replace('../../assets/',str(assets)+'/')+'\n}\n}\n'
        +extract(scene,'fn planes(vp:', 'fn send(')+'''
fn main(){
    let f=traffic::for_map(true);
    for j in 0..690 {
        let ticks=(4*j) as f32;
        let p=at(ticks/120.-LEAD);
        let (relative,vp)=camera(p,2853./2007.);
        let eye=p.p+relative;
        let time=(ticks+2.)/120.;
        let clip=planes(vp);
        let cut=f32::INFINITY;
        let mut poses=Vec::<[u32;11]>::new();
        for m in &f.models {
            let nose='''+nose+''';
            for car in &m.cars {
                let (pos,q)=f.pose(car,time);
'''+test+'''
                let [r,g,b]=car.tint;
                poses.push([pos.x,pos.y,pos.z,q.x,q.y,q.z,q.w,r,g,b,nose].map(f32::to_bits));
            }
        }
        println!("{:?}",poses);
    }
}
''')
    path=out/'traffic_cpu.rs'
    path.write_text(source)
    subprocess.run([TOOLS/'rustc','--edition=2021','-O','--cfg','feature="survey143"',path,
                    '--extern','glam='+str(lib('glam','a9b74585eb23c0a3')),'-o',out/'traffic_cpu'],check=True)
    data=subprocess.check_output([out/'traffic_cpu'],text=True)
    (out/'traffic_cpu.jsonl').write_text(data)
    rows=[json.loads(x) for x in data.splitlines()]
    assert len(rows)==690
    stats={i:binding(row) for i,row in enumerate(rows,-60)}
    summary={'source':digest(path),'rows':len(rows),'empty':[i for i,k in stats.items() if k[0]==0],
             'assets':{f:digest(assets/f) for f in ('traffic.bin','atlas152/zones.bin')},
             'traffic':digest(out/'traffic_cpu.jsonl'),'stats':stats}
    (out/'traffic-summary.json').write_text(json.dumps(summary,indent=2))
    print('CPU visible vehicles',len(stats),'empty',summary['empty'][:10],flush=True)
    return stats

def binding(row):
    return [len(row),zlib.crc32(b''.join(struct.pack('<11I',*v) for v in row))]
