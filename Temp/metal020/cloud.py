from pathlib import Path
def edit(path,ls):
 p=Path(path);s=p.read_text()
 for a,b in ls:
  assert a in s,a
  s=s.replace(a,b)
 p.write_text(s)
p=Path('graphics/shaders/common.wgsl');s=p.read_text()
i=s.index('// Twilight cloud field.');j=s.index('// Sun visibility at',i)
s=s[:i]+'''// Cloud catalog v2 (world/lighting/cloud_map.rs). Two optical coverage
// fields in RG; the horizon, view, weather and scattering are evaluated live.
const TW_HIGH_ALT=8500.;
const TW_MID_ALT=3000.;
const EARTH_RADIUS=6371000.;
'''+s[j:]
i=s.index('// High layer,');j=s.index('fn tw_sheet(',i)
s=s[:i]+s[j:]
s=s.replace(' var dens=0.;\n if high{dens=tw_high(w,blur);}else{dens=tw_mid(w,blur);}', ''' let uv=w/245760.+.5;
 if any(abs(uv-.5)>.499){return c;}
 let cover=textureSampleLevel(twilight_map,repeat_samp,uv,0.).rg;
 let amount=select(cover.y,cover.x,high);
 if amount<.002{return c;}
 let wisps=noise(rotate(w,-.47)*vec2f(.003,.009));
 let grit=noise(w*.0137);
 let dens=amount*mix(.52+.65*wisps+.30*grit,1.,smoothstep(48.,260.,blur));''')
s=s.replace('@group(1) @binding(0) var shadow_tex','@group(0) @binding(10) var twilight_map:texture_2d<f32>;\n@group(1) @binding(0) var shadow_tex')
s=s.replace('vec3f(.52,.150,.026)*exp(-y*30.)','vec3f(.95,.195,.008)*exp(-y*36.)').replace('vec3f(.30,.118,.052)*exp(-sq((y-.055)*15.))','vec3f(.44,.148,.010)*exp(-sq((y-.046)*18.))').replace('vec3f(.060,.054,.160)','vec3f(.050,.062,.143)').replace('vec3f(.030,.034,.112)','vec3f(.025,.040,.109)')
s=s.replace('let coverage=mix(.66,.997,sat(g.climate.x));','let coverage=mix(select(.66,.24,afterglow()),.997,sat(g.climate.x));')
s=s.replace('// g.sun.w is the time channel. Keep the basis finite for projection math.\n// The last light uses the existing low-sun buffers and cloud march.', '// g.sun.w is the direct gain. The mode flags separate twilight from night.')
p.write_text(s)
edit('graphics/native_shaders.rs',[('@binding(10) var<uniform> nativeScene','@binding(15) var<uniform> nativeScene'),('                        "shock_layer",','                        "shock_layer",\n                        "twilight_map",')])
edit('graphics/src/apple/inputs.rs',[('    pub const RIDGE_MASK: u64 = 4;', '    pub const RIDGE_MASK: u64 = 4;\n    pub const TWILIGHT: u64 = 11;'),('    ridge_mask: Texture,','    ridge_mask: Texture,\n    twilight: Texture,'),('        let zero = [[0f32; 4]];','''        let twilight = upload(
            d, "Map-fixed twilight clouds", [crate::world::lighting::CLOUD_SIDE;2],
            MTLPixelFormat::RG8Unorm, 2, crate::world::lighting::CLOUDS,
        )?;
        let zero = [[0f32; 4]];'''),('            ridge_mask,\n            repeat:', '            ridge_mask,\n            twilight,\n            repeat:'),('            (slot::RIDGE_MASK, &self.ridge_mask),','            (slot::RIDGE_MASK, &self.ridge_mask),\n            (slot::TWILIGHT, &self.twilight),')])
edit('graphics/src/gpu.rs',[('    ridge_mask:w::TextureView,','    ridge_mask:w::TextureView,\n    twilight:w::TextureView,'),('TextureView(&self.ridge_mask),','TextureView(&self.ridge_mask),TextureView(&self.twilight),'),('''            ],
        );
        let shared=SceneBindings { base,map,sampler,height,letters,grove,flight_bvh,ridge_mask };''','''                tex(w::TextureSampleType::Float { filterable: true }),
            ],
        );
        let twilight = bytes_map(gpu, world::lighting::CLOUD_SIDE, w::TextureFormat::Rg8Unorm, world::lighting::CLOUDS);
        let shared=SceneBindings { base,map,sampler,height,letters,grove,flight_bvh,ridge_mask,twilight };''')])
edit('graphics/src/apple/scene.rs',[('    pub(super) fn swap_experiment(','''    pub(super) fn use_reference(&mut self) {
        self.daylight = None;
        self.invalidate_shadows();
    }
    #[cfg(all(test, target_os = "macos"))]
    pub(super) fn swap_experiment(''')])
edit('graphics/src/apple/review.rs',[('        assert!(scene.supports_rt());\n        let t = Targets::new(&d, [1536, 1081]).unwrap();\n        if counters {','        assert!(scene.supports_rt());\n        scene.use_reference();\n        let t = Targets::new(&d, [1536, 1081]).unwrap();\n        if counters {')])
edit('bench/render020/msl/trees.py',[(r'float incidence = metal::dot\(',r'float incidence(?:_\d+)? = metal::dot\('),(" 'sky_volume',"," 'sky_volume', 'twilight_map',"),('s.p, g, noise_tex, repeat_samp, sky_volume);','s.p, g, noise_tex, repeat_samp, sky_volume, twilight_map);')])
edit('bench/render020/msl/trees.metal',[('p, g, noise_tex, repeat_samp, sky_volume));','p, g, noise_tex, repeat_samp, sky_volume, twilight_map));')])
