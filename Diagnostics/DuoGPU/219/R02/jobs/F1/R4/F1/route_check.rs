// CPU-only. host_check.py injects the original 218 selector and C03 picked()
// function with its two source reads mediated by checked_pick().
use super::jf1_caps::{Frame,Key,Pending,Page};
use super::world::{Tile,Vertex};

#[derive(PartialEq,Clone,Copy,Debug)]
enum TimeOfDay {Day,Dusk,Night,Sunset}
impl TimeOfDay {fn sun(self)->Vec3 {Vec3([0.,1.,0.])}}
#[derive(PartialEq)]
struct Vec3([f32;3]);
impl Vec3 {fn from_slice(v:&[f32])->Self {Self([v[0],v[1],v[2]])}}
#[derive(Clone,Copy)]
struct View {quality:u8,map:bool,preview:bool,rays:bool}
#[derive(Clone,Copy,Default)]
struct Uniforms {
    origin:[f32;4], sun:[f32;4], optics:[f32;4], canopy_origin:[f32;4],
    climate:[f32;4], atmosphere:[f32;4],
}

// ORIGINAL_GATES
struct Stats { library: u8 }
struct Scene {
    rt: Option<(u8,())>, raster:u8, daylight:Option<u8>, clear_dusk:Option<u8>,
    nocturnal:Option<u8>, experiment218:Stats,
}
impl Scene {
    fn select(&mut self, v:&View, time:TimeOfDay, map:bool, u:Uniforms, simulated_i2:bool,
              finite_vp:bool) -> Request {
        // ORIGINAL_HARDWARE
        // This copy only asks the 218 predicate if period inputs are canonical.
        // Original v and actual 218 program selection are unmodified.
        let valid = use_daylight(time,&View{quality:1,..*v},!map,hardware.is_some(),&u);
        // ORIGINAL_DAY
        // A hypothetical wider selector, enabled only in the CPU fixture.
        let specialized = specialized || (simulated_i2 && v.quality == 2 && valid && self.daylight.is_some());
        // ORIGINAL_CLEAR
        // ORIGINAL_NIGHT
        // ORIGINAL_STATS
        assert_eq!(*pipes,self.experiment218.library);
        Request {
            selected:self.experiment218.library,quality:v.quality,
            main_day_or_dusk:valid && finite_vp,proof:Some(proof()),
        }
    }
}

fn proof() -> Publication {
    Publication { world:7, resources:[7;14], page:19, command:41, sealed:true,
                  current:true, callback_registered:true }
}

fn matrix() {
    use TimeOfDay::*;
    let mut count=0;
    let mut hits=[[0usize;6];4];
    for mask in 0..2048usize {
        let bit=|k:usize| mask & (1<<k) != 0;
        let mut scene=Scene {
            rt:(!bit(4)).then_some((1,())),raster:0,daylight:(!bit(5)).then_some(2),
            clear_dusk:(!bit(6)).then_some(3),nocturnal:Some(4),experiment218:Stats{library:0},
        };
        for quality in 0..=3 {
            for time in [Day,Dusk,Night,Sunset] {
                let v=View{quality,map:bit(0),preview:bit(1),rays:!bit(2)};
                let mut u=Uniforms{sun:[0.,1.,0.,match time {Day=>1.,Dusk=>0.24,_=>0.}],
                        optics:[1.,1.,0.,0.],..Uniforms::default()};
                if bit(7) { u.origin[3]=1.; }
                if bit(8) { u.climate[0]=1.; }
                if bit(9) { u.canopy_origin[3]=1.; }
                let i2=bit(10);
                let r=scene.select(&v,time,bit(3),u,i2,true);
                let valid=mask & 31 == 0 && matches!(time,Day|Dusk) && !bit(7) && !bit(9);
                let expected = if !valid || !matches!(quality,1|2) { 0 }
                    else if bit(5) || (quality==2 && !i2) { if quality==2 {1} else {0} }
                    else if time==Dusk && !bit(8) && !bit(6) {3} else {2};
                for lib in ALL {
                    let allow=r.allows(lib);
                    assert_eq!(allow,expected!=0 && lib_id(lib)==expected,"{mask} {quality} {time:?}");
                    if allow {
                        hits[quality as usize][expected as usize]+=1;
                        assert!(!scene.select(&v,time,bit(3),u,i2,false).allows(lib));
                        for bad in 0..5 {
                            let mut x=u;
                            match bad {
                                0=>x.sun[0]=1.,1=>x.sun[3]=f32::NAN,2=>x.sun[1]=-1.,
                                3=>x.optics[0]=0.,_=>x.origin[3]=f32::INFINITY,
                            }
                            assert!(!scene.select(&v,time,bit(3),x,i2,true).allows(lib));
                        }
                    }
                    count+=1;
                }
            }
        }
    }
    assert_eq!(hits[1][1],0);
    assert!(hits[1][2..=3].iter().chain(&hits[2][1..=3]).all(|n| *n>0));
    println!("CPU gates {count}, synthetic accepted counts by actual library {hits:?}");
}

