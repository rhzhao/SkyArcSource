from pathlib import Path
import shutil
src=Path('.build/graphics/src')
shutil.copy('buildings.rs',src/'buildings.rs')
def sub(f,a,b):
 p=src/(f+'.rs');s=p.read_text();assert a in s,a;p.write_text(s.replace(a,b,1))
sub('world','mod airfield;', '#[path="buildings.rs"] pub(crate) mod buildings;\nmod airfield;')
sub('world','pub struct Mesh {','pub struct Mesh {\n    pub(crate) rebuilding:bool,pub(crate) owners: Vec<u32>,')
sub('studio','    focus: Vec2,','    edits: world::buildings::Changes,\n    focus: Vec2,')
sub('studio','        (i == a.len()', '''        if a.get(i)==Some(&49006.) {
            let total=count(*a.get(i+1)?,6000)?;
            i+=2;
            for _ in 0..total {
                let r=a.get(i..i+16)?;
                let id=count(r[0],11600)? as u32;
                if !(1..=4044).contains(&id) && !(10000..10000+s.lots.len() as u32).contains(&id){return None;}
                let origin=Vec3::new(r[1],r[2],r[3]);
                let delta=Vec3::new(r[4],r[5],r[6]);
                if !valid(point(&[r[1]+r[4],r[3]+r[6]])) || origin.abs().max_element()>24576. || delta.abs().max_element()>5000. || r[7].abs()>7. || !(0.25..=3.).contains(&r[8]) {return None;}
                let finish=count(r[9],5)? as u8;
                let model=count(r[14],9)? as u32;
                let floors=count(r[15],60)? as u32;
                if floors<1 || r[12]<=0. || r[13]<=0. || (model!=0 && (!r[10..12].iter().all(|d|(6.0..=120.).contains(d)) || (model==7 && floors>6))){return None}
                if s.edits.insert(id,world::buildings::Change{origin,delta,angle:r[7],height:r[8],finish,size:Vec2::new(r[10],r[11]),scale:Vec2::new(r[12],r[13]),model,floors}).is_some(){return None;}
                i+=16;
            }
        }
        (i == a.len()''')
sub('studio','static FLIGHT:', '''pub(crate) fn building_change(id:u32)->Option<world::buildings::Change>{
    FLIGHT.get()?.0.edits.get(&id).copied()
}
static FLIGHT:''')
sub('studio','for &(p, yaw, id) in &self.lots {\n            let model','''for (i,&(p, yaw, id)) in self.lots.iter().enumerate() {
            let owner=10000+i as u32;
            if building_change(owner).is_some_and(|c|c.hidden()){continue}
            let first=m.vertices.len();let shells=m.shells_len();
            let model''')
sub('studio','m.build_kit(pos(p, floor + 0.09), yaw, id, [model.w, model.d], None);','''m.build_kit(pos(p, floor + 0.09), yaw, id, [model.w, model.d], None);
            m.mark(first,owner);
            m.adjust_shells(shells,owner);
            if id<40 {m.adjust_entry(owner);}''')
sub('world','    pub fn sector(','''    pub(crate) fn shells_len(&self)->usize{self.shells.len()}
    pub(crate) fn adjust_entry(&mut self,id:u32){
        if let Some(c)=buildings::edit(id){if let Some(e)=self.entries.last_mut(){e.adjust(c);}}
    }
    pub fn sector(''')
sub('world/streets/parcels','impl Entry {','''impl Entry {
    pub(in crate::world) fn adjust(&mut self,c:crate::world::buildings::Change){
        self.house.p+=c.delta.xz();
        self.house.x=Vec2::from_angle(c.angle).rotate(self.house.x);
    }''')
sub('world/kit','            self.build_kit(s.xyz, s.yaw, s.model, s.dims, Some(s.paint));','''            let id=super::buildings::lookup("kit",s.xyz.x,s.xyz.z);
            if super::buildings::edit(id).is_some_and(|c|c.hidden()){continue}
            let start=self.vertices.len();let shells=self.shells.len();
            self.build_kit(s.xyz, s.yaw, s.model, s.dims, Some(s.paint));
            self.mark(start,id);self.adjust_shells(shells,id);self.adjust_entry(id);''')
sub('world/expansion','        let first_index = self.indices.len();\n        let (sn, cs) = o.yaw.sin_cos();','''        let owner=if self.rebuilding{0}else{super::buildings::lookup("plot",o.x,o.z)};
        if super::buildings::edit(owner).is_some_and(|c|c.hidden()){return}
        let shells=self.shells.len();
        let first_index = self.indices.len();
        let (sn, cs) = o.yaw.sin_cos();''')
