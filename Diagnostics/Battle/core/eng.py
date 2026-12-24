from pathlib import Path
p=Path('crates/sky-battle/src/engine.rs')
s=p.read_text()
s=s.replace('use sky_world::battle::parts;', '''use sky_world::battle::{parts, save, damage, wildfire::Wildfire};
use std::{io, path::{Path,PathBuf},time::SystemTime};

/// An interactive battle may opt into a shared record of the landscape only.
/// No combatants, projectiles or live flames are restored on a new flight.
struct Record {
    path: PathBuf,
    root: PathBuf,
    stamp: Option<(SystemTime,u64)>,
    dirty: bool,
    next: f32,
}
fn stamp(path:&Path)->io::Result<Option<(SystemTime,u64)>>{
    match path.symlink_metadata(){
        Ok(m) if m.is_file()=>Ok(Some((m.modified()?,m.len()))),
        Ok(_)=>Err(io::ErrorKind::InvalidData.into()),
        Err(e) if e.kind()==io::ErrorKind::NotFound=>Ok(None),
        Err(e)=>Err(e),
    }
}
impl Drop for Battle {
    fn drop(&mut self){self.checkpoint()}
}''')
s=s.replace('    arsenal: weapons::Arsenal,','''    assigned: Option<Vec3>,
    wild: Wildfire,
    record: Option<Record>,
    pub save_failed: bool,
    arsenal: weapons::Arsenal,''').replace('            arsenal: Default::default(),','''            assigned:None, wild:Default::default(), record:None, save_failed:false,
            arsenal: Default::default(),''')
s=s.replace('        battle.sense();','''        for p in &mut battle.snap.planes {
            if p.role==Role::Awacs {p.ag=0;p.bombs=0;}
        }
        battle.sense();''',1)
s=s.replace('    fn sense(&mut self) {','''    pub fn assign_strike(&mut self, target:Option<Vec3>) {
        self.assigned=target.filter(|v|v.is_finite() && v.x.abs().max(v.z.abs())<=sky_world::HALF_EXTENT as f32 && self.snap.planes.iter().any(|p|p.id==2 && p.status==Status::Flying));
        if let Some(p)=self.pilots.iter_mut().find(|p|p.id==2) {
            p.brain=Default::default();
            p.order=Order{id:2,..Default::default()};
        }
    }
    pub fn strike_target(&self)->Option<Vec3>{self.assigned}

    /// Root must already exist. A missing volume or invalid record disables
    /// saving for this battle instead of replacing previously recorded damage.
    pub fn attach(&mut self,root:&Path)->io::Result<()> {
        if self.record.is_some() || self.tick!=0 || !self.snap.wards.is_empty() || !self.snap.burn.is_empty(){
            return Err(io::ErrorKind::AlreadyExists.into())
        }
        self.save_failed=true;
        if !root.is_dir(){return Err(io::ErrorKind::NotFound.into())}
        let path=root.join("Saves/arc07.sav");
        let before=stamp(&path)?;
        if before.is_some(){
            let (wards,burn)=save::load(&path,self.snap.time)?;
            if before!=stamp(&path)? {return Err(io::ErrorKind::WouldBlock.into())}
            self.snap.wards=wards;
            self.snap.burn=burn;
        }
        self.record=Some(Record{path,root:root.to_path_buf(),stamp:before,dirty:false,next:5.});
        self.save_failed=false;
        Ok(())
    }
    pub fn checkpoint(&mut self) {
        let Some(r)=self.record.as_mut().filter(|r|r.dirty) else{return};
        let result=(||->io::Result<()>{
            if !r.root.is_dir() || stamp(&r.path)?!=r.stamp{return Err(io::ErrorKind::WouldBlock.into())}
            save::store(&r.path,&self.snap.wards,&self.snap.burn,self.snap.time)?;
            r.stamp=stamp(&r.path)?;
            r.dirty=false;
            r.next=self.snap.time+5.;
            Ok(())
        })();
        if let Err(e)=result{
            eprintln!("Battle save stopped at {} ({e})",r.path.display());
            self.record=None;
            self.save_failed=true;
        }
    }

    fn sense(&mut self) {''')
