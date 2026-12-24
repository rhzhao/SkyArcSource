"""Independent CPU cross-check for no-facade windows. Does not invoke project builds or Metal."""
from evidence import ROOT, GPU, P225SRC, SHA, digest, read, js, rows, manifest, need, MED, MS, ms
import argparse, csv, json, os, subprocess
from pathlib import Path
from decimal import Decimal
from collections import defaultdict

D1=GPU/'228/F406/jobs/D1'
APP=P225SRC/'graphics/src/apple'
RUST=Path('/Volumes/SkyArcStorage/Library/SkyArc/Rust/rustup/toolchains/stable-aarch64-apple-darwin/bin/rustc')
HEAD='''use glam::{Vec3, Vec4, Mat4, Quat};
struct Tile { page: u32, first: u32, end: u32, center: Vec3, radius: f32, reach: f32 }
'''
START='''
fn main(){
    let files: Vec<_>=std::env::args().collect();
    let tiles: Vec<_>=std::fs::read_to_string(&files[1]).unwrap().lines().skip(1).map(|l| {
        let x:Vec<_>=l.split(',').collect();
        let tile=Tile{page:x[0].parse().unwrap(),first:x[2].parse().unwrap(),end:x[3].parse().unwrap(),
            center:Vec3::new(x[4].parse().unwrap(),x[5].parse().unwrap(),x[6].parse().unwrap()),
            radius:x[7].parse().unwrap(),reach:x[8].parse().unwrap()};
        assert!(tile.first<tile.end && tile.first%3==0 && tile.end%3==0);
        assert!(tile.center.is_finite() && tile.radius>0. && tile.reach>0.);
        tile
    }).collect();
    assert_eq!(tiles.len(),455);
    assert_eq!((tiles.first().unwrap().page,tiles.last().unwrap().page),(1,22));
    for p in tiles.windows(2) {
        assert!((p[0].page==p[1].page && p[0].end==p[1].first) ||
                (p[0].page+1==p[1].page && p[1].first==0));
    }
    println!("serial,view,triangles,tiles,best_plane_range_margin_m,contiguous_intervals");
    for (j,line) in std::fs::read_to_string(&files[2]).unwrap().lines().enumerate() {
        let x:Vec<f32>=line.split(',').map(|a|a.parse().unwrap()).collect();
        let t=frame_time(j);
        let ticks=((t+LEAD)*120.).round() as u32;
        let s=at(ticks as f32/120.-LEAD);
        let (eye,vp)=camera(s,2853./2007.);
        let absolute=s.p+eye;
        assert_eq!(x.len(),9);
        assert_eq!(j+1,x[0] as usize);
        assert!((x[1]-t).abs()<0.000006);
        assert_eq!(PHOTOS.contains(&j.wrapping_sub(60)),x[2]==1.);
        for (v,&expected) in s.p.to_array().into_iter().chain(absolute.to_array()).zip(&x[3..]){
            assert!((v-expected).abs()<=0.00075);
        }
        // With infinite cutoff a negative control is conservative for finite cutoff as well.
        let cutoff=f32::INFINITY;
        let y=s.p.y;
'''
END='''
        for (view,sides,detail) in [("main",planes(vp),1.0f32),("mirror",planes(vp*reflect),0.18f32)] {
            let mut runs:Vec<(u32,u32,u32)>=Vec::new();
            let (mut tri,mut count,mut best)=(0,0,f32::NEG_INFINITY);
            for tile in &tiles {
                let c=tile.center-s.p;
                let side_margin=sides.iter().map(|p|p.dot(c.extend(1.))+tile.radius).fold(f32::INFINITY,f32::min);
                let range_margin=tile.reach*detail+tile.radius-tile.center.distance(absolute);
                best=best.max(side_margin.min(range_margin));
                if visible(&sides,tile) && range(tile,detail) {
                    tri+=(tile.end-tile.first)/3;
                    count+=1;
                    if let Some(last)=runs.last_mut() {
                        if last.0==tile.page && last.2==tile.first { last.2=tile.end; continue; }
                    }
                    runs.push((tile.page,tile.first,tile.end));
                }
            }
            let spec=runs.iter().map(|(p,a,b)|format!("{p}:{a}:{b}")).collect::<Vec<_>>().join("|");
            println!("{},{},{},{},{},{}",j+1,view,tri,count,best,spec);
        }
    }
}
'''
def writecsv(path,data):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
def run(out,results):
    need(out.parent==ROOT and results.parent==ROOT,'job-local directories only')
    out.mkdir(exist_ok=False)
    digest(D1/'handoff.sha256','2b0cb47fbfb3fdd54562c54d6e4da1d27712ff1e269617645e0ca06c4842eef5')
    hand=manifest(D1/'handoff.sha256')
    for name in ('frozen.sha256','frozen.rs','tiles.csv','poses.csv','whole.csv','parent.csv'):
        digest(D1/name,hand[name])
    inputs=manifest(D1/'frozen.sha256')
    glam,=[Path(k) for k in inputs if k.endswith('.rlib') and 'libglam-' in k]
    for path in (APP/'scene.rs',APP/'frame.rs',glam): digest(path,inputs[str(path)])
    pins=js(results/'checks.json')
    digest(ROOT/'evidence.py',pins['source'])
    for name in ('fixed_samples.csv','runs.csv'):digest(results/name,pins['hashes'][name])
    poses=read(D1/'poses.csv').splitlines()
    physical=[r for r in rows(results/'runs.csv') if r['build']=='225' and r['mode']=='nora-photos']
    need(len(physical)==6,'fixed run count')
    for r in physical:
        data=Path(r['path'])/'data'
        for f in ('flight','nora'):digest(data/(f+'.csv'),r[f+'_sha'])
        observed=[','.join([n['serial'],f['t'],n['shot'],f['x'],f['y'],f['z'],n['cx'],n['cy'],n['cz']]) for f,n in zip(rows(data/'flight.csv'),rows(data/'nora.csv'))]
        need(observed==poses and len(poses)==690,('different 225 poses',r['run']))
    src=read(D1/'frozen.rs')
    route=src[src.index('#[derive(Clone, Copy)]\npub struct Pose'):src.index('const PACKS:')]
    scene=read(APP/'scene.rs')
    frame=read(APP/'frame.rs')
    predicate=scene[scene.index('        let visible = |sides:'):scene.index('        let proxy = if quad')]
    transform=frame[frame.index('        let reflect =\n'):frame.index('        let vp = Mat4::from_cols_array(&self.vp) * reflect;')]
    need('origin: s.p.extend(0.)' in frame and 'visible(&sides, t) && range(t, 0.18)' in scene and 'let absolute = s.p + eye;' in scene,'transform gates')
    need(scene[scene.index('fn planes(vp:'):scene.index('fn send(e:')] in route,'plane formula')
    program=HEAD+route+START+transform+predicate+END
    (out/'control.rs').write_text(program)
    version=subprocess.check_output([str(RUST),'--version','--verbose'],text=True)
    cmd=[str(RUST),'--edition=2021','-O','--extern','glam='+str(glam),'control.rs','-o','control']
    subprocess.run(cmd,cwd=out,check=True)
    with (out/'views.csv').open('x') as f:
        subprocess.run([str(out/'control'),str(D1/'tiles.csv'),str(D1/'poses.csv')],stdout=f,cwd=out,check=True)
    view={(int(r['serial']),r['view']):r for r in rows(out/'views.csv')}
    need(len(view)==1380,'missing views')
    parent=defaultdict(list)
    for r in rows(D1/'parent.csv'):
        if int(r['serial']):parent[int(r['serial'])].append(':'.join(r[k] for k in ('page','first_index','end_index')))
    whole=rows(D1/'whole.csv')[1:]
    need(len(whole)==690,'missing main records')
    for serial,r in enumerate(whole,1):
        v=view[serial,'main']
        need(serial==int(r['serial']) and v['triangles']==r['triangles'] and int(r['draws'])==len(parent[serial]) and v['contiguous_intervals']=='|'.join(parent[serial]),('main intervals',serial))
    need(int(view[325,'main']['triangles'])==6341445,'frame 325')
    candidates=[s for s in range(61,691) if all(int(view[s,k]['triangles'])==0 for k in ('main','mirror'))]
    samples=rows(results/'fixed_samples.csv')
    selected=[r for r in samples if int(r['serial']) in candidates]
    if selected:writecsv(out/'samples.csv',selected)
    summary=[]
    for period in ('0','1'):
        group=[r for r in selected if r['period']==period]
        for stratum in ('all','quiet'):
            sub=[r for r in group if stratum=='all' or all(int(r[k])==0 for k in ('uploads','charged','pending'))]
            if not sub: continue
            for a,b in (('A','FS'),('FS','F'),('A','F')):
                pair=[(int(Decimal(r[a+'_ms'])*MS),int(Decimal(r[b+'_ms'])*MS)) for r in sub]
                diffs=[x-y for x,y in pair]
                summary.append(dict(period=period,stratum=stratum,contrast=a+'-'+b,n=len(pair),positive=sum(v>0 for v in diffs),negative=sum(v<0 for v in diffs),
                    delta_pose_median_ms=ms(MED(diffs)),delta_medians_ms=ms(MED([x for x,y in pair])-MED([y for x,y in pair])),
                    uploads=sum(int(r['uploads']) for r in sub),charged=sum(int(r['charged']) for r in sub),pending_frames=sum(int(r['pending']) for r in sub)))
    if summary:writecsv(out/'summary.csv',summary)
    checks=dict(compiler=version,cmd=cmd,pose_matches=690*len(physical),main_interval_sequences_checked=690,
       main_intervals=sum(len(a) for a in parent.values()),main_325=view[325,'main']['triangles'],mirror_325=view[325,'mirror']['triangles'],
       zero_both_serials=candidates,zero_both_max_margin_m=max((float(view[i,k]['best_plane_range_margin_m']) for i in candidates for k in ('main','mirror')),default=None),
       archive={str(path):h for path,h in SHA.items() if path.parent!=out},outputs={p.name:digest(p) for p in sorted(out.iterdir()) if p.suffix in ('.rs','.csv')})
    (out/'checks.json').write_text(json.dumps(checks,indent=2)+'\n')
    print({k:v for k,v in checks.items() if k not in ('archive','outputs','compiler','cmd')})
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',nargs='?',default='control')
    parser.add_argument('--results',default='result')
    args=parser.parse_args()
    run((ROOT/args.directory).resolve(),(ROOT/args.results).resolve())