sub('world/expansion','        self.day_site(first_index, "plot", point + base, o.kind);','''        self.mark(start,owner);self.adjust_shells(shells,owner);
        if o.kind==3 {if let Some(c)=super::buildings::edit(owner){self.shops.last_mut().unwrap().adjust(c);}}
        else if matches!(o.kind,0|1|4|7|8){self.adjust_entry(owner);}
        self.day_site(first_index, "plot", point + base, o.kind);''')
sub('world/district','        let mut retired =','        let part_ids=super::buildings::parts();\n        let mut retired =')
sub('world/district','                if mode == 7 &&','''                let owner=part_ids.get(&id).copied().unwrap_or(0);
                if super::buildings::edit(owner).is_some_and(|c|c.hidden()){
                    omitted[0]+=points.len();omitted[1]+=local.len();continue;
                }
                let shells=self.shells.len();
                if mode == 7 &&''')
sub('world/district','                let first_index = self.indices.len();','''                self.mark(base as usize,owner);self.adjust_shells(shells,owner);
                let first_index = self.indices.len();''')
sub('world/facades','        for block in','        let owners=super::buildings::ids(include_str!("../skins05.csv"));\n        for block in')
sub('world/facades','            if garden {\n                // Still','''            let owner=owners[block as usize];
            if garden || super::buildings::edit(owner).is_some_and(|c|c.hidden()) {
                // Still''')
sub('world/facades','            ids.resize(num','            self.mark(start as usize,owner);\n            ids.resize(num')
sub('world/civic_detail','    for (index, record) in OFFICES','    let owners=super::buildings::ids(include_str!("../civic_towers.csv"));\n    for (index, record) in OFFICES')
sub('world/civic_detail','        site(m, p(x, y, z), yaw, |m| {\n            let trim','''        let owner=owners[index];if super::buildings::edit(owner).is_some_and(|c|c.hidden()){continue}
        let first=m.vertices.len();
        site(m, p(x, y, z), yaw, |m| {
            let trim''')
sub('world/civic_detail','        })\n    }\n}\n\nimpl Mesh {\n    pub(super) fn obstruction_posts','        });m.mark(first,owner);\n    }\n}\n\nimpl Mesh {\n    pub(super) fn obstruction_posts')
sub('world/district','        include_bytes!("../../assets/obstruction.bin")','''        let owners=super::buildings::ids(include_str!("../obstruction.csv"));
        include_bytes!("../../assets/obstruction.bin")''')
sub('world/district','            .flat_map(|(_, row)| row.iter().copied())','''            .filter_map(|(i,row)|{
                let mut a:[f32;4]=bytemuck::pod_read_unaligned(row);
                if let Some(c)=super::buildings::edit(owners[i]){
                    if c.hidden(){return None}
                    let p=c.point(Vec3::new(a[0],a[1],a[2]));a[..3].copy_from_slice(&p.to_array());
                }
                Some(bytemuck::cast::<_,[u8;16]>(a))
            }).flatten()''')
sub('world/civic_detail','        for row in super::beacon_data().chunks_exact(16) {','''        let owners=super::buildings::ids(include_str!("../obstruction.csv"));
        let mut active=owners.into_iter().enumerate().filter(|(i,_)|super::district::infill::LIGHTS.binary_search(&(*i as u32)).is_err()).map(|(_,id)|id);
        for row in super::beacon_data().chunks_exact(16) {
            let first=self.vertices.len();''')
sub('world/civic_detail','                [0.43, 0.012, 0.007, 34.],\n                MID,\n            );','''                [0.43, 0.012, 0.007, 34.],
                MID,
            );
            if crate::studio::launch().is_none(){self.mark(first,active.next().unwrap());}''')
sub('studio/preview','fn geometry(mesh: &Mesh,','fn geometry(l:&Layer, mesh: &Mesh,')
sub('studio/preview','    let mut remap =','    let mut owners=Vec::<f32>::new();\n    let mut remap =')
sub('studio/preview','            let normal = (b - a).cross(c - a).normalize_or_zero();','''            let raw=mesh.owners.get(tri[0] as usize).copied().unwrap_or(0);
            let owner=raw%20000;let edit=if raw>=20000{None}else{l.edits.get(&owner)};
            if edit.is_some_and(|e| e.hidden()){continue}
            owners.push(owner as f32);
            let normal = (b - a).cross(c - a).normalize_or_zero();
            let normal=edit.map_or(normal,|c|c.normal(normal));''')
sub('studio/preview','                    let v = mesh.vertices[ix as usize];','''                    let mut v = mesh.vertices[ix as usize];
                    if let Some(c)=edit{v.p=c.point(v.p.into()).to_array();c.color(&mut v.paint);}''')
