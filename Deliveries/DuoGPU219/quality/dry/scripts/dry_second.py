"""Read frozen data in a fresh diagnostics directory. Never apply changes to a package."""
from common import *
import zlib,shutil,struct,math,difflib
tool=D/'jobs/CORE/R4dyn/C05/dynamic/tools'
assets=D/'packages/dry222a/proof/src/graphics/assets'
r=D/'rolls'/slug(sys.argv[1])
assert r.name.startswith('dry-search')
r.mkdir()
base=D/'rolls/terrain222B'
src=r/'src'
src.mkdir()
for h in (D/'rolls/oracle1/packets.sha256').read_text().splitlines():
 sig,p=h.split()
 a=assets/p
 assert sha(a)==sig
 q=r/(a.stem+'.bin')
 with q.open('xb') as f:f.write(zlib.decompress(a.read_bytes()))
 shutil.copyfile(a.with_suffix('.lights'),r/(a.stem+'.light'))
assert len(list(r.glob('*.bin')))==8
def emit(path,text):
 with (src/path).open('x')as f:f.write(text)
def compile_run(name,params,file,log,env={}):
 exe=r/name
 cmd=['rustc','--edition','2021','-D','warnings','-O','--extern','sky_world='+str(base/'libsky_world.rlib'),str(src/(name+'.rs')),'-o',str(exe)]
 subprocess.run(cmd,check=True,cwd=r)
 with (src/file).open('xb') as f,(src/log).open('xb') as g:
  subprocess.run([str(exe),*params],stdout=f,stderr=g,check=True,cwd=r,env={**os.environ,**env})
dyn=(base/'isolated/graphics/src/world/dyn219.rs').read_text()
emit("dyn219.rs",dyn)
search=(D/'rolls/dry-search01/dry_search.rs').read_text()
emit('dry_search.rs',search)
compile_run("dry_search",['8'],"sites8.csv","counts8.log")
assert sha(src/'sites8.csv')==sha(D/'rolls/dry-search01/sites8.csv')
sites=rows(src/'sites8.csv')
def rank(z):
 return min(float(z['min_feature_margin']),float(z['struct_buffer_local']),20.)-float(z['relief_span'])*10-abs(float(z['dy']))*.6-abs(float(z['distance'])-(65. if z['kind']=='near' else 500.))*.1
sel=[next(z for z in rows(D/'rolls/dry-search02/map/shortlist.csv') if z['kind']==k and z['tall_boxes']=='0') for k in ('near','far')]
assert [(q['dx'],q['dz'])for q in sel]==[('80','-72'),('-16','-496')]
output(src/'choice.csv',[dict(z,rank=rank(z))for z in sel])
def one(s,x,y):
 assert s.count(x)==1,(x,s.count(x))
 return s.replace(x,y)
