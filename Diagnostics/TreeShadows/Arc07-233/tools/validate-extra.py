import os,re,sys,json,quiescent as q
from pathlib import Path
D=Path(__file__).resolve().parents[1]
env=dict(os.environ,SKYARC_PARK_WITNESSES='/Volumes/SkyArcStorage/SideChat/2026-12-22-AQ1/公园投影.csv')
exe=re.findall('Executable unittests .*?\\((.*)\\)',(D/'logs/tests-build.log').read_text())[0]
filters='gpu::shaders_are_valid gpu::daylight_cycle gpu::scene_quality gpu::stream:: gpu::surf:: gpu::mirror_fades gpu::crowns:: apple::pipeline::native_programs apple::scene:: apple::frame::clear_dusk apple::frame::tests::map_frame apple::frame::tests::mirror apple::mirror_crop:: apple::geometry:: apple::effects::surf apple::route::nora:: apple::lab218::tests::normal_launch apple::camera::map_coordinates apple::trace::sun_corridors world::lighting:: world::grove:: world::reflection:: world::street_shadows:: apple::pipeline::apple_pipelines apple::render::streaming_uploads_wait_for_the_actual_reader apple::render::suspend_stops_build_submissions_until_resumed_or_closed apple::render::hud_pool_reuses_idle_and_never_writes_busy_slots'.split()
cmd=[exe,'--test-threads=1','--nocapture','--include-ignored',*filters,'--skip','export_looks','--skip','full_forest_census','--skip','crown_rebuild_cpu']
for i in range(1,8):
 base=D/'logs'/f'extended-{i}'
 if base.with_suffix('.log').exists():continue
 rec={'pre':q.preclear(5),'filters':filters}
 def save():
  base.with_suffix('.json').write_text(json.dumps(rec,indent=2))
 with base.with_suffix('.log').open('xb') as f:
  try:p=q.guarded(cmd,D/'work',env,f,rec,save)
  except InterruptedError:continue
 rec['exit']=p.returncode;save();print(base,rec['samples'],rec['overlap']);print(base.with_suffix('.log').read_text()[-1150:])
 sys.exit(p.returncode)
raise RuntimeError('Busy')
