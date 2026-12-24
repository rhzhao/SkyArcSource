import re
p='/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/fix.patch'
new=open('/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus/kit/sky-lod/src/simplify.rs').read()
s=open('simplify.rs').read()
def r(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:90]); s=s.replace(a,b)
def cut(t,a,b):
    i=t.index(a); return t[i:t.index(b,i)]
# header doc
r('''//!   behind it. A wall built from loose strips must not turn into a hole.
''','''//!   behind it. A wall built from loose strips must not turn into a hole
//! - shadow rays keep hitting the source model. A face may not end up so far
//!   behind its own source that it loses the sun
//! - flattening a small part costs the outline it loses, not only the short
//!   way its surface moved
''')
r('''        let material = if self.material != o.material { 0.5 } else { 0. };''','''        // A pane shows the sky. No colour baked into a dull wall replaces that.
        let material = if self.gloss != o.gloss { GLASS } else if self.material != o.material { 0.5 } else { 0. };''')
r('''    /// Remove whole small parts at once and fold''','''    /// Contrast of a false shadow. Rays keep hitting the source model, so a
    /// face that ends up behind its own source loses the sun. 0 ignores it.
    pub retreat: f64,
    /// Price a small part by the outline it loses, as a share of what losing
    /// all of it would cost. 0 ignores it.
    pub outline: f64,
    /// Remove whole small parts at once and fold''')
r('shade: 0.5, drop: true, samples: 8 }','shade: 0.5, retreat: 0.8, outline: 1., drop: true, samples: 8 }')
r('''/// How much sooner a tilt shows''',cut(new,'/// Contrast between a mirroring face','/// How much sooner a tilt shows')+'''/// How much sooner a tilt shows''')
r('''/// Marks a step that removes all of part `a`.''',cut(new,'/// Shadow rays of the engine start this far','/// Marks a step that removes all of part `a`.')+'''/// Marks a step that removes all of part `a`.''')
r('''    /// Facing of each triangle when the group was opened, unit length.
    facing: Vec<V3>,''','''    /// Facing of each triangle when the group was opened, unit length, then
    /// of the triangles around the group.
    facing: Vec<V3>,''')
r('''    faces: &'a [Face],
    /// The group as it stood''',"    faces: &'a [Face],\n"+cut(new,'    /// By part: 1 when its triangles are wound outwards','    /// Everything nearby as it stood')+'''    /// The group as it stood''')
r('''                e_cross = e_cross.max(self.crossing(a, next, new));
                // Roofs as well: at dusk the sun grazes them.
                if old.len2() > 1e-20 {
                    e_cross = e_cross.max(sunk((pa - pb).dot(old) / old.len(), new.len() * 0.5));
                }
''','''                e_cross = e_cross.max(self.crossing(a, next, new));
''')
r('''                    far = far.max(d.fold(f64::INFINITY, f64::min));
                }
''','''                    far = far.max(d.fold(f64::INFINITY, f64::min));
                }
                // Skipped only where its size alone rules out a higher price.
                if !self.hidden[t as usize] && (new.len() * 0.5).sqrt() * self.o.retreat > far.max(e_cross) {
                    e_cross = e_cross.max(self.retreat(a, next, new));
                }
''')
r('''        e = e.max(line).max(shade * self.o.shade).max(e_cross);
        Some(self.spent[a as usize] + e)
    }
''','''        e = e.max(line).max(shade * self.o.shade).max(e_cross);
        if full {
            e = e.max(self.fading(a, b, e));
        }
        Some(self.spent[a as usize] + e)
    }
'''+cut(new,'    /// Signed distance along unit `n` from `q`','    /// Moving a face through something that lies close').replace('''        let touch = self.scene.hit_if(q, n, 0.05, &|i| other(i) && along(i) < -0.7);
        let inside = || self.scene.hit_if(q, -n, 0.4, &|i| other(i) && along(i).abs() > 0.7).filter(|h| along(h.1) < 0.);''','''        let touch = self.around(q, n, 0.05, &|i| other(i) && along(i) < -0.7);
        let inside = || self.around(q, -n, 0.4, &|i| other(i) && along(i).abs() > 0.7).filter(|h| along(h.1) < 0.);''')+'''    /// Nearest hit in the group and around it. Triangles outside the group
    /// are numbered after its own, as in `facing`.
    fn around(&self, o: V3, d: V3, limit: f64, take: &dyn Fn(u32) -> bool) -> Option<(f64, u32)> {
        let n = self.tris.len() as u32;
        let own = self.scene.hit_if(o, d, limit, take);
        let rest = self.rest.hit_if(o, d, own.map_or(limit, |h| h.0), |i| take(i + n));
        rest.map(|(t, i)| (t, i + n)).or(own)
    }
''')
i=s.index('            let mut from: Option<f64> = None;',s.index('fn crossing')); j=s.index('            let Some(h) = from.filter(|h| h.abs() > 2e-4) else { continue };')
s=s[:i]+'            let Some(h) = self.gap(a, q, n, false).filter(|h| h.abs() > 2e-4) else { continue };'+s[j+len('            let Some(h) = from.filter(|h| h.abs() > 2e-4) else { continue };'):]
r(cut(s,'        let k = match host {','        Some(spent + width * k)'),cut(new,'        let host = host.map(|h| self.faces[face as usize]','        Some(spent + width * k)'))
r('''    fn kill(&mut self''',cut(new,'    fn outline_of(&self','    fn collapse(&mut self')+'''    fn kill(&mut self''')
r('''        self.spent[b as usize] = self.spent[b as usize].max(cost);
''','''        self.spent[b as usize] = self.spent[b as usize].max(cost);
        let k = self.slot[self.part[b as usize] as usize] as usize;
        if k < self.small.len() {
            self.small[k].now = self.outline_of(&self.small[k].list);
        }
''')
old=cut(s,'    let facing = local\n','    let size = local')
r(old,cut(new,'    // Which way do the parts face? Volume against','    let scene = Tree::new('))
r('''    let near: Vec<[V3; 3]> = others.iter().map(|t| t.map(|p| p - origin)).collect();
    let scene = Tree::new(''','''    let scene = Tree::new(''')
r('''        facing,
        spent''','''        facing,
        side,
        hidden: vec![false; local.len()],
        cover: vec![0.; ids.len()],
        slot: vec![u32::MAX; ids.len()],
        small: vec![],
        looks,
        spent''')
crowd=cut(s,'    // Loose parts of at most 64 triangles, by part id.','    let mut error = 0f64;')
s=s.replace(crowd,'')
r('''    let push = |heap: &mut BinaryHeap<Step>''',cut(new,'    // Loose parts of at most 64 triangles, by part id.','    let push = |heap').replace('Step { cost, a: id, b: WHOLE }','Step { cost, a: id, b: WHOLE, stamp: ROUGH }')+'''    let push = |heap: &mut BinaryHeap<Step>''')
a=s.index('/// Shadow rays meet the untouched source. A surface'); b=s.index('#[cfg(test)]\nmod tests',a); s=s[:a]+s[b:]
# tests
a=s.index('    #[test]\n    fn a_wall_folded_behind_its_source'); b=s.index('    #[test]',a+10); s=s[:a]+s[b:]
t=new[new.index('    /// Walls along a line in plan, 10 m high'):]
t=re.sub(r'(reduce\([^\n]*?Options \{[^\n]*?\}\))',r'\1.0',t)
assert s.rstrip().endswith('}'); s=s.rstrip()[:-1]+'\n'+t
open('simplify.rs','w').write(s)
