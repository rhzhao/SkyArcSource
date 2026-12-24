"""Small CPU-only fixture with real R3 C03 selectors and 218 scene predicates."""
import os
import csv
import subprocess
import tempfile
from pathlib import Path
from assemble import ROOT, P, C03, BASE, D, LIBS, digest, write, frozen, PARENT
import host

RUST = Path("/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin")
B = D/'baseline/src218/graphics/src'
ids = ('Raster','Hardware','Daylight','ClearDusk','Nocturnal','Night')
names = ('apple',)+LIBS
index=C03.parents[2]/'input.sha256'
assert digest(index.read_bytes())=='dcd9377d7a52a2e1bf6f195a97941cf7a34a2e0e383d422544582f1cf7bf8787'
refs = {s.split('  ',1)[1]:s[:64] for s in index.read_text().splitlines()}

def pinned(path,sha):
    data=path.read_bytes()
    assert digest(data)==sha
    return {x.split('  ',1)[1]:x[:64] for x in data.decode().splitlines()}

a1=pinned(BASE.parent/'A1.sha256','03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513')
src=pinned(BASE.parent/'218.sha256','82ac9e581b7e26817cf97defc218535d2905c419b7d584cdf926d14b0005a7c6')
prev=frozen(P,PARENT)

def read(p):
    v=p.read_bytes()
    if C03 in p.parents:
        assert digest(v)==refs[str(p.relative_to(C03.parents[1]))]
    if B in p.parents:
        assert digest(v)==src[str(p.relative_to(B.parents[1]))]
    if P in p.parents:
        assert digest(v)==prev[str(p.relative_to(P))]
    print(digest(v),p,flush=True)
    return v.decode()

def between(s,b,e):
    start=s.index(b)
    return s[start:s.index(e,start)]

def inputs():
    def source(path):
        assert '"' not in str(path)
        return f'include_str!(r#"{path}"#)'
    a, pairs, stamps = [],[],[]
    for i,name in enumerate(names):
        path=BASE/(name+'.metal')
        sha=digest(path.read_bytes())
        assert sha==a1[path.name]
        stamps.append('"'+sha+'"')
        a.append('('+source(path)+',"'+sha+'")')
    # A second fixture deliberately corrupts the *actual* fallback A_SHA.
    stamps[3]='if cfg!(drift) {"bad-A-SHA"} else {'+stamps[3]+'}'
    pair_src=read(ROOT/'page/pairs.csv')
    assert digest(pair_src)==prev['page/pairs.csv']
    rows=list(csv.DictReader(pair_src.splitlines()))
    assert len(rows)==6 and {(r['library'],r['mode']) for r in rows}=={
        (lib,mode) for lib in LIBS[:3] for mode in ('split','on')}
    for r in reversed(rows):
        name,mode=r['library'],r['mode']
        origin='FS' if mode=='split' else 'F'
        full=ROOT/'page'/mode/(name+'.metal')
        slim=ROOT/'page/companion'/mode/full.name
        assert digest(full.read_bytes())==r['full_sha']
        assert digest(slim.read_bytes())==r['companion_sha']
        assert r['full_entries']=='53' and r['companion_entries']=='2'
        pairs.append('Pair{lib:Lib::%s,origin:"%s",full:%s,full_sha:"%s",companion:%s,companion_sha:"%s"}'%
            (ids[names.index(name)],origin,source(full),r['full_sha'],source(slim),r['companion_sha']))
    table=('mod table {\npub const STATE:&str="CPU_F1_ONLY";\n'
           'pub const A_SHA:[&str;6]=['+','.join(stamps)+'];\n'
           'pub static VARIANTS:&[(&str,u8,&str,&str)]=&[];\n}\n')
    # The frozen manifest, not the number of successful lookups, supplies
    # the authoritative page set and tile ordering.
    raw=read(P/'evidence/inherited/tiles.csv')
    tiles=list(csv.DictReader(raw.splitlines()))
    assert all(t['short_PSO'] in ('0','1') for t in tiles)
    assert len(tiles)==455 and len({(r['district'],r['page_0']) for r in tiles})==22
    payload=['('+','.join([str(int(r[k])) for k in ('district','page_0','tile_0','first','end')]+[
        'true' if r['short_PSO']=='1' else 'false'])+')' for r in tiles]
    constants=('static A_INPUT:[(&str,&str);6]=[\n'+',\n'.join(a)+'];\n'
               'static PAIRS:[Pair;6]=[\n'+',\n'.join(pairs)+'];\n')
    constants+='static TILES:&[(u8,u32,usize,u32,u32,bool)]=&['+','.join(payload)+'];\n'
    return table,constants

