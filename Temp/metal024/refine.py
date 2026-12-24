from pathlib import Path
def edit(f,*args):
 p=Path(f); s=p.read_text()
 for a,b in args:
  assert s.count(a)==1, (a,s.count(a))
  s=s.replace(a,b)
 p.write_text(s)
edit('graphics/shaders/radiance.wgsl',(' let dusk_loss=select(.51-.42*smoothstep(0.,.37,beam),.10,nosun);',''' // The plane only masks a small part of the sky. Fade back to the
 // unmodified sky coupling above the airport as the gear retracts.
 let penumbra=(1.-jet)*smoothstep(.90,.995,g.controls.w)*(1.-smoothstep(4.,12.,g.power.w));
 let skyVis=visibility*(jet+penumbra);
 let dusk_loss=select(.51-.42*smoothstep(0.,.37,incidence*skyVis),.10,nosun);'''),
('sat(visibility))*(.46','sat(skyVis))*(.46'),
(' // A nearby aircraft occludes the beam, not the whole sky hemisphere.\n // Weight the correction continuously as the wheels leave the ground.\n let penumbra=(1.-jet)*smoothstep(.90,.995,g.controls.w)*(1.-smoothstep(4.,12.,g.power.w));\n',''),
('incidence*visibility)));','incidence*visibility*jet)));'))
edit('crates/sky-sim/src/field.rs',('Counter-steer is never reduced.', 'Counter-steer uses only the speed fade.'))
edit('graphics/src/apple/scene.rs',('    shadow: Texture,','    shadow: Texture,\n    landing_depth: Option<Texture>,'),
('            shadow: texture(d, [512; 2], DEPTH, false).ok_or("jet depth")?,','''            shadow: texture(d, [512; 2], DEPTH, false).ok_or("jet depth")?,
            // Low sun stretches only the vertical texel axis on the runway.
            // Allocation failure retains the normal flight target.
            landing_depth: texture(d, [512, 1536], DEPTH, false),'''),
('    fn bind(&self, e:', '''    fn jet_depth(&self, u: &Uniforms) -> &Texture {
        // The same predicate selects the caster and both receiver passes.
        // No sampling from a previous frame or from the other resolution.
        if u.sun[3] > 0. && u.sun[1] < 0.25 && u.controls[3] > 0.9
            && u.power[3] < 16. && u.flap[3] < 0.5 && u.canopy_origin[2] < 0.5
            && u.optics[0] >= 0.
        {
            return self.landing_depth.as_ref().unwrap_or(&self.shadow);
        }
        &self.shadow
    }
    fn bind(&self, e:'''),
('(5, &self.shadow),','(5, self.jet_depth(u)),'),
('                Some(&self.shadow),','                Some(self.jet_depth(&u)),'))
edit('graphics/shaders/sun.wgsl',(' let radius=mix(vec2f(baseRadius),max(foot,vec2f(baseRadius)),spread);',''' let discRadius=vec2f(clamp(depth*.00465/24.,0.,.135));
 let radius=mix(vec2f(baseRadius),max(foot,discRadius),spread);'''))
