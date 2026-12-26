//! Arc07 Dev. Only the immutable, locally pinned cluster plan is packaged.
//! Original vertices, draw order, lighting and dynamic ranges are taken from
//! the current Mesh. All input records precede all use by the renderer.
use super::{Cluster,Data,Mesh};
use crate::world::survey::{FacadeVertex,SurveyVertex};
use bytemuck::{Pod,Zeroable};
use std::{env,fs::File,io::Read,path::{Path,PathBuf}};
type Checked<T>=Result<T,String>;
pub(super) type Digest=[u8;32];
pub(super) const MAGIC:&[u8;8]=b"ARC07C04";
pub(super) const LZ4:i32=0x100;
pub(super) const LZFSE:i32=0x801;
const CEILING:usize=256<<20;
const NPAGES:usize=23;
const MANIFEST_LEN:usize=8+24*size_of::<Row>();
include!("revision.rs");

#[repr(C)]
#[derive(Clone, Copy, Debug, Pod, Zeroable)]
pub(super) struct Row {
    pub id:u32, pub src_n:u32,pub src_i:u32,pub tiles:u32,pub scenery:u32,
    pub stride:u32,pub nv:u32,pub tail:u32,pub ni:u32,pub nc:u32,
    pub holes:u32,pub attrs:u32,pub bytes:u32,pub codec:i32,
    pub source:Digest,pub payload:Digest,pub vertices:Digest,pub indices:Digest,
    pub clusters:Digest,pub shared:Digest,pub original:Digest,
}

#[cfg(target_os="macos")]
extern "C" {
    fn CC_SHA256(data:*const u8,n:u32,out:*mut u8)->*mut u8;
}
#[cfg(target_os="macos")]
#[link(name="compression")]
extern "C" {
    fn compression_decode_buffer(dst:*mut u8,n:usize,src:*const u8,len:usize,
        scratch:*mut std::ffi::c_void,algorithm:i32)->usize;
}
#[cfg(target_os="macos")]
pub(super) fn digest(s:&[u8])->Checked<Digest>{
    let mut out=[0u8;32];
    let n=u32::try_from(s.len()).map_err(|_|"source exceeds SHA-256 buffer")?;
    // One-shot CommonCrypto reads n bytes and writes exactly 32.
    let p=unsafe{CC_SHA256(s.as_ptr(),n,out.as_mut_ptr())};
    if p.is_null(){return Err("SHA-256 unavailable".into())}
    Ok(out)
}
#[cfg(not(target_os="macos"))]
pub(super) fn digest(_: &[u8])->Checked<Digest>{Err("Arc07 clusters require macOS".into())}

// No Rust object layout, private pointer, allocator capacity, or frame state.
// F32 data use original IEEE-754 words. Ground::new consumes XYZ and topology
// only, not the season's baked normals and paint. Cities use all 44 bytes.
pub(super) fn source(id:usize,m:&Mesh)->Checked<Digest>{
    if !cfg!(target_endian="little") || !(id<NPAGES || id==99) || size_of::<crate::world::Vertex>()!=44 {
        return Err("unsupported source layout".into())
    }
    let n=|v:usize|u32::try_from(v).map_err(|_|"mesh count overflow");
    let mut words=vec![id as u32,n(m.vertices.len())?,n(m.indices.len())?,
        n(m.tiles.len())?,n(m.scenery.len())?,m.cut,m.glass_start,m.casters.start,m.casters.end,
        m.atlas.map_or(u32::MAX,u32::from),n(m.vessels.len())?,n(m.street_trees.len())?,n(m.lights.len())?];
    for t in m.tiles.iter().chain(&m.scenery) {
        words.extend(t.center.to_array().map(f32::to_bits));
        words.extend([t.radius.to_bits(),t.reach.to_bits(),n(t.id)?,t.far.start,t.far.end]);
    }
    for v in &m.vessels {words.extend([v.indices.start,v.indices.end]);}
    let mut bytes=b"SkyArc/Arc07/Dev/Kovik/source-v4\0".to_vec();
    bytes.extend_from_slice(bytemuck::cast_slice(&words));
    // kovik::tree stores Bake::mask(day,dusk) in paint.w for instanced
    // part-2 trees. These are never part of the DAG. Keep the live instance
    // untouched, and canonicalize only this lighting channel to Bake::Night.
    let mut trees=m.street_trees.clone();
    for tree in &mut trees{
        if tree.part==2.{
            if !tree.paint[3].is_finite(){return Err("invalid tree lighting".into())}
            tree.paint[3]=0.;
        }
    }
    for block in [bytemuck::cast_slice(&m.indices),bytemuck::cast_slice(&trees),bytemuck::cast_slice(&m.lights)]{
        bytes.extend_from_slice(&digest(block)?);
    }
    if id==99 {
        let mut xyz=Vec::<[f32;3]>::with_capacity(8192);
        for c in m.vertices.chunks(8192) {
            xyz.clear();
            xyz.extend(c.iter().map(|v|v.p));
            bytes.extend_from_slice(&digest(bytemuck::cast_slice(&xyz))?);
        }
    }else{
        bytes.extend_from_slice(&digest(bytemuck::cast_slice(&m.vertices))?);
    }
    digest(&bytes)
}