def cpu(scene,pipeline,basepath=ROOT):
    head=read(C03/'lab218_head.rs')
    tail=read(C03/'lab218_tail.rs')
    assert read(C03/'edits/10_lab_head.new').strip()==head.strip()
    assert pipeline.count(read(C03/'edits/20_pipe_libs.old'))==1
    original=read(C03/'edits/20_pipe_libs.new')
    fragment=host.picked_cpu(original)
    try:
        host.picked_cpu(original.replace('let f = lab::pick(lib, a);','let f = bypass(lib,a);'))
    except ValueError:
        pass
    else:
        raise AssertionError('unguarded second source')
    write(ROOT/'evidence/guarded_picked.rs',fragment)
    table,constants=inputs()
    # Real C03 record/partial/actual/seal and resource freeze. Diagnostics
    # are no-ops and content() gets a synthetic fixture string. No timing.
    lab=head[head.index('use std::sync::OnceLock;'):]+'\n'+table+between(
        tail,'/// Ids equal 218','// --- device RT capability')+'''
fn diag_init(_: &[String]) {}
pub(super) fn diag_clock() {}
pub(super) fn diag_lib(_:Lib,_:&str,_:&str,_:()) {}
fn summary()->String {String::new()}
fn mark(_: &str,_: &str) {}
fn freeze_content() {}
fn content()->&'static str {"cpu_frozen_content"}
'''
    for name in ('actual_for','partial','seal','actual','freeze_resources'):
        assert f'pub(super) fn {name}(' in lab
    print('C03 complete actual/partial/seal and resource freeze included; no ordinary variants')
    assert scene.index('let rev = u.mirror();') < scene.index('(&pipes.facade, &pipes.facade_mirror)') < scene.index('if m.facade { &pipes.facade } else { town }')
    fixture=read(basepath/'route_check.rs')
    if basepath==P:
        fixture+='\n'+read(ROOT/'parent_witness.rs')
    for marker,chunk in [
        ('GATES',between(scene,'fn use_daylight(', '#[test]')+between(scene,'fn use_night_town(', '#[test]')),
        ('HARDWARE',between(scene,'let hardware = self\n            .rt', '        let quality = if v.preview')),
        ('DAY',between(scene,'let specialized = self.daylight','        let pipes = self.daylight')),
        ('CLEAR',between(scene,'let pipes = self.daylight','        if clear {')),
        ('NIGHT',between(scene,'let eligible_night = use_night_town','        let clip = planes(v.vp);')),
        ('STATS',between(scene,'self.experiment218.library = if self.rt','        self.experiment218.hidden_sea')),
        ]:
        assert fixture.count('// ORIGINAL_'+marker)==1
        fixture=fixture.replace('// ORIGINAL_'+marker,chunk)
    return 'mod lab218 {\n'+lab+'}\nmod route {\n'+read(basepath/'jf1_route.rs')+'\n'+constants+fragment+fixture+'\n}\n'

def main():
    geom,scene,pipeline=[read(B/'apple'/name) for name in host.TARGETS]
    assert host.transform(geom,scene,pipeline)==(geom,scene,pipeline)
    for fn,args in [(host.proposal,(None,)),(host.transform,(geom+' jf1',scene,pipeline))]+[
            (host.transform,(geom,scene,pipeline,q,t)) for q in (0,1,2,3) for t in (None,)+names if q or t]:
        try:
            fn(*args)
        except ValueError:
            continue
        raise AssertionError('live switch')
    print('R8 retained live host off identity, active/inherited/proposal rejected',flush=True)
    bins=Path(tempfile.mkdtemp(dir=ROOT/'tmp',prefix='cpu-'))
    env=dict(os.environ,TMPDIR=str(bins),CLANG_MODULE_CACHE_PATH=str(bins/'clang'))
    survey=read(B/'world/survey.rs')
    run=between(survey,'pub(crate) fn mirror_runs(', '#[cfg(test)]')
    base=read(ROOT/'caps_check.rs').replace('// ORIGINAL_MIRROR_RUNS',run)
    base=base.replace('fn main() {','fn test_caps() {')
    driver=base+'\n'+cpu(scene,pipeline)+'''
fn main(){
    let case=std::env::args().nth(1).unwrap().parse().unwrap();
    if case==0 { test_caps(); }
    route::exercise(case);
}
'''
    (bins/'jf1_caps.rs').write_text(read(ROOT/'jf1_caps.rs'))
    (bins/'cpu.rs').write_text('#![allow(dead_code)]\n'+driver)
    subprocess.run([RUST/'rustc','--edition=2021','--cfg','test','cpu.rs','-o','cpu'],cwd=bins,env=env,check=True)
    for case in range(41):
        if case==14:
            subprocess.run([RUST/'rustc','--edition=2021','--cfg','test','--cfg','drift','cpu.rs','-o','bad'],cwd=bins,env=env,check=True)
        proc=subprocess.run([bins/('bad' if case==14 else 'cpu'),str(case)],cwd=bins,env=env,capture_output=True,text=True)
        if proc.returncode:
            raise RuntimeError(proc.stdout+proc.stderr)
        print(proc.stdout,end='')
    print('PASS CPU only, 41 isolated startup cases incl negative controls, no Metal/PSO')
if __name__=='__main__':
    assert __debug__
    main()
