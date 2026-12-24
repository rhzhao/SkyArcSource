from pathlib import Path
def src(name): return Path('graphics/src/apple/'+name+'.rs')
def at(s,a,b,r):return s[:s.index(a)]+r+s[s.index(b,s.index(a)+1):]
p=src('ray');s=p.read_text().replace('build_inner(d, q, gate, vertices, triangles)','build_inner(d, q, gate, vertices, triangles,None)')
s=s.replace('    pub(super) fn bind(','''    /// Reuse the survey's unmodified position stream and keep only the
    /// opaque terrain indices. The filter operates on whole source faces.
    pub(super) fn survey(d:&DeviceRef,q:&CommandQueueRef,gate:&super::render::Gate,
        vertices:&metal::BufferRef,indices:&[u32])->Result<Self,String> {
        let stride=super::geometry::SURVEY_STRIDE;
        if indices.is_empty() || indices.len()%3!=0 || indices.len()/3>u32::MAX as usize ||
            indices.iter().any(|&i| u64::from(i)>=vertices.length()/stride) {
            return Err("ray: invalid survey indices".into());
        }
        let triangles=indices.len()/3;
        let index=super::render::buffer(d,bytemuck::cast_slice(indices)).ok_or("ray: survey index allocation")?;
        objc::rc::autoreleasepool(||build_inner(d,q,gate,vertices.to_owned(),triangles,Some(index)))
    }
    pub(super) fn bind(''')
s=s.replace('    triangles: usize,\n) -> Result<Rays, String> {\n    let stride', '''    triangles:usize,
    indices:Option<Buffer>,
) -> Result<Rays,String> {
    // Drain descriptor and command-buffer references before allocating the
    // compacted structure. A Rust drop alone does not drain autoreleases.
    let (full,capacity,size)=objc::rc::autoreleasepool(|| -> Result<_,String>{
    let stride''')
s=s.replace('    geometry.set_vertex_stride(stride);','''    if let Some(index)=indices.as_ref(){
        geometry.set_index_buffer(Some(index));
        geometry.set_index_type(metal::MTLIndexType::UInt32);
        geometry.set_vertex_stride(super::geometry::SURVEY_STRIDE);
    }else{geometry.set_vertex_stride(stride);}''').replace('    drop(scratch);','    drop(scratch);\n    drop(indices);')
s=s.replace('    if size == 0 || size >= sizes.acceleration_structure_size {','''    Ok((full,sizes.acceleration_structure_size,size))
    })?;
    if size == 0 || size >= capacity {''').replace('    // Pass 2: compact into a tight allocation; `full`/`scratch` drop after.', '    // Pass 2: only the full and compacted structures must coexist.')
p.write_text(s)
p=src('geometry');s=p.read_text().replace('const _: () = assert!(std::mem::size_of::<SurveyVertex>() == 28 && STRIDE == 44);','''pub(super) const SURVEY_STRIDE:u64=std::mem::size_of::<SurveyVertex>() as u64;
const _:()=assert!(SURVEY_STRIDE==28 && std::mem::offset_of!(SurveyVertex,xyz)==0 && STRIDE==44);''')
p.write_text(s)
p=src('trace')
s=p.read_text().replace('    terrain: Vec<[f32; 3]>,','    terrain: Vec<[f32; 3]>,\n    indices:Vec<u32>,').replace('            terrain: Vec::new(),','            terrain: Vec::new(),\n            indices:Vec::new(),')
s=s.replace('            self.terrain.reserve(m.indices.len());','            self.indices.reserve(m.indices.len());').replace('            } else {\n                self.terrain.extend(p.map','            } else if self.cap>=7_500_000 {\n                self.indices.extend_from_slice(tri);\n            } else {\n                self.terrain.extend(p.map')
s=s.replace('if !self.terrain.is_empty() {\n            self.terrain.len() / 3','if !self.terrain.is_empty() || !self.indices.is_empty() {\n            (self.terrain.len()+self.indices.len()) / 3')
s=s.replace('        proxy: &Mesh,\n        drone: &Mesh,','        survey:&metal::BufferRef,\n        proxy: &Mesh,\n        drone: &Mesh,').replace('        let count = self.terrain.len() / 3;', '        let count = (self.terrain.len()+self.indices.len())/3;')
s=at(s,'        // Release the CPU staging','        if total == 0','''        let levels=self.classes.each_ref().map(Store::len);
''')
s=at(s,'        let points = shared(d, (total * 36)','        let aircraft = [','''        // Build the largest AS before any other structures are resident.
        // Each input class is consumed in the original primitive order.
        let points=concatenate(d,total*3,self.classes.each_mut().map(|v|std::mem::take(&mut v.points)))?;
        let rays=Rays::build_buffer(d,q,gate,points,total)?;
        let surfaces=concatenate(d,total,self.classes.map(|v|v.surfaces))?;
        let terrain=if self.cap>=7_500_000 {
            Rays::survey(d,q,gate,survey,&self.indices)?
        }else {
            let positions=super::render::buffer(d,bytemuck::cast_slice(&self.terrain)).ok_or("relief buffer allocation")?;
            drop(self.terrain);
            Rays::build_buffer(d,q,gate,positions,count)?
        };
        eprintln!("A1 RT detail levels {:?} · relief {} · target {}", levels,terrain.triangles(),self.cap);
''')
s=s.replace('/// Triangle budget from','''fn concatenate<T:bytemuck::Pod>(d:&DeviceRef,count:usize,chunks:[Vec<T>;CLASSES])->Result<Buffer,String>{
    let bytes=count.checked_mul(std::mem::size_of::<T>()).ok_or("ray: allocation overflow")?;
    let out=shared(d,bytes as u64)?;
    let mut offset=0;
    for chunk in chunks {
        let src:&[u8]=bytemuck::cast_slice(&chunk);
        assert!(src.len()<=bytes-offset);
        // SAFETY: the new Shared allocation has no GPU users. The checked
        // range belongs to this chunk only, and the sources are distinct.
        unsafe {std::ptr::copy_nonoverlapping(src.as_ptr(),out.contents().cast::<u8>().add(offset),src.len());}
        offset+=src.len();
    }
    assert_eq!(offset,bytes);
    Ok(out)
}

/// Triangle budget from''')
p.write_text(s)
p=src("scene");s=p.read_text()
a=s.index('        let outfit = world::outfit();');b=s.index('        let cars =',a)
outfit=s[a:b]
s=s[:a]+s[b:]
a=s.index('        let rt = (|| ->'); b=s.index('        let sampler =',a)
s=s[:a]+'''        let rt = trace.map(|trace|Programs::new(d,true).map(|pipes|(pipes,trace)))
            .transpose().map_err(|reason|eprintln!("SkyArc A1 RT OFF • {reason}")).ok().flatten();
'''+s[b:]
s=s.replace('        // Each channel',outfit+'''        let trace=(||->Result<_,String>{
            ray::support(d)?;
            let trace=builder.ok_or("RT unavailable")?.finish(d,q,&gate,&land.v,&airframe,&drone)?;
            eprintln!("SkyArc A1 Metal hardware RT • {} triangles",trace.triangles());
            Ok(trace)
        })().map_err(|reason|eprintln!("SkyArc A1 RT OFF • {reason}")).ok();
        // Each channel''')
p.write_text(s)