fn path(root:&Path,id:usize)->PathBuf{root.join(format!("c{id:02}.arc"))}
fn root()->Checked<PathBuf>{
    let exe=env::current_exe().map_err(|e|e.to_string())?;
    if let Some(macos)=exe.parent().filter(|p|p.ends_with("Contents/MacOS")){
        return Ok(macos.parent().ok_or("missing Contents directory")?.join("Resources/Arc07Clusters"))
    }
    // A bundle never consults the build machine. Cargo run, a workspace
    // checkout or a local target/release executable can find the crate data.
    // A standalone executable owns its namespace. A present but unusable
    // namespace must fail closed, even if another checkout has valid files.
    let mut name=exe.as_os_str().to_os_string();
    name.push(".resources");
    let standalone=PathBuf::from(name);
    match std::fs::symlink_metadata(&standalone) {
        Ok(_) => return Ok(standalone.join("Arc07Clusters")),
        Err(e) if e.kind()==std::io::ErrorKind::NotFound => {}
        Err(e) => return Err(e.to_string()),
    }
    let cwd=env::current_dir().map_err(|e|e.to_string())?;
    for parent in std::iter::once(cwd.as_path()).chain(exe.ancestors().skip(1)){
        for dir in [parent.to_path_buf(),parent.join("graphics")]{
            if dir.join("Cargo.toml").is_file() && dir.join("src/gpu/b261.rs").is_file(){
                return Ok(dir.join("Arc07Clusters"))
            }
        }
    }
    Err("missing Arc07Clusters in app resources, the executable .resources directory or graphics crate".into())
}
fn read(file:&Path,bytes:usize,expected:&Digest)->Checked<Vec<u8>>{
    if bytes==0 || bytes>CEILING{return Err("invalid cluster partition length".into())}
    let mut f=File::open(file).map_err(|e|format!("{} {e}",file.display()))?;
    let m=f.metadata().map_err(|e|e.to_string())?;
    if !m.is_file() || m.len()!=bytes as u64{return Err(format!("invalid size {}",file.display()))}
    let mut data=vec![0u8;bytes];
    f.read_exact(&mut data).map_err(|e|e.to_string())?;
    if f.read(&mut [0]).map_err(|e|e.to_string())?!=0 || &digest(&data)?!=expected{
        return Err(format!("stale or corrupted {}",file.display()))
    }
    Ok(data)
}
pub(super) struct Archive{
    facade:Option<super::facade_guard::Profile>,
    dir:PathBuf, rows:[Row;24],mend:Option<bool>,
}
impl Archive{
 pub(super) fn with_facade(mut self,tau:f32)->Checked<Self>{
    self.facade=super::facade_guard::Profile::read(tau,self.mend)?;
    if let Some(profile)=&self.facade {profile.verify_all(&self.rows)?;}
    Ok(self)
 }
 pub(super) fn open()->Checked<Self>{
    let mend=super::daily::MEND;
    Self::at(root()?,&MANIFEST,mend)
 }
 pub(super) fn at(dir:PathBuf,pin:&Digest,mend:Option<bool>)->Checked<Self>{
    let bytes=read(&dir.join("manifest.bin"),MANIFEST_LEN,pin)?;
    if !cfg!(target_endian="little") || &bytes[..8]!=MAGIC{return Err("cluster manifest version".into())}
    let rows=bytemuck::pod_read_unaligned::<[Row;24]>(&bytes[8..]);
    for (i,r) in rows.iter().enumerate(){
        if r.id as usize!=if i==NPAGES{99}else{i} || r.src_n==0 || r.src_i==0 {
            return Err("cluster manifest ordering".into())
        }
        if i==NPAGES {continue}
        if !matches!(r.codec,LZ4|LZFSE) || r.bytes==0 || r.bytes as usize>CEILING
            || r.stride!=if i==0{28}else{24} || r.nv==0 || r.ni==0 || r.ni%3!=0 || r.nc==0
            || r.holes>r.nv || r.attrs>r.holes || r.src_n as usize>CEILING/4
            || r.src_i as usize>CEILING/4 || r.ni as usize>CEILING/4 || r.nc as usize>CEILING/size_of::<Cluster>()
            || (r.nv as u64+r.tail as u64)*r.stride as u64>CEILING as u64{
            return Err("invalid cluster limits".into())
        }
        let f=path(&dir,i);
        let m=f.metadata().map_err(|e|format!("{} {e}",f.display()))?;
        if !m.is_file() || m.len()!=r.bytes as u64{return Err(format!("incomplete cluster page {i}"))}
    }
    Ok(Self{dir,rows,mend,facade:None})
 }
 pub(super) fn verify(&self,id:usize,m:&Mesh)->Checked<()>{
    let r=self.rows.get(if id==99{NPAGES}else{id}).filter(|v|v.id as usize==id).ok_or("invalid page")?;
    if m.vertices.len()!=r.src_n as usize || m.indices.len()!=r.src_i as usize ||
       m.tiles.len()!=r.tiles as usize || m.scenery.len()!=r.scenery as usize || source(id,m)?!=r.source{
        return Err(format!("live Arc07 geometry differs on page {id:02}"))
    }
    Ok(())
 }
 pub(super) fn verify_only(&self,id:usize,m:&Mesh)->Checked<()>{
    if id>=NPAGES{return Err("invalid skipped page".into())}
    self.verify(id,m)?;
    let r=&self.rows[id];
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("dag.verify_only.begin");

    read(&path(&self.dir,id),r.bytes as usize,&r.payload)?;
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("dag.verify_only.end");

    Ok(())
 }
 pub(super) fn load(&self,id:usize,m:&Mesh,share:bool,max:u64)->Checked<(Data,Option<Vec<u32>>)>{
    if id>=NPAGES{return Err("invalid cluster page".into())}
    self.verify(id,m)?;
    let r=&self.rows[id];
    
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::mark("dag.read");
let bytes=read(&path(&self.dir,id),r.bytes as usize,&r.payload)?;
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("dag.payload",crate::gpu::mem261::v(&bytes),(0,0),(0,0));

    let (mut d,original)=decode(r,m,&bytes,share,max)?;
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("dag.decoded",crate::gpu::mem261::v(&d.vertices),crate::gpu::mem261::v(&d.indices),crate::gpu::mem261::v(&d.clusters));

    strict_spheres(&d.clusters)?;
    if id!=0 {
        if let Some(light)=self.mend{
            amend(id,&mut d.clusters,light)?;
            strict_spheres(&d.clusters)?;
        }
    }
    if let Some(profile)=&self.facade{
        profile.adjust(id,&mut d.clusters)?;
        strict_spheres(&d.clusters)?;
    }
    Ok((d,original))
 }
}

