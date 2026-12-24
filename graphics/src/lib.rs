//! Shared renderer and game session. Desktop and Apple UI hosts provide drawables.
#![deny(unsafe_op_in_unsafe_fn)]
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
pub mod capture;
pub mod gpu;
mod harbour;
pub mod hud;
#[cfg(any(target_os = "ios", target_os = "visionos"))]
mod mobile;
pub mod panel;
mod post;
mod preparation;
#[cfg(not(any(target_os = "ios", target_os = "visionos")))]
mod probes;
pub mod session;
mod traffic;
pub mod vapour;
mod world;

#[cfg(any(target_os = "macos",target_os="ios"))]
pub mod studio;

#[cfg(all(any(target_os="macos",target_os="ios"),not(feature="survey143")))]
mod atlas;

#[path="mobile/route.rs"]
mod route;
pub mod survey {
    use super::{route,session::Session,capture::Capture,gpu::{Settings,TimeOfDay::*}};
    thread_local! { static EYE: std::cell::Cell<Option<route::Pose>>=std::cell::Cell::new(None); }
    pub fn camera()->Option<(glam::Vec3,glam::Mat4)> {
        EYE.with(|p|p.get().map(|v|v.camera(2853./2007.)))
    }
    pub fn photos()->bool { EYE.with(|p|p.get().is_some()) }
    pub fn photo(id:usize,dir:&std::path::Path) {
        assert!((1..=56).contains(&id));
        let leg=(id-1)%14;
        let t=route::LEGS[leg].photo;
        let time=[Day,Dusk,Sunset,Night][(id-1)/14];
        let mut s=Session::new(10,true);
        route::fly(&mut s,leg,t);
        EYE.with(|p|p.set(Some(route::at(leg,t))));
        let cap=Capture::for_period([1536,1081],1,time);
        cap.shot(&s,Settings{camera:0,fx:true,economy:false,time_of_day:time,..Default::default()},&dir.join(format!("{id:02}.png")));
    }
}