sub('studio/preview','    emit(&pts, &ids, send);\n}\n#[no_mangle]','''    emit(&owners,&[],send);
    emit(&pts, &ids, send);
}
#[no_mangle]''')
sub('studio/preview','geometry(scenery(),','geometry(&l,scenery(),')
sub('studio/preview','geometry(&m,','geometry(&l,&m,')
sub('studio/preview','        3 => {','''        5 => {
            let data:Vec<f32>=l.lots.iter().flat_map(|&(p,yaw,id)|{
                let m=&models()[id];
                let a=Vec2::from_angle(yaw).abs();
                [p.x,p.y,l.bed(p),m.h,a.x*m.w+a.y*m.d,a.y*m.w+a.x*m.d]
            }).collect();
            emit(&data,&[],send);
        }
        3 => {''')
sub('studio','        for &(p, _, id) in &self.lots {\n            let m =','''        for (i,&(p, _, id)) in self.lots.iter().enumerate() {
            let e=self.edits.get(&(10000+i as u32));
            if e.is_some_and(|c|c.hidden()){continue}
            let p=e.map_or(p,|c|p+Vec2::new(c.delta.x,c.delta.z));
            let m =''')
sub('studio','        for &(p, _, id) in &layer.lots {','''        for c in layer.edits.values().filter(|c|c.finish!=5){
            let p=c.origin+c.delta;
            if layout::distance(Vec2::new(p.x,p.z),from,end)<100. {
                top=top.max(p.y+140.*c.height);
            }
        }
        for &(p, _, id) in &layer.lots {''')
sub('studio','        for (idx, path) in self.roads.iter().enumerate() {','''        let mut ids:Vec<_>=self.edits.keys().copied().collect();
        ids.sort_unstable();
        for id in ids {
            let c=self.edits[&id];
            if c.model>0 && c.finish!=5 {m.rebuild_site(id,c);}
        }
        for (idx, path) in self.roads.iter().enumerate() {''')
sub('studio/preview','2..=4 => l.edit','40..=85 => l.edit(poly[0],4,3+(mode-40) as usize),\n        2..=4 => l.edit')
sub('studio/layout','axis.to_angle(), choose(p, style), &[]','axis.to_angle(), if style>=3 {style-3} else {choose(p, style)}, &[]')
sub('studio/preview','    let mut visit =','    let shift=l.edits.values().map(|c|c.delta.length()).fold(0f32,f32::max);\n    let mut visit =')
sub('studio/preview','d < limit + cell.radius','d < limit + cell.radius + shift')
sub('studio/preview','Vec2::new(a.x, a.z).distance_squared(center)','(Vec2::new(a.x, a.z)+l.edits.get(mesh.owners.get(tri[0] as usize).unwrap_or(&0)).map_or(Vec2::ZERO,|c|Vec2::new(c.delta.x,c.delta.z))).distance_squared(center)')
sub('studio','140.*c.height','if c.model>0 {c.floors as f32*5.5+8.}else{140.*c.height}')
sub('world/streets/parcels','self.house.p+=c.delta.xz();','self.house.p+=c.delta.xz();self.house.r*=c.scale;')
sub('studio','        for r in &self.roads {','''        for c in self.edits.values().filter(|c|c.finish!=5) {
            add((c.origin+c.delta).xz(),c.size.length().min(200.)*0.55+4.);
        }
        for r in &self.roads {'''.replace('(c.origin+c.delta).xz()','Vec2::new(c.origin.x+c.delta.x,c.origin.z+c.delta.z)'))
sub('studio/preview','        5 => {\n            let data:Vec<f32>=l.lots.iter()', '''        6 => {
            let data:Vec<_>=models().iter().flat_map(|m|[m.w,m.d,m.h]).collect();
            emit(&data,&[],send);
        }
        5 => {
            let data:Vec<f32>=l.lots.iter()''')
# SceneKit lacks the game shader's procedural tower windows. Show one band per storey.
sub('world/expansion','        let top = base + Vec3::Y * h;','''        if self.rebuilding && crate::studio::launch().is_none() && floors>6 {
            let tint=[0.065,0.114,0.162,32.];
            for level in 0..floors {
                let center=base+Vec3::Y*(pitch*(level as f32+0.55));
                for side in [-1.,1.] {
                    panel(self,center+Vec3::Z*(side*(d*0.5+0.05)),Vec3::X*(w*0.465),Vec3::Y*(pitch*0.295),tint);
                    panel(self,center+Vec3::X*(side*(w*0.5+0.05)),Vec3::Z*(d*0.465),Vec3::Y*(pitch*0.295),tint);
                }
            }
        }
        let top = base + Vec3::Y * h;''')