struct Parts<'a>{src:&'a[u8],codec:i32}
impl<'a> Parts<'a>{
 fn take(&mut self,n:usize)->Checked<&'a[u8]>{
    let (a,b)=self.src.split_at_checked(n).ok_or("truncated partition")?;
    self.src=b;
    Ok(a)
 }
 #[cfg(target_os="macos")]
 fn part(&mut self,max:usize)->Checked<Vec<u8>>{
    let [raw,n]=bytemuck::pod_read_unaligned::<[u32;2]>(self.take(8)?).map(|x|x as usize);
    if raw>max || raw>CEILING{return Err("partition section exceeds limits".into())}
    let bytes=self.take(n)?;
    if raw==n{return Ok(bytes.to_vec())}
    if n==0||n>raw{return Err("partition codec length".into())}
    let mut dst=vec![0u8;raw+1];
    // An extra output byte makes truncated oversized streams distinguishable.
    let count=unsafe{compression_decode_buffer(dst.as_mut_ptr(),dst.len(),bytes.as_ptr(),n,
        std::ptr::null_mut(),self.codec)};
    if count!=raw{return Err("bad cluster compression stream".into())}
    dst.truncate(raw);
    Ok(dst)
 }
 #[cfg(not(target_os="macos"))]
 fn part(&mut self,_:usize)->Checked<Vec<u8>>{Err("cluster codec requires macOS".into())}
}

