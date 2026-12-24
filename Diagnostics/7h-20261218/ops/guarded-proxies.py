from pathlib import Path
import os
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
bp=Path(os.environ['B'])/'proxy'
p=Path('graphics/src/world/proxy.rs')
s=p.read_text()
sub('impl Aabb {','''// Unknown directions must never trim the set of affected receivers or
// contribute a frame of evidence towards a cheaper traced representation.
fn valid_sun(sun: [f32; 3]) -> bool {
    let norm2 = sun.iter().map(|&v| f64::from(v).powi(2)).sum::<f64>();
    (norm2 - 1.).abs() <= 8. * f64::from(f32::EPSILON) && sun[1].abs() <= 1.
}

impl Aabb {''')
sub('''        if !(sy > 1e-3) || !sun.iter().all(|x| x.is_finite()) {
            // Sun at or below horizon: treat as unbounded on xz.''','''        if !valid_sun(sun) {
            return Aabb { min: [f32::NEG_INFINITY; 3], max: [f32::INFINITY; 3] };
        }
        if sy <= 1e-3 {
            // Near the horizon the footprint can be arbitrarily long.''')
sub('    Material(u64),','    Material { id: u64, reflective: bool },')
sub('            Change::Material(id) => {','            Change::Material { id, reflective } => {')
sub('''                e.revision += 1;
                e.proxy = None;''','''                e.revision += 1;
                e.obj.reflective = reflective;
                e.proxy = None;''')
sub('''            // Unknown/eccentric positive directions remain conservative.
            let casts = !(sun[1] <= 0.) || !sun.iter().all(|x| x.is_finite());''','''            // Only a known, valid direction can prove there is no direct sun.
            let casts = !valid_sun(sun) || sun[1] > 0.;''')
sub('''        let norm2 = self.sun.iter().map(|&v| f64::from(v).powi(2)).sum::<f64>();
        let direction_ok = (norm2 - 1.).abs() <= 8. * f64::from(f32::EPSILON)
            && self.sun[1].abs() <= 1.;''','''        let direction_ok = valid_sun(self.sun);''')
sub('''                let h = e.states.entry((view_id, *eff)).or_default();''','''                if eff.traced() && !direction_ok {
                    e.states.remove(&(view_id, *eff));
                    continue;
                }
                let h = e.states.entry((view_id, *eff)).or_default();''')
p.write_text(s)
for p in [bp/'measure.rs',bp/'scenario.rs']:
 s=p.read_text().replace('Registry::new([0.6, 0.5, 0.0]', 'Registry::new([0.8, 0.6, 0.0]').replace('Registry::new([0.6, 0.5, 0.]','Registry::new([0.8, 0.6, 0.]').replace('Registry::new([0.7, 0.7, 0.]','Registry::new([0.5_f32.sqrt(), 0.5_f32.sqrt(), 0.]').replace('Change::Sun([0.996, 0.087, 0.])','Change::Sun([5f32.to_radians().cos(), 5f32.to_radians().sin(), 0.])').replace('Change::Material(1)','Change::Material { id: 1, reflective: false }')
 if p.name=='scenario.rs':
  sub('''            let snap = reg.publish(frame, 1, |key| {
                let mut obs = ev(key, View::UpscaledFlight);''','''            let snap = reg.publish(frame, 1, |key| {
                assert!(!key.effect.traced(), "invalid sun must bypass traced hysteresis");
                let mut obs = ev(key, View::UpscaledFlight);''')
 p.write_text(s)
p=bp/'oracle/oracle.rs'
s=p.read_text().replace('Change::Material(id)','Change::Material { id, .. }')
p.write_text(s)
p=bp/'metal/probe.rs'
s=p.read_text().replace('Change::Material(id)','Change::Material { id, .. }').replace('Change::Material(TOWER)','Change::Material { id: TOWER, reflective: false }')
sub('''        let replacement = w.ticket();
        w.land(replacement, false);''','''        // A second material edit must retire the first pending build.
        let old_material = w.ticket();
        let second = w.apply(Change::Material { id: TOWER, reflective: false });
        w.land(old_material, true);
        w.check("material-edited-again", &second, false);
        let replacement = w.ticket();
        w.land(replacement, false);''')
sub('assert_eq!(w.stale, 2);','assert_eq!(w.stale, 3);')
p.write_text(s)
