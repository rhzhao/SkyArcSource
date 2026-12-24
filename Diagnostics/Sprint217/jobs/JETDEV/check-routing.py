"""Source routing check only. Does not replace the Rust tests or an actual frame capture."""
from pathlib import Path
from re import findall
def read(file):
    return Path(file).read_text()
gpu=read("graphics/src/gpu.rs")
bvh=read("graphics/src/gpu/flight_rays.rs")
session=read("graphics/src/session.rs")
vapour=read("graphics/src/vapour.rs")
views=read("crates/sky-view/src/lib.rs")
shaders=read("graphics/external_aircraft.rs")
frame=gpu[gpu.index('    fn draw_scene('):gpu.index('fn shaders_are_valid_even_without_a_gpu()')]
assert frame.count('Model::for_frame(session, &s)')==1
assert findall(r'set_bind_group\(0, &([^,]+),',frame)==['vehicle.group']*3+['vehicle.mirror_frame','vehicle.group']
assert 'let proxy = &vehicle.proxy;' in frame and frame.count('proxy.draw(')==3
assert 'seat_for(model.arc49())' in frame and 'let mut rev = u;' in frame
assert gpu.count('compose_for(s.q,')==2
assert 'arc49: self.is_arc49(),' in session
assert 's.arc49' in vapour and 'cfg!(feature="arc49")' not in vapour
assert 'g.seat.z< -5.' in shaders and '-6.0' in views and '-3.51' in views
assert 'world::aircraft_proxy_for(&details, arc49)' in gpu
for fn in ('aircraft_for','medium_aircraft_for','outfit_for','flight_deck_for'):
    assert f'world::{fn}(arc49)' in gpu
assert 'self.0.clone()' in bvh and 'out.extend_from_slice(&self.0)' in bvh
assert 'cfg!(feature' not in bvh
print('PASS source checks: one Model::for_frame, four primary and one mirrored bind, same per-model proxy, seat, fallback camera, vapour and BVH routing.')