#[inline(always)]
fn var(src:&mut &[u8])->Checked<u32>{
    let Some((&b,tail))=src.split_first() else{return Err("short reference".into())};
    *src=tail;
    if b<128{return Ok(b as u32)}
    let mut x=(b&127) as u32;
    for shift in [7,14,21,28]{
        let Some((&b,tail))=src.split_first() else{return Err("short reference".into())};
        *src=tail;
        if shift==28 && b>15{return Err("reference overflow".into())}
        x|=((b&127) as u32)<<shift;
        if b<128{return Ok(x)}
    }
    Err("bad reference".into())
}
#[inline(always)]
fn delta(src:&mut &[u8],last:&mut u32)->Checked<u32>{
    let v=var(src)?;
    *last=last.wrapping_add((v>>1)^0u32.wrapping_sub(v&1));
    Ok(*last)
}

fn vertices<P:Pod>(m:&Mesh,r:&Row,parts:&mut Parts<'_>,share:bool,encode:fn(&crate::world::Vertex)->P)->Checked<(Vec<u8>,Option<Vec<u32>>)>{
    let stride=size_of::<P>();
    let total=r.nv+r.tail;
    let count=if share{total}else{r.nv};
    if stride!=r.stride as usize{return Err("unsupported vertex stride".into())}
    let mut dst=vec![0u8;count as usize*stride];
    let encoded=parts.part(m.vertices.len()*5)?;
    let mut src=encoded.as_slice();
    let mut map=Vec::<u32>::with_capacity(if share{m.vertices.len()}else{0});
    let mut id=0;
    for v in &m.vertices{
        let i=delta(&mut src,&mut id)?;
        if i>=total{return Err("source remap outside DAG".into())}
        if share{map.push(i)}
        if i<count{
            let at=i as usize*stride;
            dst[at..at+stride].copy_from_slice(bytemuck::bytes_of(&encode(v)));
        }
    }
    if !src.is_empty(){return Err("source remap trailing bytes".into())}
    drop(encoded);
    let attr=stride-12;
    let attrs=parts.part(r.attrs as usize*attr)?;
    if attrs.len()!=r.attrs as usize*attr{return Err("attribute count".into())}
    let encoded=parts.part(r.holes as usize*15)?;
    let mut src=encoded.as_slice();
    let (mut pos,mut index,mut key)=(0u32,0u32,0u32);
    for _ in 0..r.holes{
        pos=pos.checked_add(var(&mut src)?).ok_or("extra vertex overflow")?;
        let i=delta(&mut src,&mut index)?;
        let k=delta(&mut src,&mut key)?;
        if pos>=r.nv || i>=r.src_n || k>=r.attrs{return Err("invalid extra vertex".into())}
        let at=pos as usize*stride;
        let a=k as usize*attr;
        dst[at..at+12].copy_from_slice(bytemuck::bytes_of(&m.vertices[i as usize].p));
        dst[at+12..at+stride].copy_from_slice(&attrs[a..a+attr]);
        pos+=1;
    }
    if !src.is_empty(){return Err("trailing extra vertices".into())}
    if digest(&dst)?!=if share{r.shared}else{r.vertices}{return Err("packed live vertices changed".into())}
    let original=if share{
        let indices:Vec<u32>=m.indices.iter().map(|&i|map[i as usize]).collect();
        if r.id!=0 {super::super::e2_mirror::verify_shared(m,&map,stride,&dst);}
        if digest(bytemuck::cast_slice(&indices))?!=r.original{return Err("shared order changed".into())}
        Some(indices)
    }else{None};
    
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("dag.vertices",crate::gpu::mem261::v(&dst),crate::gpu::mem261::v(&map),(0,0));

    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::sizes("dag.original",original.as_ref().map_or(0,|v|v.len() as u64*4),0,0);
Ok((dst,original))
}