s=s.replace('            if me.status != Status::Flying || me.role != Role::Fighter {\n                continue;', '''            if me.status != Status::Flying || me.role != Role::Fighter {
                if me.id==2{self.assigned=None;}
                continue;''')
i=s.index('                    pilot.order =\n')
j=s.index('                    pilot.order.id',i)
s=s[:i]+'''                    let strike=if me.id==2 {
                        let order=self.assigned.and_then(|at| pilot.brain.strike(me,scope,&self.rules,self.snap.time,dt*6.,at,&self.snap.wards));
                        if order.is_none(){self.assigned=None}
                        order
                    }else{None};
                    pilot.order=strike.unwrap_or_else(||pilot.brain.decide(me,scope,&self.rules,self.snap.time,dt*6.));
'''+s[j:]
s=s.replace('        self.fall(dt);','''        self.fall(dt);
        let moving=self.snap.wards.iter().any(|w|w.collapse>0. && w.collapse<1.);
        damage::advance(&mut self.snap.wards,dt);
        self.wild.advance(&mut self.snap.burn,now,wind);
        for f in &mut self.snap.fires {
            if f.building!=0 && self.snap.wards.iter().any(|w|w.id==f.building && w.collapse>=0.52){
                let y=sky_world::relief::surface(f.p.x as f64,f.p.z as f64) as f32;
                f.p.y=f.p.y.min(y+2.5);
            }
        }
        if let Some(r)=&mut self.record{
            r.dirty |= moving || self.snap.burn.iter().any(|c| c.flame>0.);
            if r.dirty && now>=r.next{ self.checkpoint(); }
        }''')
s=s.replace('    fn fire(&mut self, event:', '''    fn strike(&mut self,e:Event){
        damage::strike(&mut self.snap.wards,e.building,e.p,e.energy);
        if let Some(r)=&mut self.record{r.dirty=true}
    }
    fn ignite(&mut self,p:Vec3){
        self.wild.ignite(&mut self.snap.burn,p,self.snap.time);
        if let Some(r)=&mut self.record{r.dirty=true}
    }
    fn fire(&mut self, event:''')
s=s.replace('                EventKind::BuildingHit if event.building != 0 => {','''                EventKind::Impact if event.weapon!=Kind::Gun && event.weapon!=Kind::Flare && event.building==0=>{
                    let (x,z)=(event.p.x as f64,event.p.z as f64);
                    let y=sky_world::relief::surface(x,z);
                    if y>=sky_world::water(x,z)-0.001 && event.p.y as f64<=y+3. {
                        self.ignite(event.p);
                        self.fire(event,38.,5.);
                    }
                }
                EventKind::BuildingHit if event.building != 0 => {
                    self.strike(event);''').replace('self.fire(event, 35., 7.);','self.fire(event, 160., 8.);')
s=s.replace('            let before = w.state.p;\n            let contact = broken::step(&mut w.state, w.body, self.snap.wind, dt);','            let contact=broken::step_live(&mut w.state,w.body,self.snap.wind,dt,&self.snap.wards);')
i=s.index('            let mut pose = w.pose();')
j=s.index('            let outside',i)
s=s[:i]+'''            let pose=w.pose();
            let building=match contact{broken::Contact::Building(id)=>id,_=>0};
'''+s[j:]
s=s.replace('let done = contact || building != 0 || outside;', 'let done = contact!=broken::Contact::Air || outside;').replace('self.impact(w.owner, w.part, pose, building, false);','self.impact(w.owner, w.part, pose, building, contact==broken::Contact::Water);')
s=s.replace('        if building != 0 {\n            self.snap.events.push(Event {','''        if building != 0 {
            self.strike(event);
            self.snap.events.push(Event {''')
s=s.replace('            self.fire(\n                event,\n                if main { 90. }', '''            if building==0 {self.ignite(pose.p)}
            self.fire(
                event,
                if main { 130. }''')
p.write_text(s)
