// Stand-alone interface harness. Uses CPU mocks for app state, never constructs
// a Metal object or an application. rustc --emit=metadata only.
#![allow(unused,dead_code)]
mod apple {
    mod frame { pub(super) type Uniforms = [[u32;4];48]; }
    mod geometry {
        use metal::{Buffer,MTLIndexType};
        pub(super) struct Geometry { pub len:u32, pub facade:bool, pub v:Buffer, i:Buffer }
        impl Geometry {
            pub fn main_index_bytes219(&self)->u32 {4}
            pub fn index_bytes219(&self)->u32 {4}
            pub fn generation219(&self)->u64 {0}
            pub fn witness_indices219(&self)->(MTLIndexType,&Buffer) {(MTLIndexType::UInt32,&self.i)}
        }
    }
    mod gp219 {pub(super) fn crc<T>(b:&[T])->u32 {0}}
    mod lab218 {
        pub(super) fn lib_origin(i:u8)->&'static str {""}
        pub(super) fn lib_sha(i:u8)->&'static str {""}
        pub(super) fn actual()->String {String::new()}
        pub(super) fn seal()->String {String::new()}
        pub(super) fn resources()->&'static str {""}
        pub(super) fn content()->&'static str {""}
    }
    mod trial {
        use std::{fs,io::{self,Write}};
        use metal::*;
        mod nora {
            pub const PHOTOS:[usize;5] = [150,264,429,504,549];
            pub fn marker(_:f32)->usize {1}
            pub fn frame_time(_:usize)->f32 {0.}
        }
        struct Pose {arc49:bool}
        pub(super) struct View {camera:u8,map:bool,preview:bool,quality:u8,period:u8,pose:Pose}
        struct Row {sample218:(u32,(u32,u64,bool))}
        pub(super) struct Trial {
            capture232:Option<Box<Run232>>, interrupted:bool, photos:bool, frames:Vec<Row>,
            path:std::path::PathBuf, local:f32, id:usize,
        }
        impl Trial {
            fn capture(&self)->bool {false}
            fn motion_index219(&self,k:usize)->Option<usize> {None}
        }
        include!("guard_generated.rs");
        include!("observe232.rs");
    }
}
