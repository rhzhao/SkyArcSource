// W2 contract fixture, replaced by 2-7.
use super::*;
use std::{io,path::Path};
pub fn store(_path:&Path,_wards:&[Ward],_burn:&[BurnCell],_now:f32)->io::Result<()>{Err(io::ErrorKind::Unsupported.into())}
pub fn load(_path:&Path,_now:f32)->io::Result<(Vec<Ward>,Vec<BurnCell>)>{Err(io::ErrorKind::Unsupported.into())}