pub(super) fn decode(r:&Row,m:&Mesh,bytes:&[u8],share:bool,max:u64)->Checked<(Data,Option<Vec<u32>>)>{
    if (r.nv as u64+if share{r.tail as u64}else{0})*r.stride as u64>max || (share && r.src_i as u64*4>max){
        return Err("shared source exceeds device limits".into())
    }
    let mut parts=Parts{src:bytes,codec:r.codec};
    let (vertices,original)=if r.id==0{vertices(m,r,&mut parts,share,SurveyVertex::quantize)?}
    else{vertices(m,r,&mut parts,share,FacadeVertex::encode)?};
    let mut indices=Vec::with_capacity(r.ni as usize);
    let encoded=parts.part(r.ni as usize*5)?;
    let mut src=encoded.as_slice();
    let mut next=0u32;
    for _ in 0..r.ni {
        let back=var(&mut src)?;
        let i=next.checked_sub(back).ok_or("bad DAG back-reference")?;
        if back==0{next+=1}
        indices.push(i);
    }
    
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("dag.indices",crate::gpu::mem261::v(&vertices),crate::gpu::mem261::v(&indices),crate::gpu::mem261::v(&encoded));
if !src.is_empty() || next!=r.nv || digest(bytemuck::cast_slice(&indices))?!=r.indices {
        return Err("invalid DAG index stream".into())
    }
    drop(encoded);
    let n=r.nc as usize;
    let mut clusters=vec![Cluster::zeroed();n];
    let encoded=parts.part(n*size_of::<Cluster>())?;
    if !parts.src.is_empty() || encoded.len()!=n*size_of::<Cluster>() || digest(&encoded)?!=r.clusters{
        return Err("invalid cluster stream".into())
    }
    bytemuck::cast_slice_mut(&mut clusters).copy_from_slice(&encoded);
    
    #[cfg(all(test,feature="dev",target_os="macos",not(any(feature="survey143",feature="apple-native"))))] crate::gpu::mem261::vecs("dag.clusters",crate::gpu::mem261::v(&vertices),crate::gpu::mem261::v(&indices),crate::gpu::mem261::v(&clusters));
Ok((Data{vertices,indices,clusters},original))
}
// Use double precision *before* subtraction. A relative tolerance on the
// parent radius can be larger than the near plane of a cockpit projection.
fn inside(a: [f32; 4], b: [f32; 4]) -> bool {
    let d = f64::from(b[3]) - f64::from(a[3]);
    d >= 0.
        && (0..3)
            .map(|k| (f64::from(a[k]) - f64::from(b[k])).powi(2))
            .sum::<f64>()
            <= d * d
}

