from pathlib import Path
p=Path('graphics/src/apple/scene.rs')
s=p.read_text()
s=s.replace('            e.set_render_pipeline_state(&pipes.mirror_ridge);','').replace('subset(&self.land, e, tiles, |t| visible(&sides, t));','reflected_runs(&self.land,e,tiles,&pipes.ridge,&pipes.mirror_ridge,|t|visible(&sides,t));')
p.write_text(s)
p=Path('graphics/native_shaders.rs')
s=p.read_text()
s=s.replace(' fn reliefHit(rayStart:', ' fn reliefAny(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeRelief.xy;}\n fn nativeAny(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return nativeScene.xy;}\n fn reliefHit(rayStart:',1)
k=s.index('    } else {')
s=s[:k]+s[k:].replace(' fn reliefHit(rayStart:', ' fn reliefAny(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}\n fn nativeAny(rayStart:vec3f,rayVector:vec3f,rayBound:f32,rayBias:f32)->vec2f{return vec2f(rayBound,-1.);}\n fn reliefHit(rayStart:',1)
s=s.replace('            ("nativeVehicle", "airHit"),','            ("nativeVehicle", "airHit"),\n            ("nativeScene","nativeAny"),\n            ("nativeRelief","reliefAny"),')
s=s.replace('            assert!(out.contains(&ty), "native argument {symbol} was removed");','            if !query.ends_with("Any") { assert!(out.contains(&ty), "native argument {symbol} was removed"); }')
s=s.replace('            for (key, value) in [','''            if query.ends_with("Any") {
                implementation = implementation.replace("auto hit = tracer.intersect", "tracer.accept_any_intersection(true);\\n    auto hit = tracer.intersect");
            }
            for (key, value) in [''')
p.write_text(s)
p=Path('graphics/src/apple/lighting.wgsl')
s=p.read_text().replace('let hit=reliefHit(p+vec3f(0.,1.55','let hit=reliefAny(p+vec3f(0.,1.55').replace('let t=nativeHit(p+sun*.017','let t=nativeAny(p+sun*.017')
p.write_text(s)
p=Path('graphics/src/apple/pipeline.rs')
s=p.read_text().replace('assert_eq!(hardware.matches("tracer.intersect(").count(), 3);','assert_eq!(hardware.matches("tracer.intersect(").count(), 5);\n    assert_eq!(hardware.matches("accept_any_intersection(true)").count(),2);')
p.write_text(s)
