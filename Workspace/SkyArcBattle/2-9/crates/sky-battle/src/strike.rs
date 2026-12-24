// W2 contract fixture, replaced by 2-2.
use super::*;
pub fn designate(pose:Pose, _wards:&[Ward]) -> Option<(Vec3,BuildingId)> {Some((pose.p+pose.forward()*1800.,0))}
