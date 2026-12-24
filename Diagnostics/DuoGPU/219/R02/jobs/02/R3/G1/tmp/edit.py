from pathlib import Path
def swap(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
p=Path('gp219.rs')
s=p.read_text()
s=swap(s,' || !lab218::lib_sha(lib as u8).is_empty()', '')
s=swap(s,'    SELECTED.set(row.0).is_ok()', '''    // Repeated setup in a single process must not switch arm or plane.
    *SELECTED.get_or_init(|| row.0) == row.0''')
s=swap(s,'    let Some((pos, _)) = values.next() else {\n        return true;', '''    let Some((pos, _)) = values.next() else {
        return SELECTED.get().is_none();''')
s=swap(s,'static NEXT: AtomicU64 = AtomicU64::new(1);\n    NEXT.fetch_add(1, Ordering::Relaxed)', '''static NEXT: AtomicU64 = AtomicU64::new(1);
    NEXT.fetch_update(Ordering::Relaxed, Ordering::Relaxed, |n| n.checked_add(1)).unwrap_or(0)''')
s=swap(s,'    mirror: Cell<Option<Value>>,','''    mirror: Cell<Option<Value>>,
    bound: std::cell::RefCell<Vec<Value>>,
    writers: std::cell::RefCell<Vec<(u64,usize)>>,
    mirrors: Cell<u8>,''')
s=swap(s,'            mirror: Cell::new(None),','''            mirror: Cell::new(None),
            bound: Default::default(),
            writers: Default::default(),
            mirrors: Cell::new(0),''')
s=swap(s,'        self.requested.set(capture);','''        self.requested.set(capture);
        self.bound.borrow_mut().clear();
        self.writers.borrow_mut().clear();
        self.mirrors.set(0);''')
s=swap(s,'    pub(super) fn observe_pass(','''    pub(super) fn produced(&self, cmd: &CommandBufferRef, slot: u64, tex: &Texture) {
        if !self.requested.get() { return; }
        let mut writers = self.writers.borrow_mut();
        if self.command.get() != cmd as *const CommandBufferRef as usize
            || writers.iter().any(|&(s,_)| s==slot) {
            self.command.set(0);
            return;
        }
        writers.push((slot, object(tex)));
    }

    pub(super) fn mirror_reader(&self, tex: &Texture) {
        if !self.requested.get() { return; }
        if self.writers.borrow().iter().any(|&(s,id)| s==8 && id!=object(tex)) {
            self.command.set(0);
        }
        self.mirrors.set(self.mirrors.get().saturating_add(1));
    }

    // Called by Scene::bind with the *same* references used in the Metal setters.
    pub(super) fn bind(
        &self, u: &super::frame::Uniforms, sampled: Option<Value>,
        dynamic: &[(u64,&Texture)], ray: Option<Value>,
    ) {
        let writers=self.writers.borrow();
        let mut attachments=Vec::new();
        for &(slot,tex) in dynamic {
            let writer=writers.iter().find(|&&(s,_)| s==slot);
            if writer.is_some_and(|&(_,id)| id!=object(tex)) { self.command.set(0); }
            attachments.push(json!([slot,tex.width(),tex.height(),tex.pixel_format() as u64,writer.is_some()]));
        }
        let words: &[u32]=bytemuck::cast_slice(std::slice::from_ref(u));
        self.bound.borrow_mut().push(json!({
            "globals":words,"static":sampled,"attachments":attachments,"ray":ray
        }));
    }

    pub(super) fn observe_pass(''')
s=swap(s,'        stamp["shadow"] = json!(shadow);','''        let mut bound=self.bound.take();
        let (Some(main),Some(probe))=(bound.pop(),bound.pop()) else { return; };
        let mut scratch=*u;
        scratch.direction[3]=219.;
        let bits: &[u32]=bytemuck::cast_slice(std::slice::from_ref(&scratch));
        if main["globals"]!=stamp["globals"] || probe["globals"]!=json!(bits)
            || self.mirrors.get()!=2 || bound.len()!=usize::from(mirror.is_some())
            || self.writers.borrow().iter().any(|&(slot,_)| slot==8)!=mirror.is_some()
            || main["static"].is_null() || main["ray"].is_null()
            || main["ray"]["generation"]!=stamp["trace"]["generation"]
            || main["ray"]["generation"].as_u64().unwrap_or(0)==0 {return;}
        if let Some(tap)=&mirror {
            if bound[0]["globals"]!=tap["globals"] {return;}
        }
        for event in bound.iter().chain(std::iter::once(&probe)) {
            for key in ["attachments","static","ray"] {
                if event[key]!=main[key] {return;}
            }
        }
        stamp["sources"]["bindings"]=json!({
            "mirror":bound.pop(),"probe":probe,"main":main,"mirror_readers":self.mirrors.get()
        });
        stamp["shadow"] = json!(shadow);''')
s+=r'''

// Object addresses are compared only while their owners retain the resources.
// Never persist pointers or use them as cross-launch IDs.
pub(super) fn object<T: foreign_types::ForeignType>(value: &T) -> usize {
    value.as_ptr() as usize
}

pub(super) struct Catalog {
    pub(super) textures: Vec<(usize, Value)>,
    pub(super) samplers: [usize; 2],
    pub(super) grid: (usize,u32),
}
impl Catalog {
    pub(super) fn lookup(&self, textures: &[(u64,&Texture)],
            samplers: &[(u64,&SamplerState)], blocks: &Buffer) -> Option<Value> {
        if self.textures.len()!=textures.len() || self.grid.0!=object(blocks)
            || samplers.len()!=self.samplers.len() {return None;}
        let mut images=Vec::new();
        for &(slot,tex) in textures {
            let (_,data)=self.textures.iter().find(|(id,_)| *id==object(tex))?;
            images.push(json!([slot,data]));
        }
        let mut filters=Vec::new();
        for (index,&(slot,sampler)) in samplers.iter().enumerate() {
            if object(sampler)!=self.samplers[index] {return None;}
            filters.push(json!([slot,index==0]));
        }
        Some(json!({"images":images,"samplers":filters,"grid":[blocks.length(),self.grid.1]}))
    }
}
'''
p.write_text(s)