/// Check live thresholds again at upload, including any optional post-load
/// edits. Root groups have no parent. B1 uses 1e30 on the GPU for +infinity.
pub(super) fn strict_spheres(clusters: &[Cluster]) -> Checked<()> {
    if clusters.is_empty() {
        return Err("empty hierarchy".into());
    }
    for (i, c) in clusters.iter().enumerate() {
        if [c.bounds, c.own, c.parent]
            .iter()
            .any(|s| s[3] < 0. || s.iter().any(|x| !x.is_finite()))
            || !(0.0..=1.0e8).contains(&c.error)
            || !(c.parent_error > c.error)
            || (c.parent_error != f32::INFINITY
                && c.parent_error != 1.0e30
                && (c.parent_error > 1.0e8 || !inside(c.own, c.parent)))
        {
            return Err(format!("unsafe sphere or threshold at cluster {i}"));
        }
    }
    Ok(())
}

// The offline table carries **only** group thresholds and the assignments
// of groups to clusters. It was built from and is checked against exactly
// the unmodified SKYLOD04 (or base.packed) cluster stream. No geometry, index,
// shading or ordering changes. See B2/r3/make.rs for the derivation.
fn revision(bytes: &[u8]) -> u32 {
    let mut c = flate2::Crc::new();
    c.update(bytes);
    c.sum()
}

const TABLE: &[u8] = include_bytes!("mend.bin");
const TABLE_CRC: u32 = 0xf7e47aed;
fn amend(id: usize, clusters: &mut [Cluster], light: bool) -> Checked<()> {
    let bytes=TABLE;
    static VERIFIED:std::sync::OnceLock<bool>=std::sync::OnceLock::new();
    if id >= 23 || bytes.len() < 104 || &bytes[..8] != b"B2MEND01" || ! *VERIFIED.get_or_init(||revision(TABLE)==TABLE_CRC) {
        return Err("unverified seam table revision".into());
    }
    let word = |i: usize| u32::from_le_bytes(bytes[i * 4..i * 4 + 4].try_into().unwrap());
    let start = word(id + 2) as usize;
    let end = word(id + 3) as usize;
    if start < 26
        || end > bytes.len() / 4
        || end < start + 6
        || word(start) as usize != id
        || word(start + 1) as usize != clusters.len()
        || revision(bytemuck::cast_slice(clusters)) != word(start + 3)
    {
        return Err("stale cluster assignments".into());
    }
    let ng = word(start + 2) as usize;
    if ng == 0 || ng >= 65536 || end != start + 6 + ng * 6 + clusters.len() {
        return Err("seam table extent".into());
    }
    let assign = |g: usize, bounds: &mut [f32; 4], error: &mut f32| -> Checked<()> {
        if !(1..=ng).contains(&g) {
            return Err("seam group id".into());
        }
        let first = start + 6 * g;
        let s = std::array::from_fn(|i| f32::from_bits(word(first + i)));
        let e = f32::from_bits(word(first + 4 + usize::from(light)));
        if !inside(*bounds, s) || !(e >= *error) {
            return Err("seam patch loosens a cut".into());
        }
        *bounds = s;
        *error = e;
        Ok(())
    };
    for (i, c) in clusters.iter_mut().enumerate() {
        let pair = word(start + 6 + ng * 6 + i);
        let up = (pair & 65535) as usize;
        let down = (pair >> 16) as usize;
        if (up == 0) != (c.parent_error == f32::INFINITY) || (down == 0) != (c.error == 0.) {
            return Err("seam group ownership".into());
        }
        if up != 0 {
            assign(up, &mut c.parent, &mut c.parent_error)?;
        }
        if down != 0 {
            assign(down, &mut c.own, &mut c.error)?;
        }
    }
    if revision(bytemuck::cast_slice(clusters)) != word(start + 4 + usize::from(light)) {
        return Err("seam thresholds changed".into());
    }
    Ok(())
}

