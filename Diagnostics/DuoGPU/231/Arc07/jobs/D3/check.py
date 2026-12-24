"""Isolated CPU test only. Run with python3 -B check.py from jobs/D3."""
import csv,hashlib,os,subprocess,statistics
from pathlib import Path
home=Path(__file__).resolve().parent
os.chdir(home)
os.environ.update(TMPDIR=str(home),PYTHONDONTWRITEBYTECODE="1")
O=Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
B=O/'work/f230/graphics'
A=B/'src/apple'
old=O/'jobs/D1'
tool=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust')
rust=tool/'rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc'
glam=tool/'target/release/build/glam/a9b74585eb23c0a3/out/libglam-a9b74585eb23c0a3.rlib'
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def sl(s,a,b):
    i=s.index(a)
    return s[i:s.index(b,i)]
def csvrows(path):
    with path.open() as f:return list(csv.DictReader(f))
def check():
    assert digest(old/'frozen.sha256')=='00aceb0aa788f46b72b4f0724c1bf11a9e1128ad828e45eec45e89e9c2c72522'
    assert digest(old/'tiles.csv')=='105a13d8c6d7cd3d569ebbb281abba852d717ec7de36eaac543f31fc01fba894'
    assert digest(old/'parent.csv')=='487df615ffb8325f0319de6c548534b0c6e0a158b0641925ab12da3eba0d580b'
    assert digest(old/'poses.csv')=='8ac7cf29fd759f6cf54bebe88b0d020850c915fb63f83e065119b9f99621fdad'
    assert digest(old/'whole.csv')=='c4822ad6db419789c1dba48d02c353f9ac3062ec5a0c3a3209f8f69ae3d1dfd2'
    pinned=[]
    for row in (old/'frozen.sha256').read_text().splitlines():
        h,p=row.split('  ',1)
        if '/solar225/graphics/' in p:
            current=B/p.split('/solar225/graphics/')[1]
            if str(current).endswith(('trial.rs','mod.rs')):continue
            assert digest(current)==h,current
            pinned.append(current)
    assert len(pinned)==17
    inputs=pinned+[old/x for x in ('tiles.csv','parent.csv','poses.csv','whole.csv','frozen.sha256')]+[glam,rust,A/'v219.rs',home/'half.rs.txt',home/'check.py',home/'check.rs.in']
    Path('inputs.sha256').write_text(''.join(f'{digest(p)}  {p}\n' for p in inputs))
    print('PASS B230 reproduction source and atlas against D1 frozen inputs:',len(pinned),flush=True)
    s=(A/'scene.rs').read_text()
    w=(B/'src/world.rs').read_text()
    r=(A/'route.rs').read_text()
    n=(A/'route/nora.rs').read_text()
    oldblock=''.join(s.splitlines(keepends=True)[1768:1772])
    assert oldblock.startswith('            for m in &self.city {') and oldblock.count('subset(')==1
    assert 'id: self.scenery.len(),' in w and 'if self.indices.len() == start' in w
    pieces={
        'tile':sl(w,'pub struct Tile {','#[derive(Default)]\npub struct Mesh'),
        'route':sl(r,'#[derive(Clone, Copy)]\npub struct Pose','fn smooth(')+sl(n,'pub const LEAD:', '#[test]')+sl(n,'type Knot =','pub fn fly(')+sl(s,'fn planes(', 'fn send('),
        'subset':sl(s,"fn subset<'a>(", '// Same uniforms, material functions'),
        'visible':sl(s,'        let visible = |sides:', '        let proxy = if quad'),
        'half':Path('half.rs.txt').read_text(),
        'old':oldblock
    }
    assert pieces['half'].count('e.set_render_pipeline_state(')==1 and pieces['half'].count('subset(')==1
    assert not any(x in pieces['half'] for x in ('self.city.iter_mut','self.rt','reflection','mirror','shade','accel','stream','self.land','self.cars','self.fleet','upload'))
    # In-memory splice. The earlier GP219 loop has the same expression.
    # Only the exact primary source range is allowed.
    start=sum(map(len,s.splitlines(keepends=True)[:1768]))
    assert s[start:start+len(oldblock)]==oldblock
    assert s[:start].endswith('        } else {\n') and s[start+len(oldblock):].startswith('        }\n        if v3_tap {')
    assert all(x in s[:start] for x in ['b.add(&city, false)', 'b.add(&m, false)', 'let mut blocks = city.reflection_grid();','self.bind_rays(e,&u)', 'pass("District depth"', 'reflected_runs(', 'if edges219 {'])
    def allowed(new):
        return new.startswith(s[:start]) and new.endswith(s[start+len(oldblock):]) and new.count('let applied231 =')==1
    merged=s[:start]+pieces['half']+s[start+len(oldblock):]
    assert allowed(merged)
    for m in ['b.add(&city, false)','b.add(&m, false)','self.bind_rays(e,&u)','pass("District depth"','reflected_runs(', 'Self::traffic(']:
        assert not allowed(merged.replace(m,'CORRUPT',1)), m
    assert not allowed(merged.replace('for m in &self.city {',pieces['half'],1))
    print('PASS splice scope. Rejected edits to city/base RT, binding, district shadow, reflected runs, traffic, and an extra city loop',flush=True)
    template=Path('check.rs.in').read_text()
    for k,v in pieces.items():template=template.replace('@@'+k+'@@',v)
    assert '@@' not in template
    Path('probe.rs').write_text(template)
    argv=[str(rust),'--edition=2021','-O','probe.rs','--extern',f'glam={glam}','-o','probe']
    subprocess.run(argv,check=True)
    subprocess.run(['./probe',str(old)],check=True)
    # Inject one fault at a time in a separate, synthetic-only copy.
    # Require a run-time rejection by the same comparison, never a syntax failure.
    cases=[
        ('visible_rank', '((t.id ^ (t.id >> 3)) & 1) == 0', 'counts231[0] % 2 == 0'),
        ('base_skipped','!applied231 || keep231','!applied231 || !m.facade || keep231'),
        ('lost_range','!visible(&clip, t) || !range(t, detail)','!visible(&clip, t)'),
        ('preview_leak','!v.map && !v.preview','!v.map'),
        ('mirror_leak','u.origin[3] == 0. && mode219.is_none()', 'mode219.is_none()'),
        ('tile_equals_draw','u64::from(half_end231 != Some(t.far.start))','u64::from(half_end231 != Some(t.far.start) || keep231)'),
        ('reverse_pages','for m in &self.city {','for m in self.city.iter().rev() {'),
        ('double_draw','!applied231 || keep231','{ if keep231 { m.draw(e, t.far.clone()); } !applied231 || keep231 }'),
    ]
    # One compilation, one selected mutant per subprocess. Avoid touching the
    # shipped snippet or running any mutant on the archived captures.
    match='match std::env::var("D3_FAULT").unwrap().as_str() {\n'
    for key,src,dst in cases:
        assert pieces['half'].count(src)==1,(key,src)
        match+=f'"{key}" => {{\n'+pieces['half'].replace(src,dst)+'(applied231,city231) },\n'
    match+='_ => unreachable!(),\n}'
    target=pieces['half']+'\n            (applied231,city231)'
    assert template.count(target)==1
    mutated=template.replace(target,match)
    mutated=mutated[:mutated.index('fn main() {')]+'fn main(){simple();}\n'
    # Only the first five and all-visible synthetic masks are needed.
    mutated=mutated.replace('0u32..(1<<17)','[0u32,1,2,3,4,0x1ffff]')
    Path('mutants.rs').write_text(mutated)
    subprocess.run(argv[:3]+['-Awarnings','mutants.rs']+argv[4:-1]+['mutants'],check=True)
    log=[]
    for key,_,_ in cases:
        r=subprocess.run(['./mutants'],env=dict(os.environ,D3_FAULT=key),capture_output=True,text=True)
        assert r.returncode==101 and 'assertion' in r.stderr,(key,r.returncode,r.stderr)
        log.append(key+' REJECT '+r.stderr.split('panicked at ')[1].splitlines()[0]+' '+r.stderr.splitlines()[2])
    Path('negative.log').write_text('\n'.join(log)+'\n')
    print('PASS rejected',len(log),'compiled CPU mutants. See negative.log')
    rows=csvrows(Path('facade.csv'))
    original=csvrows(old/'whole.csv')
    assert len(rows)==len(original)==691
    for a,b in zip(rows,original):
        assert [a[k] for k in ('serial','t','shot','f_tris','f_draws')]==[b[k] for k in ('serial','t','shot','triangles','draws')],(a,b)
    assert rows[0]['f_tiles']=='455'
    assert rows[325]['f_tris']=='6341445'
    assert rows[325]['f_draws']=='36'
    # A second implementation works from archived F draw endpoints and
    # fixture IDs, without running the Rust selector or camera functions.
    import collections
    tilelist=csvrows(old/'tiles.csv')
    tilemap={(int(t['page']),int(t['first_index'])):t for t in tilelist}
    assert len(tilelist)==len(tilemap)==455
    split=collections.defaultdict(list)
    for r in csvrows(old/'parent.csv'):
        serial,page,lo,hi=[int(r[k]) for k in ['serial','page','first_index','end_index']]
        while lo<hi:
            tile=tilemap[page,lo]
            nxt=int(tile['end_index'])
            assert lo<nxt<=hi
            split[serial].append((page,int(tile['tile']),lo,nxt))
            lo=nxt
    selected325=set()
    for serial,row in enumerate(rows):
        parents=split[serial]
        assert len(parents)==len(set(parents)) and parents==sorted(parents)
        selected=[p for p in parents if p[1]%16 in (0,2,4,6,9,11,13,15)]
        if serial==325:selected325={(p[0],p[1]) for p in parents}
        for label,tiles in [('f',parents),('h',selected)]:
            calls=[]
            for page,tid,lo,hi in tiles:
                if calls and (calls[-1][0],calls[-1][2])==(page,lo):
                    calls[-1][2]=hi
                else:calls.append([page,lo,hi])
            n=sum((p[3]-p[2])//3 for p in tiles)
            assert [len(tiles),n,len(calls)]==[int(row[label+'_'+k]) for k in ['tiles','tris','draws']]
            if serial==325:
                actual=[[int(r[k]) for k in ['page','start_index','end_index']] for r in csvrows(Path('commands325.csv')) if r['arm']==label.upper()]
                assert calls==actual
    with open('mask.csv','w') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow([*tilelist[0].keys(),'group8','h_mask','f325','h325'])
        for t in tilelist:
            page,i=int(t['page']),int(t['tile'])
            keep=i%16 in (0,2,4,6,9,11,13,15)
            member=(page,i) in selected325
            out.writerow([*t.values(),i//8,int(keep),int(member),int(member and keep)])
    print('PASS independent archived parent expansion, mask membership, all F/H counters, 325 exact commands')
    windows=[('static' ,lambda x:x['serial']=='0'),('shot325',lambda x:x['serial']=='325')]
    for title,lo,hi in [('lead',-2,0),('full',0,21),('primary',1,21),('town',7.37,9.60),('dome',8.60,9.60),('east',16.30,17.30)]:
        windows.append((title,lambda x,l=lo,h=hi:l<=float(x['t'])<h and x['shot']=='0'))
    with open('windows.csv','w') as f:
        out=csv.writer(f,lineterminator='\n')
        out.writerow(['window','frames','sum_f_tiles','sum_h_tiles','sum_f_tris','sum_h_tris','sum_f_draws','sum_h_draws','tile_drop_pct','tri_drop_pct','draw_drop_pct','median_draw_delta_h_minus_f','max_draw_delta_h_minus_f','empty_f','empty_h'])
        for title,fn in windows:
            selected=[r for r in rows if fn(r)]
            s=[sum(int(r[k]) for r in selected) for k in ['f_tiles','h_tiles','f_tris','h_tris','f_draws','h_draws']]
            delta=[int(r['h_draws'])-int(r['f_draws']) for r in selected]
            drops=[f'{(1-s[i+1]/s[i])*100:.4f}' for i in (0,2,4)]
            if title=='town':assert len(selected)==65 and s[2]==414400472
            out.writerow([title,len(selected),*s,*drops,statistics.median(delta),max(delta),*[sum(r[k]=='0' for r in selected) for k in ['f_tiles','h_tiles']]])
    print(Path('windows.csv').read_text())
if __name__=='__main__':
    if not __debug__:raise SystemExit('run with assertions enabled')
    check()
