"""Use an integer color attachment to count depth winners after all opaque draws.
No memory side effects in the fragment stage. Primary and planar surfaces never share a target.
Used on a copy of dynlightid1 or level3; has no effect on timing binaries."""
import os,sys,subprocess
from pathlib import Path
sys.path.insert(0,os.environ['K'])
from SS07.patch import function,one,D
from prep_host import once
K=Path(os.environ['K'])
def convert(src):
 if 'inline int solar31(' not in src: return src
 assert 'ssCount' not in src and 'cert31'not in src
 s=src
 for name in ['town_sun','landscape','tree_fs','air_fs','skin_fs','mirror_land_fs','land_fs','sea_fs','traffic_fs','facade_fs','facade_clip_fs','terrain_fs','ridge_fs','mirror_ridge_fs','deck_fs','covered_fs']:
  old=function(s,name)
  if name in ('town_sun','landscape'):
   n=one(old,' '+name+'(\n',' '+name+'(thread uint& flag31,\n')
  else:
   n=one(old,'\n) {\n','\n) {\n    uint flag31=0u;\n')
   ret='return '+name+'Output { '
   assert n.count(ret)==n.count('return ') and n.count(ret)>0
   n=n.replace(ret,ret+'flag31, ')
   s=one(s,'struct '+name+'Output {\n','struct '+name+'Output {\n    uint visible31 [[color(1)]];\n')
  if name=='town_sun':
   n=one(n,'    CityHit _e60 = city_query(','''    metal::float3 p31 = p_24 + metal::float3(0.0, 0.12, 0.0);
    const int cert31 = g.optics.x>0.5f ? solar31(ssData,p31,_e57.xyz) : -1;
    CityHit _e60 = city_query(''')
   n=one(n,'    return 1.0 - ((0.94', '''    const bool low31=_e60.d<=0.84f*1150.0f;
    flag31 = 1u | (uint(cert31==1)<<1u) | (uint(cert31==2)<<2u)
      | (uint(cert31==1 && _e60.d!=1150.0f)<<3u) | (uint(cert31==2 && !low31)<<4u)
      | (uint(low31)<<5u) | (uint(cert31<0)<<6u) | (uint(!low31 && _e60.d<1150.f)<<7u);
    return 1.0 - ((0.94''')
  elif '= town_sun(' in n:n=one(n,'= town_sun(','= town_sun(flag31, ')
  elif '= landscape(' in n:n=one(n,'= landscape(','= landscape(flag31, ')
  s=one(s,old,n)
 assert s.count('uint visible31 [[color(1)]];')==14 and s.count('= town_sun(flag31, ')==6
 assert s.count('= landscape(flag31, ')==5 and 'ssCount' not in s
 return s
def gen():
 target=D/'proof'/'Vs2audit'
 lib={p.name:convert(p.read_text())for p in (D/'proof/Ss2gate').glob('*.metal')};assert len(lib)==7 and sum('uint visible31' in s for s in lib.values())==5
 if target.is_dir():assert all((target/k).read_text()==s for k,s in lib.items())
 else:
  target.mkdir()
  for k,s in lib.items():(target/k).write_text(s)
