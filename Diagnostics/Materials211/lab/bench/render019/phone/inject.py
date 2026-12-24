"""Build 189, single process ABBA. No selectors exist in the release copy."""
from pathlib import Path
import os
root=Path(os.environ["X"]).resolve()
lab=root/"phone189"
assert root == Path("/Volumes/SkyArcStorage/Diagnostics/0.10.19/metal")
a=Path("graphics/src/apple")
# Do not mix second-pass Mac code into a phone build or overwrite evidence.
if not __debug__ or (lab/a/"lab019").exists() or (root/"Build189").exists():
    raise RuntimeError("Requires a fresh phone189 snapshot and validation assertions")
if (lab/a/"scene.rs").read_bytes() != (root/"frozen"/a/"scene.rs").read_bytes():
    raise RuntimeError("Expected the unmodified scene in the version-only clone")
if "flags_019" in (root/"src189"/a/"pipeline.rs").read_text():
    raise RuntimeError("Run lab.py before inject.py. Run refine.py only after the phone source is sealed.")

old=Path(os.environ["E"])/"src187"/a
def sub(s,pattern,value):
    assert s.count(pattern)==1,pattern
    return s.replace(pattern,value)
def put(f,s):
    dst=lab/a/f
    assert dst.resolve().is_relative_to(lab)
    dst.write_text(s)
variants="ASGWIHBDFCVPUOZ"
arms=variants+"JLMQRTKYEX"
s=(old/"trial.rs").read_text()
s=sub(s,'b"ABDHKMLJFGTWR"',f'b"{arms}"')
# Retain the original 187 frame CSV contract. A repeated leading A is
# recorded as a separate cold image. Do not discard any slot silently.
put("trial.rs",s)
s=(old/'render.rs').read_text().replace("scene.urban_arm","scene.isolation")
put("render.rs",s)
s=(root/'src189'/a/'pipeline.rs').read_text()
s=sub(s,'    fn compile(d: &DeviceRef, rt: bool, src: &str)', '    pub(super) fn compile(d: &DeviceRef, rt: bool, src: &str)')
put('pipeline.rs',s)
s=(root/'src189'/a/'scene.rs').read_text()
s=sub(s,"pub(super) isolation: u8,","pub(super) isolation: u8,\n    labs: std::collections::BTreeMap<u8,Programs>,")
s=sub(s,"isolation: b'A',","isolation: b'A',labs,")
match=[]
folder=lab/a/'lab019'
folder.mkdir(exist_ok=True)
for arm in variants.replace('A',''):
    src=(root/'variants'/f'{arm}.metal').read_bytes()
    (folder/f'{arm}.metal').write_bytes(src)
    match.append(f"""                b'{arm}' => include_str!("lab019/{arm}.metal"),""")
s=sub(s,"        let sampler = SamplerDescriptor::new();","""        // Build only requested libraries outside the measurement window.
        let mut labs = std::collections::BTreeMap::new();
        let args:Vec<_> = std::env::args().collect();
        let selection=args.windows(2).find(|p|p[0]=="--isolate"||p[0]=="--flight-arm")
            .map(|p|p[1].as_str()).unwrap_or("A");
        for x in selection.bytes() {
            let id = if b"RTKYEX".contains(&x) {b'D'} else {x};
            if labs.contains_key(&id) {continue;}
            let src=match id {
"""+'\n'.join(match)+"""
                _ => continue,
            };
            let tic=Instant::now();
            let item=objc::rc::autoreleasepool(||Programs::compile(d,true,src))?;
            eprintln!("SkyArc 019 pipeline={} GPU={} compile={:?} memory={}",id as char,d.name(),tic.elapsed(),d.current_allocated_size());
            labs.insert(id,item);
        }
        let sampler = SamplerDescriptor::new();""")
s=sub(s,"        let clip = planes(v.vp);","""        let arm=self.isolation;
        if arm!=b'A' {
            assert!(hardware.is_some() && !map && v.quality==1 && u.optics[..2]==[1.,1.]);
            if b"DFPURTKYEX".contains(&arm) {
                assert!(v.period<2 && u.sun[3]>0. && u.canopy_origin[3]==0.);
            }
        }
        if arm==b'Q' {self.mist_test=MistTest::Clear;u.aero[0]=0.;u.pulse=[0.;4];}
        let pipes=if b"AJLMQRTKYEX".contains(&arm) {pipes} else {&self.labs[&arm]};
        let specific=|mask:&[u8]| if mask.contains(&arm) {&self.labs[&b'D']} else {pipes};
        let clip = planes(v.vp);""")
s=sub(s,"            let rev = u.mirror();","            let pipes=specific(b\"Y\");\n            let rev = u.mirror();")
s=sub(s,"        let town = &pipes.town;",'        let town = &specific(b"TX").town;')
s=sub(s,"if m.facade { &pipes.facade } else { town }",'if m.facade { &specific(b"TX").facade } else { town }')
for field,abc in [('grove','EX'),('land','RX'),('ridge','RX'),('sea','K')]:
    s=sub(s,f'e.set_render_pipeline_state(&pipes.{field});',f'e.set_render_pipeline_state(&specific(b"{abc}").{field});')
put("scene.rs",s)
print("Build 189",arms)
# Generate recorder from the earlier vetted driver, narrowing to build 189.
here=Path(__file__).resolve().parent
base=here.parents[1]/"render013/endurance"
s=(base/"record.py").read_text()
for check in ("args.build","run['build']"):
    s=sub(s,f"('ANVC' if {check}==186 else 'ABDHKMLJFGTWR')",repr(arms))
s=s.replace("(186,187)","(189,)").replace("'06 07 11 20 21 25 34 35 39 48 49 53 54 55'","'03 06 07 11 12 13 14 17 20 21 25 26 27 28 31 34 35 39 42 48 49 53 54 55 56'")
s=s.replace("{'06':2.,'07'", "{'03':3.5,'14':7.85,'06':2.,'07'")
s=sub(s,"    if ((args.build==186 and 'N' in args.arms) or (args.build==187 and set(args.arms)-{'A'})) and args.mode!='validate':\n        assert all(int(i)>42 for i in args.shots.split(',')) and args.mode not in ('city','sweep')",
"""    if set('DFPURTKYEX') & set(args.arms) and args.mode!='validate':
        assert all(int(i)<=28 for i in args.shots.split(',')) and args.mode not in ('city','sweep')""")
s=sub(s,"    assert seen==list(range(len(steps)))","""    assert 'Apple A20 Pro GPU' in (path/'launch.log').read_text(errors='replace')
    assert seen==list(range(len(steps)))""")
s=sub(s,"    if args.mode=='flight':","    if args.mode=='flight':")
(here/"record.py").write_text(s)
s=(base/"reduce.py").read_text()
s=s.replace("and (int(r['id'])-1)%14 in (8,9,10)","and ((int(r['id'])-1)%14 in (8,9,10) or r['variant']=='M')")
(here/"reduce.py").write_text(s)
