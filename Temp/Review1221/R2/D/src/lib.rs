#[path="apple/stages.rs"] pub mod stages;
pub mod render { use metal::*; pub fn allocate_texture(d:&DeviceRef,t:&TextureDescriptorRef)->Option<Texture>{Some(d.new_texture(t))} }
#[path="apple/fx.rs"] pub mod fx;
