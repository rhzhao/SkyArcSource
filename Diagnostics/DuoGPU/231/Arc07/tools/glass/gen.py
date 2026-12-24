from pathlib import Path
import hashlib,difflib
if not __debug__:raise RuntimeError()
D=Path(__file__).resolve().parents[2];root='graphics/src/apple'
T=D/'work/labglass'/root
L=D/'work/labfc'/root
def change(t,a,b):
 assert t.count(a)==1,(a,t.count(a))
 return t.replace(a,b)
dif=[]
def save(f,t):
 old=(L/f).read_text();assert old==(T/f).read_text()
 (T/f).write_text(t)
 dif.extend(difflib.unified_diff(old.splitlines(True),t.splitlines(True),'a/'+root+'/'+f,'b/'+root+'/'+f))
f='pipeline.rs'
t=(L/f).read_text()
a=t.index('    let (text,hex)=match choice.as_str()')
b=t.index('    let lib=d.new_library_with_source(text',a)
opts=''
for tag in ('COPY','HLP'):
 p=D/f'jobs/A2/fix/out/daylight-{tag}.metal'
 assert p.read_bytes()==(D/f'tools/hlp/r2/{tag}.metal').read_bytes()
 assert p.read_bytes().startswith((T/'bench219/F/daylight.metal').read_bytes())
 opts+=f'        "{tag}"=>(include_str!("{p}"),"{hashlib.sha256(p.read_bytes()).hexdigest()}"),\n'
t=t[:a]+'''    let (text,hex)=match choice.as_str(){
'''+opts+'''        _=>panic!("unexpected route")
    };
    let name="hlp_facade_fs";
'''+t[b:]
t=change(t,'let ps=make231(&lib,keeper,','let ps=make231(&lib,None,')
t=change(t,'{choice},{}",if fc {"231:bool:true"}else{"none"}','{choice},none"')
save(f,t.replace('"P1B"','"GLASS"').replace('"NEUTRAL"','"ISOLATED"'))
f='scene.rs';t=(L/f).read_text()
t=change(t,'let alt=extra && n31==0;', 'let alt=extra;')
t=change(t,'if !measured {r.uses=0;r.switches=0;r.pages=0;}','if !measured {r.uses=0;r.switches=0;r.pages=0;r.profile=0;r.source="";}')
save(f,t.replace('"P1B"','"GLASS"').replace('"NEUTRAL"','"ISOLATED"'))
f='review.rs';t=(L/f).read_text()
t=change(t,'let mode=env::var("SKYARC_LAB_GATE").unwrap_or_else(|_|String::from("F"));','''let mode=env::var("SKYARC_LAB_GATE").unwrap();
    let alt=env::var("SKYARC_CONTROL").unwrap();
    assert_eq!(mode=="F",alt=="F");
    fs::write(dir.join("EXPERIMENT.txt"),format!("macOS only; daytime; host library F plus measured route {mode}/{alt}; requires routes.csv, LAB_LINK, LAB_ROUTE, draws.csv; never grade as F by platform.txt alone.")).unwrap();''')
save(f,t)
(D/'tools/glass/entry.diff').write_text(''.join(dif))
