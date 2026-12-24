import os
R='/Volumes/SkyArcStorage/Workspace/SkyArcEngine/graphics/src/'
C={
'A 机制，改少量依赖即可搬':'apple/render.rs apple/ray.rs apple/fx.rs apple/stages.rs apple/geometry.rs apple/instruments.rs gpu/stream.rs preparation.rs world/survey.rs world/water.rs mobile/timing.rs'.split(),
'B 机制与内容混写，须先拆':'apple/scene.rs apple/trace.rs apple/pipeline.rs apple/frame.rs apple/inputs.rs apple/effects.rs apple/camera.rs apple/mirror_crop.rs gpu.rs gpu/crowns.rs gpu/flight_rays.rs gpu/surf.rs gpu/traffic.rs post.rs world.rs world/reflection.rs world/lighting.rs world/lighting/cloud_map.rs world/lighting/period.rs world/grove.rs period.rs'.split(),
'D 平台外壳与通用界面宿主':'apple/host.rs apple_main.rs main.rs mobile.rs mobile/immersive.rs mobile/fx.rs atlas.rs lib.rs'.split(),
'E 实验、测试、诊断':'apple/lab218.rs apple/trial.rs apple/route.rs apple/route/nora.rs apple/review.rs apple/review_conditions.rs gpu/benchmark.rs gpu/cloud_bench.rs world/proxy.rs world/proxy_replay.rs world/daylight.rs capture.rs probes.rs window_test.rs'.split(),
}
S={'C2 游戏逻辑、镜头与界面':'session.rs session/quad.rs vapour.rs traffic.rs panel.rs hud.rs apple/mod.rs apple/ui.rs apple/notes.rs studio.rs studio/layout.rs studio/preview.rs studio/sculpt.rs'.split(),
'C3 生成的数据表':'world/district/studio06.rs world/district/infill.rs'.split()}
C.update(S)
allf={}
for d,_,fs in os.walk(R):
    for f in fs:
        if f.endswith('.rs'):
            p=os.path.join(d,f); allf[p[len(R):]]=open(p,'rb').read().count(b'\n')
used=set()
for k,v in C.items():
    print(k,len(v),sum(allf[x] for x in v)); used|=set(v)
rest={k:v for k,v in allf.items() if k not in used}
print('C1 地图与机体内容',len(rest),sum(rest.values())); print(sorted(rest))
print(sum(allf.values()),len(allf))
print({x:allf[x] for x in ['world.rs','apple/scene.rs','apple/trace.rs']})
