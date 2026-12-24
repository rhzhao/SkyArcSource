//! Specialize only the opaque building / ground fragment programs. The vertex
//! functions, water, vehicle, shadow maps and post processing stay byte-for-byte
//! in the original library. Every lookup must match the frame's actual inputs.
use super::frame::Uniforms;
use super::pipeline::specialized;
use crate::period::TimeOfDay;
use metal::*;

type Pipe = RenderPipelineState;

pub(super) struct City {
    sun: f32,
    bits: f32,
    pub facade: Pipe,
    pub town: Pipe,
    pub land: Pipe,
    pub reflected_facade: Pipe,
    pub reflected_town: Pipe,
    pub clipped_facade: Pipe,
    pub clipped_town: Pipe,
}

pub(super) const TIMES: [TimeOfDay; 4] = [
    TimeOfDay::Day, TimeOfDay::Dusk, TimeOfDay::Sunset, TimeOfDay::Night
];

impl City {
    pub fn build(d: &DeviceRef, libs: &Libraries, time: TimeOfDay) -> Result<Self, String> {
        let look = time.look();
        let sun = look.intensity;
        let bits = look.bits() as f32;
        let pipe = |vs,fs,reflected:bool| {
            let values = FunctionConstantValues::new();
            for (i, value) in [sun, bits, u8::from(reflected) as f32].iter().enumerate() {
                values.set_constant_value_at_index((value as *const f32).cast(),MTLDataType::Float,i as _);
            }
            specialized(d,&libs.base,if reflected{&libs.fragment}else{&libs.main},vs,fs,values)
        };
        Ok(Self {
            sun,bits,
            facade:pipe("facade_vs","facade_fs",false)?,
            town:pipe("settlement_vs","land_fs",false)?,
            land:pipe("land_vs","terrain_fs",false)?,
            reflected_facade:pipe("facade_vs","facade_fs",true)?,
            reflected_town:pipe("settlement_vs","land_fs",true)?,
            clipped_facade:pipe("facade_vs","facade_clip_fs",true)?,
            clipped_town:pipe("settlement_vs","mirror_land_fs",true)?,
        })
    }
    pub fn matches(&self, u:&Uniforms)->bool {
        u.sun[3]==self.sun && u.canopy_origin[3]==self.bits && u.origin[3]==0. && u.optics[..2]==[1.,1.]
    }
}

pub(super) struct Libraries {
    base: Library,
    fragment: Library,
    main: Library,
}
impl Libraries {
    pub fn new(d:&DeviceRef)->Result<Self,String>{
        let options=CompileOptions::new();
        let base=d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"),"/hardware.metal")),&options)?;
        let fragment=d.new_library_with_source(include_str!(concat!(env!("OUT_DIR"),"/city.metal")),&options)?;
        let source=include_str!(concat!(env!("OUT_DIR"),"/city.metal")).replace(" = skyReflected;", " = g.origin.w;");
        let main=d.new_library_with_source(&source,&options)?;
        Ok(Self{base,fragment,main})
    }
}
