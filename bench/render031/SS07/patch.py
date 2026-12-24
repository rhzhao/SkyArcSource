"""SS07 complete light-space cell certificates. Patches disposable 217 copies only."""
from pathlib import Path
import os,sys,re,shutil,hashlib
D=Path('/Volumes/SkyArcStorage/Diagnostics/Metal217')
HERE=Path(__file__).resolve().parent
def one(s,x,y):
 if s.count(x)!=1: raise RuntimeError((s.count(x),x))
 return s.replace(x,y)
def host(root):
 r=Path(root).resolve()
 assert r.parent==D and r.name.startswith(('level','dynlight','allss','sshost','finaltest','srad','test07')) and (r/'graphics').is_dir()
 a=r/'graphics/src/apple';b=r/'bench/render025'
 f=a/'trace.rs'
 assert not (a/'solar31.rs').exists()
 s=one(f.read_text(),'pub(super) struct Trace {','''#[path="solar31.rs"]
mod solar31;
pub(super) struct Trace {
    solar31: solar31::Solar,''')
 s=one(s,'        let rays = Rays::build_buffer(d, q, gate, points, total)?;', '''        // SAFETY. The freshly concatenated immutable shared triangle allocation has
        // no GPU users yet. Neither the vertex buffer nor its primitive order changes.
        assert_eq!(points.length(), (12 * total * 3) as u64);
        let solar31 = {
            let src=unsafe{std::slice::from_raw_parts(points.contents().cast::<[f32;3]>(),total*3)};
            solar31::Solar::new(d,src)?
        };
        let rays = Rays::build_buffer(d, q, gate, points, total)?;''')
 s=one(s,'        Ok(Trace {','        Ok(Trace {\n            solar31,')
 s=one(s,'        self.rays.bind(enc, 2);','''        self.rays.bind(enc, 2);
        enc.set_fragment_buffer(8, Some(&self.solar31.data), 0);
        enc.set_fragment_buffer(9, Some(&self.solar31.audit), 0);''')
 s=one(s,'impl Trace {','''impl Trace {
    pub(super) fn audit_clear(&self){self.solar31.clear();}
    pub(super) fn audit_drain(&self)->[u64;8]{self.solar31.drain()}''')
 y=a/'scene.rs'
 ys=one(y.read_text(),'    pub fn supports_rt(&self) -> bool {','''    pub(super) fn ss_start(&self){
        if let Some((_,tr))=self.rt.as_ref(){tr.audit_clear();}
    }
    pub(super) fn ss_finish(&self)->[u64;8]{
        self.rt.as_ref().map_or([0u64;8],|(_,tr)|tr.audit_drain())
    }
    pub fn supports_rt(&self) -> bool {''')
 files={f:s,y:ys,a/'solar31.rs':(HERE/'grid.rs').read_text()}
 for t,where,before,fields in [
      ('nora.rs','        let mut images=Vec::new();','let start=Instant::now();','{frame},{id},N,0,0,0'),
      ('replay.rs','        let mut serial=0;','let begin=Instant::now();','{ms},{id},{arm},{rep},{slot},{idx}')]:
  z=b/t
  zs=one(z.read_text(),where,where+'''
        let mut ssfile=env::var_os("SS07_AUDIT").map(|_| {
            let mut f=std::io::BufWriter::new(fs::File::create(dst.join("ss07.csv")).unwrap());
            writeln!(f,"frame_or_ms,id,arm,rep,slot,idx,queries,certain_lit,certain_dark,bad_lit,bad_dark,any_dark,uncovered,fade").unwrap();
            f
        });''')
  if t=='replay.rs' and 'use std::fs;' not in zs: zs=zs.replace('BufWriter::new(fs::File::create(dst.join("ss07', 'BufWriter::new(std::fs::File::create(dst.join("ss07')
  zs=one(zs,before+('\n                let cmd=q.new_command_buffer();' if t=='nora.rs' else '\n                                    let cmd=q.new_command_buffer();'),'''if ssfile.is_some(){scene.ss_start();}
                '''+before+'''
                let cmd=q.new_command_buffer();''')
  zs=one(zs,'assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);','''assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
                if let Some(f)=ssfile.as_mut(){
                    let a=scene.ss_finish();
                    writeln!(f,"'''+fields+''',{},{},{},{},{},{},{},{}",a[0],a[1],a[2],a[3],a[4],a[5],a[6],a[7]).unwrap();
                    if a[3]+a[4]!=0 {f.flush().unwrap();panic!("SS07 invalid certificate, reject and retain hardware: {a:?}");}
                }''')
  files[z]=zs
 for p,v in files.items():p.write_text(v)
def function(s,name):
 r=re.findall(r'^.*? '+name+r'\(\n[^\0]*?\n\}',s,re.M)
 assert len(r)==1,(name,len(r));return r[0]