def host(root):
 assert root.parent==D and root.name.startswith(('dynlightv','levelv'))
 a=root/'graphics/src/apple';f=a/'pipeline.rs'
 once(f,'pub(super) struct Programs {','pub(super) struct Programs {\n    pub(super) visible31:bool,')
 once(f,'fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {','''fn make(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool) -> Result<Pipe, String> {
    make31(d,lib,vs,fs,alpha,false)
}
fn make31(d: &DeviceRef, lib: &LibraryRef, vs: &str, fs: &str, alpha: bool, visible31:bool) -> Result<Pipe, String> {''')
 once(f,'    d.new_render_pipeline_state(&p)','''    if visible31 && !fs.is_empty() && !matches!(fs,"cloud_fs"|"shock_fs"|"leaf_fs"|"solar_depth"|"fs"|"compose_fs") {
        let c=p.color_attachments().object_at(1).unwrap();
        c.set_pixel_format(MTLPixelFormat::R32Uint);
        if alpha || fs=="sky_fs" {c.set_write_mask(MTLColorWriteMask::None);}
    }
    d.new_render_pipeline_state(&p)''')
 once(f,'''        let pipe = |vs, fs| make(d, &shader, vs, fs, false);
        let alpha = |vs, fs| make(d, &shader, vs, fs, true);
        Ok(Self {''','''        let visible31=src.contains("uint visible31 [[color(1)]];");
        let pipe = |vs, fs| make31(d, &shader, vs, fs, false,visible31);
        let alpha = |vs, fs| make31(d, &shader, vs, fs, true,visible31);
        Ok(Self {
            visible31,''')
 f=a/'scene.rs'
 once(f,'pub(super) struct Scene {','pub(super) struct Scene {\n    visible31:Option<Visible31>,')
 once(f,'            mist_test: MistTest::Normal,','            visible31:None,\n            mist_test: MistTest::Normal,')
 s=f.read_text();orig=s[s.index("fn begin_pass<'a>"):s.index("fn view_time(")]
 alt=one(orig,"fn begin_pass<'a>(","fn vispass31<'a>(\n    bits:&TextureRef,")
 alt=one(alt,'    if let Some(t) = depth {','''    let mask=pass.color_attachments().object_at(1).unwrap();
    mask.set_texture(Some(bits));
    mask.set_load_action(MTLLoadAction::Clear);mask.set_store_action(MTLStoreAction::Store);
    mask.set_clear_color(MTLClearColor::new(0.,0.,0.,0.));
    if let Some(t) = depth {''')
 once(f,orig,orig+alt)
 once(f,'        let (focus, drift) = v.pose.streaming_focus(v.camera, v.eye);\n        self.stream.advance(d, &self.land.tiles, focus, drift, settle);','''        if std::env::var_os("SS07_WINNERS").is_some() && self.visible31.is_none() {
            self.visible31=Some(Visible31::new(d,t.size));
        }
        let (focus, drift) = v.pose.streaming_focus(v.camera, v.eye);
        self.stream.advance(d, &self.land.tiles, focus, drift, settle);''')
 once(f,'''            let e = pass(
                "Planar reflection",
                Some(&t.mirror),
                Some(&t.mirror_depth),
            );''','''            let e = if pipes.visible31 {
                vispass31(&self.visible31.as_ref().unwrap().tex[1],cmd,"Planar reflection",Some(&t.mirror),Some(&t.mirror_depth),measured)
            }else{pass("Planar reflection",Some(&t.mirror),Some(&t.mirror_depth))};''')
 once(f,'        let e = pass("Survey and flight", Some(&t.image), Some(&t.depth));','''        let e = if pipes.visible31 {
            vispass31(&self.visible31.as_ref().unwrap().tex[0],cmd,"Survey and flight",Some(&t.image),Some(&t.depth),measured)
        }else{pass("Survey and flight",Some(&t.image),Some(&t.depth))};''')
 once(f,'        let e = pass("Edge AA and grade", Some(&t.color), None);','''        if measured && pipes.visible31 {
            self.visible31.as_ref().unwrap().measure(cmd,self.planar_encoded);
        }
        let e = pass("Edge AA and grade", Some(&t.color), None);''')
 once(f,'    pub(super) fn ss_start(&self){','''    pub(super) fn ss_start(&self){
        if let Some(m)=&self.visible31 {m.reset();}''')
 once(f,'    pub(super) fn ss_finish(&self)->[u64;8]{','''    pub(super) fn ss_finish(&self)->[u64;8]{
        if let Some(m)=&self.visible31 {return m.totals();}''')
 for n in ['visible31.metal','visible31.rs']:(a/n).write_bytes((K/'SS07'/n).read_bytes())
 with f.open('a')as o:o.write('\ninclude!("visible31.rs");\n')
if __name__=='__main__':
 gen()
 if len(sys.argv)>1:host(Path(sys.argv[1]).resolve())
