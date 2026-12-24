from patchlib import change,Path
import sys,os,subprocess
D=Path(__file__).resolve().parents[1]
old=D.parent/'Arc07-233/work/graphics/src'
tag,mode,src=sys.argv[1:]
r=D/tag
assert not r.exists()
subprocess.run(['cp','-cR',str(D/src),str(r)],check=True)
os.chdir(r/'graphics/src')
frame=(D/'tools/frame.rs').read_text()
frame+=('\nfn stop_and_fly(_:bool)->Session {panic!("not on old branch")}\n' if src=='base' else (D/'tools/land.rs').read_text())
frame=frame.replace('let mut live;','let live;')
if mode=='dev':
 f='gpu.rs'
 change(f,'mod traffic;', 'mod traffic;\n#[cfg(test)] pub(crate) mod tree_run;')
 change(f,'    pub(crate) post: crate::post::Post,','    pub(crate) post: crate::post::Post,\n    #[cfg(test)] review_view: std::cell::Cell<Option<(Vec3, Mat4)>>,')
 change(f,'            post: crate::post::Post::new(gpu, size),','            post: crate::post::Post::new(gpu, size),\n            #[cfg(test)] review_view: Default::default(),')
 change(f,'        let preview = map && !settings.fx;', '        #[cfg(test)] let (eye, vp) = self.review_view.get().unwrap_or((eye, vp));\n        let preview = map && !settings.fx;')
 change('session.rs','    #[cfg(feature = "apple-native")]\n    pub(crate) fn scripted','    pub(crate) fn scripted')
 Path('gpu/tree_run.rs').write_text((old/'gpu/tree_run.rs').read_text().replace('crate::apple::tree_review::CANCELLED.load(Ordering::Acquire)','false').replace('let _busy = crate::apple::tree_run::submit();','').replace('atomic::Ordering, ',''))
 change('apple/route.rs','#[cfg(feature = "apple-native")]\n#[path = "route/nora.rs"]','#[path = "route/nora.rs"]')
 with Path('lib.rs').open('a') as f:f.write('\n#[cfg(test)] #[path="apple/route.rs"] mod flight235;\n#[cfg(test)] mod test235;\n')
 Path('test235.rs').write_text(frame.replace('ROUTE','crate::flight235').replace('RUNNER','crate::gpu::tree_run'))
else:
 assert mode=='native'
 change('apple/scene.rs','let can_trace = ray::supported(d);','let can_trace = std::env::var_os("SKYARC_RASTER").is_none() && ray::supported(d);')
 path=Path('apple/tree_run.rs')
 s=(old/path).read_text()
 s=s.replace('ray::support(&d).expect("hardware ray tracing required");','if std::env::var_os("SKYARC_RASTER").is_none(){ray::support(&d).expect("hardware ray tracing required");}')
 s=s.replace('assert!(scene.supports_rt(), "A1 scene fell back to raster");','assert_eq!(scene.supports_rt(),std::env::var_os("SKYARC_RASTER").is_none());')
 s=s.replace('rays: true,','rays: std::env::var_os("SKYARC_RASTER").is_none(),')
 s=s.replace('LIBRARY[usize::from(*period)],','if std::env::var_os("SKYARC_RASTER").is_some(){0}else{LIBRARY[usize::from(*period)]},')
 path.write_text(s)
 with Path('apple/mod.rs').open('a') as f:f.write('\n#[cfg(test)] pub(crate) mod tree_run;\n#[cfg(test)] pub(crate) mod tree_review;\n')
 Path('apple/tree_review.rs').write_text('pub(crate) static CANCELLED: std::sync::atomic::AtomicBool=std::sync::atomic::AtomicBool::new(false);\n'+frame.replace('ROUTE','super::route').replace('RUNNER','super::tree_run'))