head='''
// Solar31. Two plane coefficients, the sun vector and offsets come from the same
// frame's AS snapshot. The empty table cannot match a positive sun vector.
// -1 outside, 0 ambiguous, 1 certainly empty, 2 certainly covered.
inline int solar31(device const metal::float2* grid, metal::float3 o, metal::float3 ray) {
    const uint k = ray.y>0.5f ? 0u : 4u;
    device const metal::float4 *h=reinterpret_cast<device const metal::float4 *>(grid)+k;
    metal::float4 base=h[0];
    if (base.w < 16.0f || metal::any(as_type<metal::uint3>(ray)!=as_type<metal::uint3>(base.xyz)) ||
        !metal::all(metal::abs(o)<metal::float3(32768.f))) return -1;
    const metal::float4 u=h[1], v=h[2], dim=h[3];
    const metal::float2 cell=(metal::float2(metal::dot(o,u.xyz),metal::dot(o,v.xyz))-metal::float2(u.w,v.w))/dim.zw;
    if (!metal::all((cell>=metal::float2(0.f)) & (cell<dim.xy))) return -1;
    const uint index=uint(base.w) + uint(cell.y)*uint(dim.x)+uint(cell.x);
    const metal::float2 range=grid[index];
    const float z=metal::dot(o,ray);
    // Geometry interval enlarged on CPU, distances guarded independently.
    if (range.x < z+0.49f) return 1;
    if (range.y > z+0.67f && range.x < z+965.85f) return 2;
    return 0;
}
'''
def shader(src,mode):
 assert 'solar31' not in src and '[[buffer(8)]]' not in src and '[[buffer(9)]]' not in src
 audit=mode=='audit'
 decl='device const metal::float2* ssData'+(', device metal::atomic_uint* ssCount' if audit else '')
 args='ssData, '+('ssCount, ' if audit else '')
 fragment=', device const metal::float2* ssData [[buffer(8)]]\n'+(', device metal::atomic_uint* ssCount [[buffer(9)]]\n' if audit else '')
 s=src
 for name in ['town_sun','landscape','tree_fs','air_fs','skin_fs','mirror_land_fs','land_fs','sea_fs','traffic_fs','facade_fs','facade_clip_fs','terrain_fs']:
  old=function(s,name)
  if name in ('town_sun','landscape'):
   n=one(old,' '+name+'(\n',' '+name+'(\n    '+decl+',\n')
  else:
   n=one(old,', constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]',fragment+', constant _mslBufferSizes& _buffer_sizes [[buffer(20)]]')
  if name=='town_sun':
   n=head+n
   orig='    CityHit _e60 = city_query(p_24 + metal::float3(0.0, 0.12, 0.0), _e57.xyz, 1150.0, true, g, nativeScene, surfaceColors, _buffer_sizes);'
   test='    metal::float3 p31 = p_24 + metal::float3(0.0, 0.12, 0.0);\n    int cert31 = g.optics.x>0.5f ? solar31(ssData,p31,_e57.xyz) : -1;\n'
   if audit:
    sub=test+orig+'''
    uint j31=((as_type<uint>(p31.x)*0x9e3779b1u ^ as_type<uint>(p31.z)) >> 22u)*8u;
    device metal::atomic_uint* c31=ssCount+j31;
    metal::atomic_fetch_add_explicit(c31,1u,metal::memory_order_relaxed);
    if (cert31==1) metal::atomic_fetch_add_explicit(c31+1,1u,metal::memory_order_relaxed);
    if (cert31==2) metal::atomic_fetch_add_explicit(c31+2,1u,metal::memory_order_relaxed);
    if (cert31==1 && _e60.d!=1150.0f) metal::atomic_fetch_add_explicit(c31+3,1u,metal::memory_order_relaxed);
    if (cert31==2 && !(_e60.d<=0.84f*1150.0f)) metal::atomic_fetch_add_explicit(c31+4,1u,metal::memory_order_relaxed);
    if (_e60.d<=0.84f*1150.0f) metal::atomic_fetch_add_explicit(c31+5,1u,metal::memory_order_relaxed);
    if (cert31<0) metal::atomic_fetch_add_explicit(c31+6,1u,metal::memory_order_relaxed);
    if (_e60.d>0.84f*1150.0f && _e60.d<1150.f) metal::atomic_fetch_add_explicit(c31+7,1u,metal::memory_order_relaxed);'''
   else:
    assert mode in ('use','lit','dark')
    sub=test
    if mode!='dark':sub+='    if (cert31==1) return 1.0f;\n'
    if mode!='lit':sub+='    if (cert31==2) return 1.0 - ((0.94 * (1.0 - metal::smoothstep(0.84 * 1150.0, 1150.0, 1.0f))) * (1.0 - metal::smoothstep(2250.0, 3250.0, dist_5)));\n'
    sub+=orig
   n=one(n,orig,sub)
  elif '= town_sun(' in n: n=one(n,'= town_sun(','= town_sun('+args)
  else:n=one(n,'= landscape(','= landscape('+args)
  s=one(s,old,n)
 assert s.count('ssData [[buffer(8)]]')==10 and s.count('[[buffer(9)]]')==10*int(audit)
 assert s.count('tracer.intersect(')==src.count('tracer.intersect(')
 return s
def generate(mode,source='AA',prefix='Ss'):
 out=D/'proof'/(prefix+mode)
 assert not out.exists()
 paths=sorted((D/'proof'/source).glob('*.metal'))
 assert len(paths)==7 and source in ('AA','M03stable')
 data={p.name:shader(p.read_text(),mode) if 'float town_sun(' in p.read_text() and 'tracer.intersect(' in p.read_text() else p.read_text() for p in paths}
 assert sum('solar31' in s for s in data.values())==5
 out.mkdir()
 for k,v in data.items():(out/k).write_text(v)
if __name__=='__main__':
 if sys.argv[1]=='shaders':
  for mode in ('audit','use','lit','dark'):generate(mode)
 else:host(sys.argv[1])
