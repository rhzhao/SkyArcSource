"""Reuse the 217 production Mac MetalFX Spatial Scaler with its original color and dimensions.
Only during explicit q1 offscreen end-to-end diagnostics. No HUD, no drawable or presentation.
"""
from prep_host import once,Path,os,sys
def apply(r):
 r=Path(r).resolve()
 assert r.parent==Path(os.environ['D']) and r.name.startswith(('level','fx','occ','finaltest','testb','halo','render','mountain','glass','dynlight','srad','allss'))
 a=r/'graphics/src/apple';b=r/'bench/render025'
 z=a/'review.rs'
 s=z.read_text();fragment=s[s.index('    fn take(\n',s.index('impl SampledFrame {')):s.index('    fn save(self)',s.index('impl SampledFrame {'))]
 assert fragment.count('targets: &Targets')==1
 second=fragment.replace('fn take(', 'fn take_raw(').replace('targets: &Targets,','src: &TextureRef,').replace('let [w, h] = targets.size.map(u64::from);','let (w,h)=(src.width(),src.height());').replace('if std::env::var_os("DIAG_PREGRADE").is_some() { &targets.image } else { &targets.color },','src,')
 assert 'targets.' not in second
 once(z,fragment,fragment+second)
 for name in ['nora.rs','replay.rs']:
  z=b/name;s=z.read_text()
  needle='        let t=Targets::new(&d,[w,h]).unwrap();'
  once(z,needle,needle+'''
        let scaled=env::var("DIAG_SPATIAL").as_deref()==Ok("1");
        let scale31=scaled.then(|| {
            assert!(quality==1 && env::var_os("DIAG_PREGRADE").is_none());
            super::fx::Scaler::new(&d,[w,h],[2853,2007]).expect("217 spatial scaler unavailable")
        });
        eprintln!("Mac spatial active={scaled} [{w},{h}]");
        let (ow,oh)=if scaled {(2853u32,2007u32)} else {(w,h)};''')
  s=z.read_text()
  needle='let cpu='+('start' if name=='nora.rs' else 'begin')+'.elapsed().as_secs_f64()*1e3;'
  once(z,needle,'''let delivered31=scale31.as_ref().map(|sc|sc.encode(cmd,&t.color));
                '''+needle)
  flag='capture' if name=='nora.rs' else 'photos'
  frame='frame' if name=='nora.rs' else 'ms'
  orig='SampledFrame::take(&d,cmd,&t,&dst,id as u32,'+frame+' as u32)'
  once(z,'let read='+flag+'.then(||'+orig+');','let read='+flag+'.then(|| if let Some(src31)=delivered31 { '+orig.replace('::take(&d,cmd,&t,','::take_raw(&d,cmd,src31,')+' } else { '+orig+' });')
  s=z.read_text();lines=s.splitlines(True)
  for i,line in enumerate(lines):
   if 'save211(&dst.' in line:lines[i]=line.replace(',w,h,',',ow,oh,')
   if 'let detail=diff211(' in line:lines[i]=line.replace(',w as usize)',',ow as usize)')
  z.write_text(''.join(lines))
if __name__=='__main__':apply(sys.argv[1])