# Write triangles whose footprint box overlaps the 160 m neighborhood. Long crossing polygons included.
occ=search[:search.index('fn main()')].replace("use std::{env, fs};","use std::fs;")+"""
fn main(){
 let s=shell_f32();
 let mut occ=vec![];
 let mut own=vec![];
 let mut extra=vec![];
 let mut trees=vec![];
 let mut others=vec![];
 let sites=[[0.,0.],[80.,-72.],[-16.,-496.]];
"""+search[search.index('    for packet in'):search.index('            counts[0] += 1;')].replace('for _ in 0..m {','let start=pos; for _ in 0..m {')+"""
 let mine=packet==6 && (FIRST..=LAST).contains(&id);
 if !mine && !sites.iter().any(|p|lo[0]<=s[0]+p[0]+160.&&hi[0]>=s[0]+p[0]-160.&&lo[1]<=s[2]+p[1]+160.&&hi[1]>=s[2]+p[1]-160.){continue;}
 let dest=if mine{&mut own}else if NOT_STRUCT.contains(&k){&mut extra}else{&mut occ};
 dest.extend_from_slice(&b[start..start+36]);
 if m==4{
  dest.extend_from_slice(&b[start..start+12]);
  dest.extend_from_slice(&b[start+24..start+48]);
 }
 }
 for (j,q) in ragged::<12>(&b,&mut pos).into_iter().enumerate(){
 if packet==6 && j==SHELL_INDEX {continue;}
 for v in q{others.extend_from_slice(&v.to_le_bytes());}
 }
 let _lamps=ragged::<4>(&b,&mut pos);
 for q in ragged::<9>(&b,&mut pos){for v in q{trees.extend_from_slice(&v.to_le_bytes());}}
 assert_eq!(pos,b.len());
 }
 assert_eq!(own.len(),3245*36);
 fs::write("others.raw",others).unwrap();
 fs::write("trees.raw",trees).unwrap();
 for (name,mut buf) in [("occ",occ),("own",own),("extra",extra)]{
 assert_eq!(buf.len()%36,0);
 let n=(buf.len()/36) as u32;
 let mut b=n.to_le_bytes().to_vec(); b.append(&mut buf);
 fs::write(format!("{name}.raw"),b).unwrap();
 println!("{name} {n}");
 }
}
"""
emit('extract.rs',occ)
compile_run("extract",[],"triangles.log","extract.log")
views=(tool/'views.rs').read_text()
views=views.replace('../dyn219.rs','dyn219.rs').replace('sky_world::ground','sky_world::relief::surface').replace('DYN-{ids:02}','DRY-{ids:02}').replace('within 600 m','within 160 m').replace('q[1] < g(q[0], q[2]) + 1.0','q[1] < g(q[0], q[2]).max(w(q[0],q[2])) + 1.0')
views=views.replace('dyn219::NEAR','[80.,-72.]').replace('dyn219::FAR','[-16.,-496.]')
views=one(views,'let k06 = load(&args[2]);','let k06 = load(&args[2]); let extra=load(&args[3]);')
views=one(views,'// f32 words, computed once from f64.',"""
            let other_hits=pts.iter().map(|p|extra.iter().filter(|t|hits(t,eye,*p)).count()).sum::<usize>();
            eprintln!("other (nonstructural triangle proxy) intersections: {other_hits}");
            let tree_buf=std::fs::read("trees.raw").unwrap();
            let mut crown_hits=0;
            for raw in tree_buf.chunks_exact(36){
              let q:[f64;5]=std::array::from_fn(|i|f32::from_le_bytes(raw[i*4..i*4+4].try_into().unwrap()) as f64);
              for p in &pts{
                let d=sub(*p,eye);
                let u=(((q[0]-eye[0])*d[0]+(q[2]-eye[2])*d[2])/(d[0]*d[0]+d[2]*d[2])).clamp(0.,1.);
                let pt=add(eye,mul(d,u));
                if (pt[0]-q[0]).hypot(pt[2]-q[2])<1.45*q[4]+1. && pt[1]<q[1]+q[3]+1. {crown_hits+=1;}
              }
            }
            eprintln!("trees intersecting the nine rays (height tested at closest xz): {crown_hits}");
            // f32 words, computed once from f64.""")
