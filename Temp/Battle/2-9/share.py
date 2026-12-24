from pathlib import Path
import os,textwrap
t=Path(os.environ['TMPDIR'])
g=(t/'grove.orig.rs').read_text()
w=Path('graphics/src/world.rs').read_text()
f=Path('crates/sky-world/src/battle/fuel.rs')
pre=g[g.index('// Radius /'):g.index('fn protected')]+w[w.index('struct Dice'):w.index('impl Mesh {',w.index('struct Dice'))]+g[g.index('// Indexing by ground'):g.index('// Integrate')]
body=textwrap.dedent(g[g.index('                let h = 0.5 * (b + c);'):g.index('                    if district::downtown')])
body=body[:body.index('let ox =')]+body[body.index('let lake ='):]
body=body.replace('    continue;', '    return plants;',4)
body=body.replace('let terrain = self.vertices[at].paint;','')
body=body.replace('for site in 0..16 {','for (site, slot) in plants.iter_mut().enumerate() {')
body=body[:body.index('    let (sx, sz)')]+'''    let Some(py) = ground(px, pz, u, v) else { continue; };
'''+body[body.index('    let bank ='):]
body=body.replace('sky_world::','crate::').replace(' || protected(px,pz,self.atlas)','')
body=body[:body.index('    // Keep shades separated')]+body[body.index('    // Consume both'):]
f.write_text('''//! Dev wild vegetation. Reconstruct one 32 m stand on demand from the same
//! terrain and seed as the detailed tile. A fire cell is one of its sixteen
//! stratified sites, independent of camera distance and tile residency.
use crate::{plan, relief};

'''+pre+'''
/// Position at the surface before the atlas gutter is buried. All random
/// appearance draws are consumed here so they cannot shift subsequent sites.
#[derive(Clone, Copy)]
pub struct Stem {
    pub position: [f32; 3],
    pub height: f32,
    pub radius: f32,
    pub tone: f32,
    pub species: usize,
    pub angle: f32,
    pub variant: f32,
}

/// Shared by the Dev tile builder and fuel(). Ground receives world x,z and
/// normalized stand u,v. A cleared site returns None before the species draw.
pub fn stand(
    ox: f32, oz: f32, [a,b,c,d]: [f32;4],
    mut ground: impl FnMut(f32, f32, f32, f32) -> Option<f32>,
) -> [Option<Stem>; 16] {
    let mut plants = [None;16];
'''+body+'''
    *slot = Some(Stem {
        position: [px,py,pz], height, radius, tone, species:k, angle, variant,
    });
}
plants
}
''')
orig=g[:g.index('// Radius /')]+g[g.index('fn ramp'):g.index('// Indexing by ground')]+g[g.index('// Integrate'):g.index('                let [a, b, c, d]')]
orig=orig.replace('district, Dice, Mesh','district, Mesh')
orig+='''                let corners = [at, at + 2, at + 130, at + 132].map(|q| self.vertices[q].p[1]);
                let ox = x + 32. * i as f32;
                let oz = z + 32. * j as f32;
                let plants = sky_world::battle::fuel::stand(ox, oz, corners, |px, pz, u, v| {
                    if protected(px, pz, self.atlas) {
                        return None;
                    }
'''+g[g.index('                    let (sx, sz)'):g.index('                    let bank =')]+'''                    Some(py)
                });
                let terrain = self.vertices[at].paint;
                // The fraction stores low-sun exposure, the integer high sun.
                let occlusion = (terrain[0] * 255.).round() + 0.5 * terrain[1];
                for tree in plants.into_iter().flatten() {
                    let [px, py, pz] = tree.position;
                    let height = tree.height;
'''+g[g.index('                    if district::downtown'):]
orig=orig.replace('n: [height, radius, tone],','n: [height, tree.radius, tree.tone],').replace('paint: [k as f32, angle, variant, occlusion],','paint: [tree.species as f32, tree.angle, tree.variant, occlusion],')
Path('graphics/src/world/grove.rs').write_text(orig)
