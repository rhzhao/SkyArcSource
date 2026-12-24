from patchlib import change,Path
import sys,os,subprocess,csv
D=Path(__file__).resolve().parents[1]
tag,src=sys.argv[1:3]
subprocess.run([sys.executable,str(D/'tools/qa.py'),tag,'native',src],check=True)
os.chdir(D/tag/'graphics/src/apple')
p='tree_run.rs'
change(p,'    period: u8,','''    pub period: u8,
    pub view_kind: u8,
    pub tier: u8,''')
change(p,'                period,\n                frames:', '                period, view_kind: 0, tier: QUALITY,\n                frames:')
change(p,'''        assert!(
            session.weather == 0 && session.visibility == 0,
            "tree review needs clear weather"
        );
''','')
change(p,'''        let view = View {''','''        let map = self.view_kind != 0;
        let preview = self.view_kind == 2;
        let mut view = View {''')
change(p,'''            quality: QUALITY,
            preview: false,
            map: false,
            rays: std::env::var_os("SKYARC_RASTER").is_none(),
        };''','''            quality: self.tier, preview, map,
            rays: self.tier!=0 && !preview,
        };
        if map {
            view.pose=crate::session::Sample::map(session.sample().p+eye,session.sample().time);
            view.eye=Vec3::ZERO;
            view.camera=0;
            view.vp=vp*glam::Mat4::from_translation(eye);
        }''')
change(p,'scene.encode(d, cmd, targets, &view, Some(session), false);','scene.encode(d, cmd, targets, &view, if map { None }else{ Some(session) }, false);')
change(p,'if std::env::var_os("SKYARC_RASTER").is_some(){0}else{LIBRARY[usize::from(*period)]}', '''if !view.rays { 0 } else if view.map || view.quality!=1 || *period==2 {1}
                else if *period==3 {4}
                else if session.weather!=0 || session.visibility!=0 {2} else {LIBRARY[usize::from(*period)]}''')
out=D/'checks'/f'{tag}-plan.csv'
with out.open('x') as f:
 w=csv.writer(f)
 w.writerow(['id','file','view','type','period','quality','weather','visibility'])
 for i,view in enumerate(['nora','sunship','canoes','suncoast']):
  for j,(k,t,q,y,fog) in enumerate([(0,0,1,0,0),(0,1,1,0,0),(0,2,1,0,0),(0,3,1,0,0),(0,0,1,0,0),(0,1,1,0,2),(0,1,1,1,0),(0,1,1,0,0),(0,0,0,0,0),(0,1,0,0,0),(0,0,2,0,0),(0,1,2,0,0),(2,1,0,0,0),(1,1,1,0,0),(1,0,1,0,0),(0,0,1,0,0)]):
   num=630+16*i+j
   w.writerow([num,f'{num}-switch-{view}.png',view,k,t,q,y,fog])
f='tree_review.rs'
s=Path(f).read_text()
s=s[:s.index(' let stage=')]+''' fs::create_dir(&root).unwrap();
 let plan=fs::read_to_string(env::var_os("SHOT_PLAN").unwrap()).unwrap();
 let transitions=fs::read_to_string(env::var_os("SWITCH_PLAN").unwrap()).unwrap();
 let mut b=Backend::new(SIZE,0);
 let mut log=File::create_new(root.join("actual.csv")).unwrap();
 writeln!(log,"id,library,cached_delta,cached_peak,return_delta,return_peak,x,y,z").unwrap();
 let mut baselines=std::collections::BTreeMap::<String,Vec<u8>>::new();
 let compare=|a:&[u8],b:&[u8]| {
     let n=a.chunks_exact(4).zip(b.chunks_exact(4)).filter(|(x,y)|x!=y).count();
     (n,a.iter().zip(b).map(|(x,y)|x.abs_diff(*y)).max().unwrap())
 };
 let mut s=Session::new(10,true);
 let cam0=nora::camera(nora::fly(&mut s,8.8),ASPECT);
 for line in transitions.lines().skip(1){
    let f:Vec<_>=line.split(',').collect();
    let v:Vec<u8>=f[3..].iter().map(|x|x.parse().unwrap()).collect();
    b.view_kind=v[0];b.period=v[1];b.tier=v[2];
    s.set_weather(v[3]);s.visibility=v[4];
    let pose=plan.lines().find(|x| x.split(',').nth(3)==Some(f[2])).unwrap();
    let cam=if f[2]=="nora" {cam0} else {
        let values=pose.split(',').skip(6).map(|a|a.parse::<f32>().unwrap()).collect::<Vec<_>>();
        look(Vec3::from_slice(&values),Vec3::from_slice(&values[3..]),s.sample().p)
    };
    eprintln!("switch {} {} {:?}",f[0],f[2],v);
    render(&mut b,&s,cam,true);
    render(&mut b,&s,cam,true);
    let a=b.rgba();
    save(&root.join(f[1]),&a);
    let key=format!("{} {:?}",f[2],v);
    let (rn,rp)=if let Some(prior)=baselines.get(&key) {
        compare(prior,&a)
    }else{baselines.insert(key,a.clone());(0,0)};
    b.invalidate_shadows();
    render(&mut b,&s,cam,true);
    let (n,peak)=compare(&a,&b.rgba());
    let world=s.sample().p+cam.0;
    writeln!(log,"{},{},{n},{peak},{rn},{rp},{},{},{}",f[0],b.library(),world.x,world.y,world.z).unwrap();
    assert!(!b.streaming());
 }
 log.sync_all().unwrap();
 fs::write(root.join("complete.txt"),b.evidence()).unwrap();
}
'''
Path(f).write_text(s)
