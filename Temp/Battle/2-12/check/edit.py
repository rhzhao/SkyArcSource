p='/Volumes/SkyArcStorage/Workspace/SkyArcBattle/2-12/graphics/src/world/reflection.rs'
s=open(p).read()
def r(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
r('''#[cfg(all(test, feature = "survey143"))]
impl Shell {
    pub(super) fn is_market_counter''','''/// One entry of the grid and every place it was written to, in vec4 units. A volume
/// spanning several cells is repeated in each of them.
#[allow(dead_code)] // read by gpu/demolition.rs
pub(crate) struct Placed<T> {
    pub(crate) record: T,
    pub(crate) at: Vec<u32>,
}
/// Same order and length as Mesh::shells and Mesh::lamps. Market screens are left out.
#[allow(dead_code)]
#[derive(Default)]
pub(crate) struct Sites {
    pub(crate) shells: Vec<Placed<[[f32; 4]; 3]>>,
    pub(crate) lamps: Vec<Placed<[f32; 4]>>,
}

impl Shell {
    fn record(&self) -> [[f32; 4]; 3] {
        [
            self.center.extend(self.axis.x).to_array(),
            self.extent.extend(self.axis.y).to_array(),
            self.tint,
        ]
    }
}

#[cfg(all(test, feature = "survey143"))]
impl Shell {
    pub(super) fn is_market_counter''')
r('''    pub fn reflection_grid(&self) -> Vec<[f32; 4]> {
        assert_eq!''','''    /// Where reflection_grid() puts the boxes and lamps, for editing its buffer in place.
    #[allow(dead_code)]
    pub(crate) fn reflection_sites(&self) -> Sites {
        self.reflection_records().1
    }
    /// Cell headers and the records they point to, without the solar bounds and tail.
    fn reflection_records(&self) -> (Vec<[f32; 4]>, Sites) {
        assert_eq!''')
r('''        let visit = |f: &mut dyn FnMut(usize, Shell)| {
            for &shell in self.shells.iter().chain(&self.screens) {''','''        let visit = |f: &mut dyn FnMut(usize, usize, Shell)| {
            for (id, &shell) in self.shells.iter().chain(&self.screens).enumerate() {''')
r("f(z * SIDE + x, shell);","f(z * SIDE + x, id, shell);")
r("visit(&mut |i, b| {\n            data[i][1] += 1.;","visit(&mut |i, _, b| {\n            data[i][1] += 1.;")
r("BTreeMap::<usize, Vec<glam::Vec4>>::new();","BTreeMap::<usize, Vec<usize>>::new();")
r("for &light in &self.lamps {","for (id, light) in self.lamps.iter().enumerate() {")
r("or_default().push(light);","or_default().push(id);")
r('''        visit(&mut |i, b| {
            let at = (data[i][0] + 3. * data[i][3]) as usize;
            data[i][3] += 1.;
            data[at] = b.center.extend(b.axis.x).to_array();
            data[at + 1] = b.extent.extend(b.axis.y).to_array();
            data[at + 2] = b.tint;
        });''','''        let mut sites = Sites {
            shells: self
                .shells
                .iter()
                .map(|b| Placed {
                    record: b.record(),
                    at: vec![],
                })
                .collect(),
            lamps: self
                .lamps
                .iter()
                .map(|p| Placed {
                    record: p.to_array(),
                    at: vec![],
                })
                .collect(),
        };
        visit(&mut |i, id, b| {
            let at = (data[i][0] + 3. * data[i][3]) as usize;
            data[i][3] += 1.;
            data[at..at + 3].copy_from_slice(&b.record());
            if let Some(shell) = sites.shells.get_mut(id) {
                shell.at.push(at as u32);
            }
        });''')
r('''            for (j, p) in lights.into_iter().enumerate() {
                data[first + j] = p.to_array();
            }''','''            for (j, id) in lights.into_iter().enumerate() {
                data[first + j] = self.lamps[id].to_array();
                sites.lamps[id].at.push((first + j) as u32);
            }''')
r('''            h[3] = 0.;
        }
''','''            h[3] = 0.;
        }
        (data, sites)
    }
    pub fn reflection_grid(&self) -> Vec<[f32; 4]> {
        let (mut data, _) = self.reflection_records();
''')
r('''#[cfg(all(test, feature = "survey143"))]
impl Shell {
    pub(super) fn export''','''#[test]
fn sites_name_every_copy_of_a_box_or_lamp() {
    let mut m = super::Mesh::default();
    // One box in a corner of four cells, one alone, a market screen, two lamps.
    m.reflector(Vec3::new(0., 9., 0.), Vec3::new(20., 18., 12.), Vec3::X, [1.; 4]);
    m.reflector(Vec3::new(288., 9., 288.), Vec3::splat(8.), Vec3::Z, [2.; 4]);
    m.market_screen(Vec3::new(9., 3., 9.), Vec3::new(4., 1., 4.), Vec3::X, [3.; 4]);
    m.lamps.push(glam::Vec4::new(3., 28., 3., 22.));
    m.lamps.push(glam::Vec4::new(290., 28., 290., 22.));
    let (sites, grid) = (m.reflection_sites(), m.reflection_grid());
    assert_eq!((sites.shells.len(), sites.lamps.len()), (2, 2));
    assert_eq!((sites.shells[0].at.len(), sites.shells[1].at.len()), (4, 1));
    for shell in &sites.shells {
        for &at in &shell.at {
            assert_eq!(grid[at as usize..at as usize + 3], shell.record);
        }
    }
    for lamp in &sites.lamps {
        assert!(!lamp.at.is_empty());
        assert!(lamp.at.iter().all(|&at| grid[at as usize] == lamp.record));
    }
    let copies = |r: &[f32; 4]| grid.iter().filter(|v| *v == r).count();
    assert_eq!(copies(&sites.shells[0].record[0]), 4);
    assert_eq!(copies(&sites.lamps[0].record), sites.lamps[0].at.len());
}

#[cfg(all(test, feature = "survey143"))]
impl Shell {
    pub(super) fn export''')
open(p,'w').write(s)
