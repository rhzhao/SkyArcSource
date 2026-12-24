from pathlib import Path
d=Path('graphics/src/world')
b=Path('bench/render020/proxy')
p=d/'proxy.rs'
s=p.read_text()
a=s.index('#[derive(Clone, Copy, Debug)]\npub struct Evidence {')
z=s.index('    pub view: View,',a)
s=s[:a]+'''/// Recorded with the measurement. A previous frame or world snapshot
/// must never acquire a current timestamp just because a job completed.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Observation {
    pub object: u64,
    pub revision: u64,
    pub change: u64,
    pub view_id: u64,
    pub effect: Effect,
    pub frame: u64,
}

#[derive(Clone, Copy, Debug)]
pub struct Evidence {
    pub key: Observation,
'''+s[z:]
s=s.replace('e.frame','e.key.frame').replace('e.effect','e.key.effect')
s=s.replace('if e.revision != t.revision {','if e.revision != t.revision || e.proxy.is_some() {')
s=s.replace('evidence(object, effect)', 'evidence(observation)').replace('impl FnMut(u64, Effect) -> Option<Evidence>','impl FnMut(Observation) -> Option<Evidence>')
s=s.replace('                let Some(ev) = evidence(id, *eff) else {','''                let key = Observation {
                    object: id, revision: rev, change: self.change, view_id, effect: *eff, frame,
                };
                let Some(ev) = evidence(key).filter(|v| {
                    v.key == key && (*eff != Effect::Shadow || v.sun_y == self.sun[1])
                }) else {''').replace('                let ev = Evidence { object: id, effect: *eff, frame, view_id, ..ev };\n','')
s=s.replace('(true, Some(a), Some(b)) => a.min(b),','(true, Some(a), Some(b)) if a.is_finite() && b.is_finite() => a.min(b),')
s=s.replace('    let err = proxy.error_m + attr;', '''    if !(proxy.error_m >= 0.) {
        return reset(h);
    }
    let err = proxy.error_m + attr;''')
s=s.replace('    pub fn publish(&mut self, frame: u64, view_id: u64, mut evidence: impl FnMut(Observation) -> Option<Evidence>) -> Snapshot {','''    pub fn publish(
        &mut self, frame: u64, view_id: u64,
        mut evidence: impl FnMut(Observation) -> Option<Evidence>,
    ) -> Snapshot {''')
assert s.count('e.key.')==9 or 'let Some(ev) = evidence(key)' in s
p.write_text(s)
p=d/'proxy_replay.rs'
s=p.read_text().replace('|_, _| None','|_| None')
s=s.replace('let evidence = |id, e: Effect| {','let evidence = |key: Observation| {\n                    let (id, e) = (key.object, key.effect);').replace('''                        object: id,
                        view_id: view,
                        effect: e,
                        frame,''','''                        key,''')
s=s.replace('r.publish(frame, view + 1, |id, e| {','r.publish(frame, view + 1, |key| {').replace('let mut ev = evidence(id, e)?;','let mut ev = evidence(key)?;')
p.write_text(s)
p=b/'scenario.rs'
s=p.read_text().replace('fn ev(view: View)', 'fn ev(key: Observation, view: View)').replace('''        object: 0,
        view_id: 0,
        effect: Effect::Visual,
        frame: 0,''','        key,')
s=s.replace('sun_y: 0.5,','sun_y: 1.,')
s=s.replace('|_, _| Some(ev(', '|key| Some(ev(key, ').replace('|_, _| Some(Evidence','|key| Some(Evidence').replace('..ev(View::','..ev(key, View::')
s=s.replace('reg.publish(f, 0, |_, e| {','reg.publish(f, 0, |key| {').replace('let mut x = ev(View::','let mut x = ev(key, View::').replace('if e == Effect::Shadow {','if key.effect == Effect::Shadow {')
p.write_text(s)
p=b/'measure.rs'
p.write_text(p.read_text().replace('reg.publish(1, 0, |_, _| None)','reg.publish(1, 0, |_| None)'))
p=b/'oracle/oracle.rs'
s=p.read_text().replace('''        self.reg.publish(self.frame, 1, |_, _| {
            Some(Evidence {
                frame: 0,
                object: 0,
                view_id: 0,
                view: View::UpscaledFlight,
                effect: Effect::Visual,''','''        self.reg.publish(self.frame, 1, |key| {
            Some(Evidence {
                key,
                view: View::UpscaledFlight,''')
assert 'object: 0,' not in s
p.write_text(s)
p=b/'README.md'
s=p.read_text().replace('reg.publish(frame, view_id, |id, effect| Some(Evidence { view,', 'reg.publish(frame, view_id, |key| Some(Evidence { key, view,')
p.write_text(s)
