from pathlib import Path
import os
d=Path(os.environ['D'])
hashes={line.split()[1]:line.split()[0] for line in (d/'baseline/A1.sha256').read_text().splitlines()}
p=Path('v3.rs')
s=p.read_text().replace('    period: u8,\n    // VB pending','    period: u8,\n    library:u8,\n    // VB pending')
s=s.replace('    serial: u32,\n    dir:', '    serial: u32,\n    seal:String,\n    dir:').replace('                serial: 0,\n                dir,','                serial: 0,\n                seal:super::lab218::seal(),\n                dir,')
s=s.replace('fn snapshot(city:', '''// The PSO comes from the actual Programs instance chosen for this frame.
// Refuse any loaded fallback, even if an active file happens to match.
fn verified_library(id:u8)->bool{
    use super::lab218 as lab;
    let sha=match id{
'''+''.join(f'        {i}=>"{hashes[lib+".metal"]}",\n' for i,lib in enumerate(['hardware','daylight','clear_dusk'],1))+'''        _=>return false,
    };
    lab::lib_origin(id)=="A" && lab::lib_sha(id)==sha && lab::lib_note(id).is_empty() && lab::partial().is_empty()
}

fn snapshot(city:''')
s=s.replace('        period: u8,\n        slots:', '        period: u8,\n        library:u8,\n        slots:')
s=s.replace('        if self.pending.is_some()','        if self.pending.is_some() || !verified_library(library) || super::lab218::seal()!=self.seal')
s=s.replace('            period, /* VB result */', '            library,\n            period, /* VB result */')
s=s.replace('if snapshot(city)? != p.pages || !(1..=3).contains(&stats.library)', 'if snapshot(city)? != p.pages || stats.library!=p.library || !verified_library(stats.library) || super::lab218::seal()!=self.seal')
p.write_text(s)
p=Path('patch.py')
s=p.read_text().replace('t.size, v.period, slots, summary','t.size, v.period, self.experiment218.library, slots, summary')
s=s.replace("        if name not in ('hardware.metal','daylight.metal','clear_dusk.metal'):\n            continue", """        if name not in ('hardware.metal','daylight.metal','clear_dusk.metal'):
            continue
        if sha not in (HERE/'v3.rs').read_text():
            raise ValueError('V3 runtime fingerprint mismatch '+name)""")
p.write_text(s)
p=Path('static_check.py')
s=p.read_text().replace('pub fn arm()->Arm{Arm::VO}',"""pub fn arm()->Arm{Arm::VO}
pub fn lib_origin(_:u8)->&'static str{unimplemented!()}
pub fn lib_sha(_:u8)->&'static str{unimplemented!()}
pub fn lib_note(_:u8)->&'static str{unimplemented!()}
pub fn partial()->&'static str{unimplemented!()}
pub fn seal()->String{unimplemented!()}""")
p.write_text(s)
p=Path('test_lifecycle.py')
s=p.read_text().replace("s.index('fn snapshot(')", "s.index('// The PSO comes from')").replace('mod v3 {','mod lab218{pub fn seal()->String{String::from("unit")}}\nmod v3 {')
p.write_text(s)
p=Path('check.sh')
s=p.read_text().replace('export TMPDIR=', 'mkdir -p tmp\nexport TMPDIR=').replace('python3 -B test_proof.py', 'python3 -B test_lifecycle.py\npython3 -B test_proof.py')
s+='python3 -B p0.py > "$TMPDIR/p0-check.json"\ncmp p0.json "$TMPDIR/p0-check.json"\necho "P0 static replay and CSV cross-check match p0.json"\n'
p.write_text(s)