emit('views.rs',views)
basegeom=(D/'rolls/dry-search02/map/before.raw').read_bytes()
data=(r/'occ.raw').read_bytes()[4:]+basegeom
assert len(data)%36==0
(r/'plus.raw').write_bytes(struct.pack('<I',len(data)//36)+data)
compile_run("views",['plus.raw','own.raw','extra.raw'],"views.json","sight.log")
v=load(src/'views.json')
assert len(v['views'])==6 and [v[x+'_dy_bits']for x in ['near','far']]==[q['dy_bits']for q in sel]
assert max(z['miss_m'] for z in v['views'])<.001
assert all(z['distance']<=140 for z in v['views'])
assert [z["id"] for z in v["views"]]==['DRY-%02d'%i for i in range(1,7)]
lines=[]
for z in v['views']:
 b=z['bits']
 vec=lambda k:'['+', '.join('0x'+a for a in b[k])+']'
 lines.append('    ("DYN-%s", "%s", "%s", %s, 0x%s, 0x%s, %s),\n'%(z['id'][-2:],z['site'],z['side'],vec('eye'),b['yaw'],b['pitch'],vec('target')))
new=dyn[:dyn.index('    // evidence/views.json (dynamic/tools/views.rs)')]+'    // Alternate fixture. DRY-01 through DRY-06. Do not mix with original records.\n'+''.join(lines)+dyn[dyn.index('];\npub fn frozen_views()'):]
new=new.replace('[60., 25.]','[80., -72.]').replace('[400., -300.]','[-16., -496.]')
for role in ['near','far']:
 before=role.upper()+'_DY_BITS: u32 = 0x0000_0000;'
 new=one(new,before,role.upper()+'_DY_BITS: u32 = 0x'+v[role+'_dy_bits']+';')
new=new.replace('from the original survey (222)','from the alternate contact terrain').replace('dynamic/tools/sites.py, evidence/sites.log','dry_search.rs and choice.csv').replace('evidence/views.json','views.json')
assert new.count('80., -72.')==1 and new.count('-16., -496.')==1
emit('alternate.rs',new)
def diff(a,b):return ''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile='a/graphics/src/world/dyn219.rs',tofile='b/graphics/src/world/dyn219.rs'))
emit('alternate.patch',diff(dyn,new))
run=(base/'isolated/guard.rs').read_text()
test=run[:run.index('fn main()')].replace('graphics/src/world/dyn219.rs','alternate.rs').replace('fn terrain()','#[allow(dead_code)] fn terrain()')+"""
fn main(){
 let (raw,_)=real();
 let g=supervised_terrain();
 let buf=std::fs::read("others.raw").unwrap();
 let mut pos=0;
 let others:Vec<[f32;12]>=(0..buf.len()/48).map(|_|f32s(&buf,&mut pos)).collect();
 assert_eq!(others.len(),2039);
 for off in [NEAR,FAR]{
 let p=destination(g,off,&others).unwrap();
 let mut obstacle=shell_f32();obstacle[0]+=p[0];obstacle[2]+=p[2];
 assert!(destination(g,off,&[obstacle]).is_err());
 }
 let (r,b,s,v)=run(Mode::Base,g,&others,&raw);
 assert!(r.ok&&v.len()==6);
 for m in [Mode::Remove,Mode::Move,Mode::Undo,Mode::Redo,Mode::Rebuild,Mode::Paint,Mode::Reject]{
   let (x,f,h,z)=run(m,g,&others,&raw);
   assert!(x.ok&&v==z);
   if matches!(m,Mode::Undo|Mode::Reject){assert!(f==b&&h==s);}else{assert!(f!=b);}
   if m==Mode::Redo {
    let (a,fb,hb,zb)=run(Mode::Move,g,&others,&raw);assert!(a.ok&&fb==f&&hb==h&&zb==z);
   }
   eprintln!("{m:?} checks={} base_exact={} faces={} shells={}",x.ok,f==b&&h==s,f.len(),h.len());
 }
 eprintln!("All 8 operations with 2039 other district shells as the overlap list. No settlement input.");
}
"""
emit('trial.rs',test)
compile_run("trial",[],"simulation.log","trial.log",env={'DYN219_RAW06':str(r/'06.bin'),'DYN219_LIGHTS06':str(r/'06.light')})
put(src/'record.json',dict(at=now(),inputs={str(p):sha(p) for p in [base/'libsky_world.rlib',base/'isolated/guard.rs',tool/'views.rs',D/'rolls/oracle1/packets.sha256',K/'dry_second.py',D/'rolls/dry-search02/map/before.raw',D/'rolls/dry-search02/map/shortlist.csv',*[assets/x.split()[1] for x in (D/'rolls/oracle1/packets.sha256').read_text().splitlines()],*[ (assets/x.split()[1]).with_suffix('.lights') for x in (D/'rolls/oracle1/packets.sha256').read_text().splitlines() ]]},files=tree(src),toolchain=subprocess.check_output(['rustc','-V'],text=True).strip(),status="CPU proposal only; runtime settlement/no FP effects/screens/hot edits not verified"))
print((src/'trial.log').read_text())