fn receipts(request: Request, row:&Pair) {
    let key=Key{publication:proof(),quality:request.quality,library:request.selected,
        origin:row.origin,full_sha:row.full_sha,companion_sha:row.companion_sha};
    let tiles=[Tile{id:0,far:0..6}];
    let v=Vertex{p:[0.;3],n:[0.6,-0.8,0.],paint:[1.,1.,1.,33.],part:3.5};
    let page=Page::build(19,&[v;3],&[0,1,2,0,1,2],&tiles).unwrap();
    let frame=|| {
        let mut f=Frame{quality:key.quality,library:key.library,companion_sha:key.companion_sha,
                        ..Default::default()};
        f.encode(&tiles,page.verified(&proof(),&tiles,6),|_|true,|s,ix|{assert!(s);assert_eq!(ix,0..6)});
        f
    };
    assert!(!Request{proof:None,..request}.allows(row.lib));
    for bad in 0..20 {
        let mut pubn=proof();
        match bad {
            0..=13 => pubn.resources[bad]=6,
            14=>pubn.page=0,15=>pubn.command=0,16=>pubn.sealed=false,17=>pubn.current=false,
            18=>pubn.callback_registered=false,_=>pubn.world=0,
        }
        assert!(!Request{proof:Some(pubn),..request}.allows(row.lib));
        assert!(page.verified(&pubn,&tiles,6).is_none());
        assert!(Pending::submit(Key{publication:pubn,..key},frame()).is_none());
    }
    assert!(page.verified(&Publication{page:18,..proof()},&tiles,6).is_none());
    for bad in 0..11 {
        let mut ticket=Pending::submit(key,frame());
        assert!(ticket.is_some());
        let mut actual=key;
        match bad {
            0=>actual.publication.command+=1,1=>actual.publication.current=false,
            2=>actual.publication.resources[4]-=1,3=>actual.quality=0,4=>actual.library=0,
            5=>actual.origin="A",6=>actual.full_sha="foreign",7=>actual.companion_sha="foreign",
            8=>actual.publication.page+=1,_=>{},
        }
        let f=Pending::complete(&mut ticket,actual,bad!=9);
        assert_eq!(f.is_some(),bad==10);
        assert!(Pending::complete(&mut ticket,key,true).is_none());
    }
    let mut f=frame(); f.no_table=1;
    assert!(Pending::submit(key,f).is_none());
    let mut f=frame(); f.companion_sha=""; assert!(Pending::submit(key,f).is_none());
}

const ALL: [Lib;6]=[Lib::Raster,Lib::Hardware,Lib::Daylight,Lib::ClearDusk,Lib::Nocturnal,Lib::Night];

pub(super) fn exercise(case:usize) {
    if case==0 {matrix();}
    let arm=match case {1=>"FS",8=>"A",9=>"G",_=>"F"};
    lab::init(&["--experiment219".into(),arm.into()],true);
    for (i,lib) in ALL.into_iter().enumerate() {
        assert_eq!(lib_id(lib) as usize,i);
        let (a,sha)=A_INPUT[i];
        let mut r=Request{quality:if i==1 {2} else {1},selected:lib_id(lib),
                          main_day_or_dusk:true, proof:Some(proof())};
        let raw=lab::pick(lib,a);
        if case==2 {r.proof=None;}
        if case==10 {r.selected=0;}
        let allowed=(1..=3).contains(&i) && !matches!(case,2|8|9|10);
        assert_eq!(matching(lib,raw,&r).is_some(),allowed);
        assert!(checked_pick(lib,"wrong",&r).is_err());
        let bad=Pick{origin:"F",src:"foreign",sha:"foreign",note:""};
        if case==6 {assert!(lab::freeze(lib,bad));}
        let mut attempts=Vec::new();
        let result = picked(&r,lib,a,|p|{
            let valid=matching(lib,p,&r);
            if p.origin=="A" {assert_eq!((p.src,p.sha),(a,sha));}
            else {assert!(allowed && valid.is_some());}
            attempts.push(p.origin);
            if attempts.len()==1 {
                match case {
                    4 => assert!(lab::freeze(lib,lab::fallback(lib,a))),
                    5 => assert!(lab::freeze(lib,bad)),
                    7 => assert!(lab::freeze(lib,Pick{sha:"wrong",..raw})),
                    12 => assert!(lab::freeze(lib,Pick{src:"different",sha:"different",..raw})),
                    13 => assert!(lab::freeze(lib,raw)),
                    14 => assert!(lab::freeze(lib,Pick{note:"stale",..raw})),
                    16 => assert!(lab::freeze(lib,Pick{src:"foreign-with-same-claimed-hash",..raw})),
                    15 => assert!(lab::freeze(lib,Pick{sha:"",..bad})),
                    _=>(),
                }
            }
            if case==11 || (matches!(case,3|13) && p.origin!="A") {
                return Err("injected CPU error".into());
            }
            Ok(p)
        });
        let must_fail = matches!(case,5|6|7|11|12|14|15|16) || (case==13 && i>0);
        assert_eq!(result.is_err(),must_fail,"case {case}, {lib:?}, {attempts:?}");
        if let Ok(p)=result {
            assert_eq!((p.origin,p.sha,p.note),
                       (lab::lib_origin(i as u8),lab::lib_sha(i as u8),lab::lib_note(i as u8)));
            let is_trial=allowed && !matches!(case,3|4);
            assert_eq!(p.origin!="A",is_trial);
            if is_trial {
                receipts(r,matching(lib,p,&r).unwrap());
            }
            if case==4 {assert_eq!(p.note,"compile");assert_eq!(attempts.len(),2);}
            if case==3 && allowed {assert_eq!(attempts,["F","A"]);}
        }
        if case==6 {assert!(attempts.is_empty());}
        assert!(attempts.len()<=2);
        assert!(matching(lib,Pick{src:"other",..raw},&r).is_none());
        assert!(matching(lib,Pick{sha:"",..raw},&r).is_none());
        assert!(matching(lib,Pick{note:"missing",..raw},&r).is_none());
    }
    println!("CPU selection case {case} x six real C03 Lib values ok");
}
